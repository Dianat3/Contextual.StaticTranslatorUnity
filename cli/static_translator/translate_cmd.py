"""
translate_cmd.py — Lógica del subcomando `translate`.

Flujo:
  1. Leer el CSV y filtrar filas con 'traduccion' vacía.
  2. Proteger etiquetas rich text y placeholders antes de traducir.
  3. Enviar lotes al servidor LM Studio (OpenAI-compatible API).
  4. Validar que los tokens protegidos se restauren correctamente.
  5. Guardar el progreso cada N filas (reanudable).
  6. Restaurar los tokens protegidos en el texto traducido.

Protección de etiquetas:
  Las etiquetas rich text (<color=...>, <b>, </b>, etc.) y los placeholders
  ({0}, %s, \n) se reemplazan por tokens tipo %%RT0%% antes de enviar al LLM.
  Después de traducir se restauran. Si el LLM eliminó o alteró algún token,
  la fila se marca como [REVISAR] en lugar de guardarse incorrecta.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import re
import sys
import threading
import time
from pathlib import Path
from typing import Iterator

try:
    import requests
except ImportError:
    requests = None  # type: ignore

from .csv_io import compute_id, read_csv, write_csv

# ---------------------------------------------------------------------------
# Protección de etiquetas y placeholders
# ---------------------------------------------------------------------------

# Patrones en orden de prioridad (los más específicos primero)
_PROTECT_PATTERNS = [
    # Rich text: <color=#ff0000>, <b>, </b>, <sprite=...>, etc.
    re.compile(r"<[^<>]+>"),
    # Placeholders entre corchetes: [Name:Heroine], [Player], etc.
    re.compile(r"\[[^\[\]\r\n]{1,32}\]"),
    # Placeholders de formato: {0}, {nombre}, %s, %d, %f, %1$s, etc.
    re.compile(r"\{[^{}]*\}"),
    re.compile(r"%(?:\d+\$)?[sdifgepoxXuEGcb%]"),
    # Escapes literales frecuentes en assets Unity
    re.compile(r"\\[nrt]"),
]

_COMBINED_PROTECT_RE = re.compile("|".join(p.pattern for p in _PROTECT_PATTERNS))
_TOKEN_FMT = "%%T{i}%%"


def protect_tags(text: str) -> tuple[str, dict[str, str]]:
    """
    Sustituye etiquetas y placeholders por tokens neutros en una sola pasada
    para evitar que patrones posteriores recapturen los propios tokens.
    """
    token_map: dict[str, str] = {}
    counter = 0

    def replacer(m: re.Match) -> str:
        nonlocal counter
        token = _TOKEN_FMT.format(i=counter)
        token_map[token] = m.group(0)
        counter += 1
        return token

    text = _COMBINED_PROTECT_RE.sub(replacer, text)
    return text, token_map


def restore_tags(text: str, token_map: dict[str, str]) -> str:
    """Restaura los tokens al texto original."""
    for token, original in token_map.items():
        text = text.replace(token, original)
    return text


def validate_tags(original: str, translated: str, token_map: dict[str, str]) -> bool:
    """
    Comprueba que todos los tokens del original están en el traducido.
    Devuelve False si falta o está alterado alguno.
    """
    for token in token_map:
        if token not in translated:
            return False
    return True


# ---------------------------------------------------------------------------
# Glosario
# ---------------------------------------------------------------------------

def load_glossary(path: Path | None) -> dict[str, str]:
    """Carga un glosario CSV con columnas: termino,traduccion."""
    if not path or not path.exists():
        return {}
    glossary: dict[str, str] = {}
    import csv
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            term = row.get("termino", "").strip()
            trans = row.get("traduccion", "").strip()
            if term and trans:
                glossary[term] = trans
    return glossary


def apply_glossary(text: str, glossary: dict[str, str]) -> str:
    """Sustituye términos del glosario en el texto (sensible a mayúsculas)."""
    for term, translation in glossary.items():
        text = text.replace(term, translation)
    return text


# ---------------------------------------------------------------------------
# Cliente LM Studio
# ---------------------------------------------------------------------------

DEFAULT_LM_STUDIO_URL = "http://localhost:1234/v1/chat/completions"


def _build_prompt(
    texts: list[dict],
    src_lang: str,
    tgt_lang: str,
    glossary: dict[str, str],
    context: str = "",
) -> tuple[str, str]:
    """
    Construye (system_prompt, user_payload_json).
    El modelo recibe únicamente un array JSON de strings y debe devolver
    un objeto JSON {"translations": [...]} con exactamente la misma longitud.
    """
    glossary_note = ""
    if glossary:
        pairs = "; ".join(f'"{k}" → "{v}"' for k, v in list(glossary.items())[:20])
        glossary_note = f"\nGlosario fijo (úsalo siempre): {pairs}"

    context_note = ""
    if context and context.strip():
        context_note = f"\nContexto del juego (respétalo para género, pronombres, tono y términos): {context.strip()}"

    has_tokens = any(r.get("token_map") for r in texts)
    token_rule = (
        "  - Mantén EXACTAMENTE los tokens %%T0%%, %%T1%%, … sin traducirlos ni eliminarlos.\n"
        if has_tokens
        else ""
    )

    system_prompt = (
        f"Eres un traductor profesional de videojuegos. Traduce del {src_lang} al {tgt_lang}.\n"
        f"REGLAS ESTRICTAS:\n"
        f"{token_rule}"
        f"  - Conserva intactos marcadores como [Name:Heroine] o {{0}} si aparecen.\n"
        f"  - Traduce cada elemento del array 'texts' en el mismo orden exacto.\n"
        f"  - Devuelve exactamente {len(texts)} traducciones en el array JSON 'translations'.\n"
        f"  - No añadas metadatos, numeración ni explicaciones.{glossary_note}{context_note}"
    )
    user_payload = json.dumps(
        {"texts": [r["protected"] for r in texts]},
        ensure_ascii=False,
    )
    return system_prompt, user_payload


def _parse_json_translations(response: str, expected: int) -> list[str] | None:
    """Extrae el array 'translations' de la respuesta JSON. Devuelve None si no coincide."""
    raw = response.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.DOTALL).strip()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        if not m:
            return None
        try:
            data = json.loads(m.group(0))
        except json.JSONDecodeError:
            return None

    arr = data.get("translations") if isinstance(data, dict) else data
    if not isinstance(arr, list) or len(arr) != expected:
        return None
    return [str(x).strip() for x in arr]


def _normalize_chat_url(lm_url: str) -> str:
    url = lm_url.strip().rstrip("/")
    if not url:
        return DEFAULT_LM_STUDIO_URL
    if not url.endswith("/chat/completions"):
        if url.endswith("/v1"):
            url += "/chat/completions"
        elif "/v1/" not in url:
            url += "/v1/chat/completions"
    return url


def call_lm_studio(
    batch: list[dict],
    src_lang: str,
    tgt_lang: str,
    glossary: dict[str, str],
    model: str,
    lm_url: str,
    temperature: float = 0.3,
    retries: int = 2,
    context: str = "",
    api_key: str = "",
) -> list[str]:
    """
    Llama a LM Studio usando Structured Outputs (json_schema) para garantizar
    que el modelo solo devuelva traducciones limpias sin romper la sintaxis.
    """
    if requests is None:
        raise ImportError("Falta 'requests'. Instálalo con: pip install requests")

    system_prompt, user_payload = _build_prompt(batch, src_lang, tgt_lang, glossary, context=context)
    payload = {
        "model": model,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": user_payload},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "batch_translations",
                "strict": True,
                "schema": {
                    "type": "object",
                    "properties": {
                        "translations": {
                            "type": "array",
                            "items": {"type": "string"},
                        }
                    },
                    "required": ["translations"],
                    "additionalProperties": False,
                },
            },
        },
    }

    lm_url = _normalize_chat_url(lm_url)
    headers = {"Content-Type": "application/json"}
    if api_key and api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"

    for attempt in range(retries + 1):
        try:
            resp = requests.post(lm_url, json=payload, headers=headers, timeout=120)
            if resp.status_code == 400 and "response_format" in payload:
                # Fallback si un servidor OpenAI-compatible no soporta json_schema
                payload.pop("response_format", None)
                resp = requests.post(lm_url, json=payload, headers=headers, timeout=120)
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            parsed = _parse_json_translations(content, len(batch))
            if parsed is not None:
                return parsed
            print(f"  LM Studio: respuesta JSON con longitud distinta a {len(batch)} (intento {attempt+1}).", file=sys.stderr)
        except Exception as e:
            if attempt < retries:
                print(f"  LM Studio: error (intento {attempt+1}): {e}. Reintentando…", file=sys.stderr)
                time.sleep(2 ** attempt)
            else:
                print(f"  LM Studio: fallo definitivo: {e}", file=sys.stderr)
                return [""] * len(batch)

    # Si un lote grande falló en la longitud exacta, dividir en 2 sub-lotes
    if len(batch) > 1:
        mid = len(batch) // 2
        return (
            call_lm_studio(batch[:mid], src_lang, tgt_lang, glossary, model, lm_url, temperature, retries)
            + call_lm_studio(batch[mid:], src_lang, tgt_lang, glossary, model, lm_url, temperature, retries)
        )
    return [""] * len(batch)


# ---------------------------------------------------------------------------
# Comando principal
# ---------------------------------------------------------------------------

MARK_REVIEW  = "[REVISAR] "
MARK_DYNAMIC = "[?] "

_RE_KANA_OR_KANJI = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
_RE_KANA          = re.compile(r"[\u3040-\u30ff]")
_RE_KANJI         = re.compile(r"[\u4e00-\u9fff]")
_RE_HANGUL        = re.compile(r"[\uac00-\ud7af\u1100-\u11ff]")
_RE_CYRILLIC      = re.compile(r"[\u0400-\u04ff]")
_RE_LATIN         = re.compile(r"[A-Za-z]")


def _matches_source_lang(text: str, src_lang: str) -> bool:
    """Filtra filas que claramente pertenecen a otro sistema de escritura."""
    lang = src_lang.strip().lower()
    if lang in ("ja", "jp", "japanese", "japonés", "japones"):
        return bool(_RE_KANA_OR_KANJI.search(text)) and not _RE_HANGUL.search(text)
    if lang in ("zh", "cn", "zh-cn", "zh-tw", "chinese", "chino"):
        return bool(_RE_KANJI.search(text)) and not _RE_KANA.search(text) and not _RE_HANGUL.search(text)
    if lang in ("ko", "kr", "korean", "coreano"):
        return bool(_RE_HANGUL.search(text))
    if lang in ("ru", "russian", "ruso"):
        return bool(_RE_CYRILLIC.search(text))
    if lang in ("en", "es", "fr", "de", "pt", "it", "english", "inglés", "ingles"):
        return (
            bool(_RE_LATIN.search(text))
            and not _RE_KANA_OR_KANJI.search(text)
            and not _RE_HANGUL.search(text)
            and not _RE_CYRILLIC.search(text)
        )
    return True


_THREAD_LOCAL = threading.local()


def _get_session():
    sess = getattr(_THREAD_LOCAL, "session", None)
    if sess is None and requests is not None:
        sess = requests.Session()
        _THREAD_LOCAL.session = sess
    return sess


def _split_batch_result(translated_joined: str, expected: int) -> list[str] | None:
    parts = [p.strip() for p in re.split(r"\s*<\|\|\|>\s*", translated_joined or "")]
    return parts if len(parts) == expected else None


def call_deep_translator(
    batch: list[dict],
    src_lang: str,
    tgt_lang: str,
    retries: int = 2,
) -> list[str]:
    """
    Traduce un lote en Modo Lite (sin LLM):
      1. API rápida de Google Translate (client=gtx + Session keep-alive) en sub-lotes <= 3500 chars.
      2. deep-translator GoogleTranslator / MyMemoryTranslator como respaldo si gtx falla.
    """
    try:
        from deep_translator import GoogleTranslator, MyMemoryTranslator
    except ImportError:
        raise ImportError("Falta 'deep-translator'. Instálalo con: pip install deep-translator")

    g_map = {"jp": "ja", "zh": "zh-CN", "kr": "ko"}
    m_map = {
        "en": "en-US", "es": "es-ES", "ja": "ja-JP", "jp": "ja-JP",
        "zh": "zh-CN", "ko": "ko-KR", "kr": "ko-KR", "fr": "fr-FR",
        "de": "de-DE", "pt": "pt-BR", "it": "it-IT", "ru": "ru-RU",
    }
    src_g = g_map.get(src_lang.strip().lower(), src_lang.strip())
    tgt_g = g_map.get(tgt_lang.strip().lower(), tgt_lang.strip())
    src_m = m_map.get(src_lang.strip().lower(), src_g)
    tgt_m = m_map.get(tgt_lang.strip().lower(), tgt_g)

    texts = [r["protected"] for r in batch]
    if not texts:
        return []

    sep = "\n<|||>\n"
    sess = _get_session()

    def google_endpoint_chunk(items: list[str]) -> list[str] | None:
        if sess is None or not items:
            return None
        joined_chunk = sep.join(items)
        endpoints = [
            (
                "https://clients5.google.com/translate_a/t",
                {"client": "dict-chrome-ex", "sl": src_g, "tl": tgt_g},
                lambda data: data[0] if isinstance(data, list) and data and isinstance(data[0], str)
                else "".join(seg[0] for seg in data[0] if seg and seg[0]) if isinstance(data, list) and data and isinstance(data[0], list)
                else "",
            ),
            (
                "https://translate.googleapis.com/translate_a/single",
                {"client": "gtx", "sl": src_g, "tl": tgt_g, "dt": "t"},
                lambda data: "".join(seg[0] for seg in data[0] if seg and seg[0]),
            ),
        ]
        for url, params, extract_fn in endpoints:
            try:
                resp = sess.post(url, params=params, data={"q": joined_chunk}, timeout=12)
                if resp.status_code != 200:
                    continue
                tr_text = extract_fn(resp.json())
                if not tr_text:
                    continue
                if len(items) == 1:
                    return [tr_text.strip()]
                parts = _split_batch_result(tr_text, len(items))
                if parts is not None:
                    return parts
                if len(items) > 1:
                    mid = len(items) // 2
                    left = google_endpoint_chunk(items[:mid])
                    right = google_endpoint_chunk(items[mid:])
                    if left is not None and right is not None:
                        return left + right
            except Exception:
                continue
        return None

    # 1. Procesar todo el lote en sub-lotes <= 3500 chars usando endpoints rápidos + keep-alive
    if sess is not None:
        gtx_out: list[str] = []
        gtx_ok = True
        g_chunk: list[str] = []
        g_len = 0
        for txt in texts:
            add_len = len(txt) + (len(sep) if g_chunk else 0)
            if g_chunk and g_len + add_len > 3500:
                res_chunk = google_endpoint_chunk(g_chunk)
                if res_chunk is None:
                    gtx_ok = False
                    break
                gtx_out.extend(res_chunk)
                g_chunk = [txt]
                g_len = len(txt)
            else:
                g_chunk.append(txt)
                g_len += add_len
        if gtx_ok and g_chunk:
            res_chunk = google_endpoint_chunk(g_chunk)
            if res_chunk is None:
                gtx_ok = False
            else:
                gtx_out.extend(res_chunk)
        if gtx_ok and len(gtx_out) == len(texts):
            return gtx_out

    # 2. Respaldo deep-translator GoogleTranslator si cabe en 1 petición
    joined = sep.join(texts)
    if len(joined) <= 4500 and len(texts) > 1:
        try:
            tr_g = GoogleTranslator(source=src_g, target=tgt_g).translate(joined) or ""
            parts = _split_batch_result(tr_g, len(texts))
            if parts is not None:
                return parts
        except Exception:
            pass

    # 3. Respaldo MyMemoryTranslator en sub-lotes <= 450 chars
    out: list[str] = []
    mm = MyMemoryTranslator(source=src_m, target=tgt_m)
    chunk: list[str] = []
    chunk_len = 0

    def flush_chunk() -> None:
        if not chunk:
            return
        if len(chunk) > 1:
            try:
                tr_m = mm.translate(sep.join(chunk)) or ""
                parts = _split_batch_result(tr_m, len(chunk))
                if parts is not None:
                    out.extend(parts)
                    return
            except Exception:
                pass
        for txt in chunk:
            val = ""
            for attempt in range(retries + 1):
                try:
                    val = (mm.translate(txt) or "").strip()
                    break
                except Exception:
                    if attempt < retries:
                        time.sleep(0.4 * (attempt + 1))
            out.append(val)

    for txt in texts:
        add_len = len(txt) + (len(sep) if chunk else 0)
        if chunk and chunk_len + add_len > 450:
            flush_chunk()
            chunk = [txt]
            chunk_len = len(txt)
        else:
            chunk.append(txt)
            chunk_len += add_len
    flush_chunk()
    return out


def run_translate(
    csv_path: Path,
    src_lang: str,
    tgt_lang: str,
    model: str = "local-model",
    batch_size: int = 20,
    workers: int = 1,
    glossary_path: Path | None = None,
    lm_url: str = DEFAULT_LM_STUDIO_URL,
    save_every: int = 50,
    lite: bool = False,
    verbose: bool = False,
    context: str = "",
    api_key: str = "",
) -> int:
    """
    Traduce las filas pendientes del CSV.

    Returns
    -------
    int
        Número de filas traducidas.
    """
    rows = read_csv(csv_path)
    all_pending = [i for i, r in enumerate(rows) if not r.get("traduccion", "").strip()]
    pending_indices = [i for i in all_pending if _matches_source_lang(rows[i].get("original", ""), src_lang)]
    skipped_other = len(all_pending) - len(pending_indices)

    if not pending_indices:
        if skipped_other:
            print(f"No hay filas pendientes en '{src_lang}' ({skipped_other} de otros idiomas omitidas).", file=sys.stderr)
        else:
            print("No hay filas pendientes de traducción.", file=sys.stderr)
        return 0

    if skipped_other:
        print(f"Omitidas {skipped_other} filas de otros idiomas distintos a '{src_lang}'.", file=sys.stderr)
    print(f"Filas pendientes: {len(pending_indices)} (lote={batch_size}, workers={workers})", file=sys.stderr)
    glossary = load_glossary(glossary_path)
    if glossary:
        print(f"Glosario cargado: {len(glossary)} términos", file=sys.stderr)

    # Preparar lotes
    batches: list[tuple[list[int], list[dict]]] = []
    for batch_start in range(0, len(pending_indices), batch_size):
        batch_indices = pending_indices[batch_start: batch_start + batch_size]
        batch_protected = []
        for i in batch_indices:
            protected, token_map = protect_tags(rows[i]["original"])
            batch_protected.append({
                **rows[i],
                "protected": protected,
                "token_map": token_map,
            })
        batches.append((batch_indices, batch_protected))

    translated = 0
    reviewed = 0
    done_count = 0
    lock = threading.Lock()

    def _clip(text: str, limit: int = 11) -> str:
        clean = " ".join(text.split())
        return clean if len(clean) <= limit else clean[: limit - 1] + "…"

    def process_result(batch_indices: list[int], batch_protected: list[dict], translations: list[str]) -> None:
        nonlocal translated, reviewed, done_count
        with lock:
            for idx, (prow, raw_trans) in enumerate(zip(batch_protected, translations)):
                original_idx = batch_indices[idx]
                if not raw_trans:
                    rows[original_idx]["traduccion"] = ""
                    continue
                restored = restore_tags(raw_trans, prow["token_map"])
                if not validate_tags(prow["protected"], raw_trans, prow["token_map"]) or re.search(r"%%T\d+%%", restored):
                    rows[original_idx]["traduccion"] = MARK_REVIEW + restored
                    reviewed += 1
                    print(f"[{_clip(prow['original'])}] => [{_clip(restored)}]", file=sys.stderr, flush=True)
                    if verbose:
                        print(f"  ⚠ REVISAR: {prow['original'][:50]!r}", file=sys.stderr)
                else:
                    rows[original_idx]["traduccion"] = restored
                    translated += 1
                    print(f"[{_clip(prow['original'])}] => [{_clip(restored)}]", file=sys.stderr, flush=True)
                    if verbose:
                        print(f"  ✓ {prow['original'][:40]!r} → {restored[:40]!r}", file=sys.stderr)

            write_csv(csv_path, rows)
            done_count += len(batch_indices)
            print(
                f"  Progreso: {done_count}/{len(pending_indices)} "
                f"({translated} OK, {reviewed} para revisar)",
                file=sys.stderr,
            )

    def translate_batch(batch_protected: list[dict]) -> list[str]:
        if lite:
            return call_deep_translator(batch_protected, src_lang, tgt_lang)
        return call_lm_studio(batch_protected, src_lang, tgt_lang, glossary, model, lm_url, context=context, api_key=api_key)

    workers = max(1, int(workers))
    if workers == 1:
        for batch_indices, batch_protected in batches:
            translations = translate_batch(batch_protected)
            process_result(batch_indices, batch_protected, translations)
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(translate_batch, batch_protected): (batch_indices, batch_protected)
                for batch_indices, batch_protected in batches
            }
            for fut in as_completed(futures):
                batch_indices, batch_protected = futures[fut]
                translations = fut.result()
                process_result(batch_indices, batch_protected, translations)

    print(
        f"\nTraducción completada: {translated} OK, {reviewed} marcadas para revisar.",
        file=sys.stderr,
    )
    return translated

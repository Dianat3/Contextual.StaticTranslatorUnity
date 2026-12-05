using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;

namespace StaticTranslatorLoader
{
    /// <summary>
    /// Carga el CSV de traducciones y expone un diccionario id→traduccion.
    ///
    /// El id se calcula con la MISMA normalización que csv_io.py en Python
    /// (ver IdHash.cs).  Si cambias la lógica aquí, cámbiala también en Python.
    /// </summary>
    public static class CsvLoader
    {
        // Diccionario principal: id → traduccion
        private static Dictionary<string, string> _translations = new();

        // Para debug: id → original (facilita detectar colisiones)
        private static Dictionary<string, string> _originals = new();

        // Índice por primer carácter para animación typewriter (prefijos parciales)
        private static Dictionary<char, List<(string orig, string trans)>> _prefixIndex = new();

        // Plantillas con placeholders tipo [Name:Heroine], {0}, {player}
        private sealed class TemplateEntry
        {
            public readonly Regex Pattern;
            public readonly List<string> Placeholders;
            public readonly string Translation;

            public TemplateEntry(Regex pattern, List<string> placeholders, string translation)
            {
                Pattern = pattern;
                Placeholders = placeholders;
                Translation = translation;
            }
        }

        private static readonly Regex _placeholderRegex = new(
            @"(\[[^\[\]\r\n]{1,32}\]|@?\{[^\{\}\r\n]{1,32}\}|<(?!/)(?!(?:b|i|u|s|sup|sub|color|size|font|material|sprite|align|alpha|br|cspace|indent|line-height|line-indent|link|lowercase|uppercase|smallcaps|margin|mark|mspace|nobr|noparse|page|pos|rotate|space|style|voffset|width)(?:\b|=))[a-zA-Z_][^<>\r\n]{0,31}>|\|)",
            RegexOptions.Compiled);
        private static readonly List<TemplateEntry> _templates = new();

        private static readonly Regex _effectTagRx = new Regex(
            @"<(?:/)?[a-zA-Z][a-zA-Z0-9_=#-]*(?:\s+[^<>]*)?>|(?<!@)\{(?:/)?[a-zA-Z][a-zA-Z0-9_=#-]*(?:\s+[^{}]*)?\}",
            RegexOptions.Compiled);
        private static readonly Regex _sentenceSplitRx = new Regex(
            @"(?<=[.!?…]+)(?:\s+|(?=[A-Z]))",
            RegexOptions.Compiled);

        private static readonly Dictionary<int, string> _instanceOriginals = new Dictionary<int, string>();
        private static readonly List<string> _recentIds = new List<string>(64);
        private static readonly Dictionary<string, string> _aliasToCsvId = new Dictionary<string, string>(StringComparer.Ordinal);

        public static bool IsLoaded { get; private set; }
        public static int Count => _translations.Count;
        public static string? LoadedCsvPath { get; private set; }

        public static void RememberOriginal(int instanceId, string original)
        {
            if (string.IsNullOrEmpty(original)) return;
            if (_instanceOriginals.Count > 2048) _instanceOriginals.Clear();
            _instanceOriginals[instanceId] = original;
        }

        public static bool TryGetOriginal(int instanceId, out string original) =>
            _instanceOriginals.TryGetValue(instanceId, out original!);

        public static bool Reload()
        {
            if (string.IsNullOrEmpty(LoadedCsvPath))
                return false;
            Load(LoadedCsvPath!);
            return IsLoaded;
        }

        // -----------------------------------------------------------------------
        // Carga
        // -----------------------------------------------------------------------

        /// <summary>
        /// Carga el CSV desde la ruta indicada.
        /// Llama a este método desde Plugin.Awake().
        /// </summary>
        public static void Load(string csvPath)
        {
            if (!File.Exists(csvPath))
            {
                Plugin.Log.LogWarning($"[StaticTranslator] CSV no encontrado: {csvPath}");
                return;
            }

            LoadedCsvPath = csvPath;
            _translations.Clear();
            _originals.Clear();
            _prefixIndex.Clear();
            _templates.Clear();
            _aliasToCsvId.Clear();

            try
            {
                // Usar FileShare.ReadWrite para poder recargar (F7) aunque el CSV esté abierto en un editor
                using var fs = new FileStream(csvPath, FileMode.Open, FileAccess.Read, FileShare.ReadWrite);
                using var reader = new StreamReader(fs, new UTF8Encoding(true));
                var csv = new SimpleCsvReader(reader);

                // Leer cabecera
                var header = csv.ReadRow();
                if (header == null) return;

                int idCol       = Array.IndexOf(header, "id");
                int origCol     = Array.IndexOf(header, "original");
                int transCol    = Array.IndexOf(header, "traduccion");

                if (idCol < 0 || origCol < 0 || transCol < 0)
                {
                    Plugin.Log.LogError("[StaticTranslator] CSV con columnas incorrectas. Se esperan: id, original, traduccion");
                    return;
                }

                string[]? row;
                while ((row = csv.ReadRow()) != null)
                {
                    if (row.Length <= Math.Max(idCol, Math.Max(origCol, transCol)))
                        continue;

                    string id          = row[idCol].Trim();
                    string traduccion  = row[transCol];

                    if (string.IsNullOrEmpty(id) || string.IsNullOrEmpty(traduccion))
                        continue;

                    _translations[id] = traduccion;

                    string normOrig = IdHash.Normalize(row[origCol]);
                    if (normOrig.Length >= 4)
                    {
                        char first = normOrig[0];
                        if (!_prefixIndex.TryGetValue(first, out var bucket))
                        {
                            bucket = new List<(string orig, string trans)>();
                            _prefixIndex[first] = bucket;
                        }
                        bucket.Add((normOrig, traduccion));
                    }

                    TryRegisterTemplate(normOrig, traduccion);

                    // Respaldo sin tags de efecto (<shake>, <wiggle>, {bounce}, etc.)
                    // por si el motor/TextAnimator quita las etiquetas antes de TMP_Text.text
                    if (normOrig.IndexOf('<') >= 0 || normOrig.IndexOf('{') >= 0)
                    {
                        string strippedOrig = IdHash.Normalize(_effectTagRx.Replace(normOrig, ""));
                        if (!string.IsNullOrEmpty(strippedOrig) && strippedOrig != normOrig)
                        {
                            string strippedTrans = _effectTagRx.Replace(traduccion, "").Trim();
                            if (!string.IsNullOrEmpty(strippedTrans))
                            {
                                string strippedId = IdHash.Compute(strippedOrig);
                                if (!_translations.ContainsKey(strippedId))
                                {
                                    _translations[strippedId] = strippedTrans;
                                    _aliasToCsvId[strippedId] = id;
                                    if (strippedOrig.Length >= 4)
                                    {
                                        char sf = strippedOrig[0];
                                        if (!_prefixIndex.TryGetValue(sf, out var sbucket))
                                        {
                                            sbucket = new List<(string orig, string trans)>();
                                            _prefixIndex[sf] = sbucket;
                                        }
                                        sbucket.Add((strippedOrig, strippedTrans));
                                    }
                                    TryRegisterTemplate(strippedOrig, strippedTrans);
                                }
                            }
                        }
                    }

                    // Respaldo sin '|' (en varios juegos '|' es marcador de pausa que se elimina al mostrar)
                    if (normOrig.IndexOf('|') >= 0)
                    {
                        string noPipeOrig = IdHash.Normalize(normOrig.Replace("|", ""));
                        if (!string.IsNullOrEmpty(noPipeOrig) && noPipeOrig != normOrig)
                        {
                            string noPipeTrans = traduccion.Replace("|", "").Trim();
                            if (!string.IsNullOrEmpty(noPipeTrans))
                            {
                                string noPipeId = IdHash.Compute(noPipeOrig);
                                if (!_translations.ContainsKey(noPipeId))
                                {
                                    _translations[noPipeId] = noPipeTrans;
                                    _aliasToCsvId[noPipeId] = id;
                                    if (noPipeOrig.Length >= 4)
                                    {
                                        char pf = noPipeOrig[0];
                                        if (!_prefixIndex.TryGetValue(pf, out var pbucket))
                                        {
                                            pbucket = new List<(string orig, string trans)>();
                                            _prefixIndex[pf] = pbucket;
                                        }
                                        pbucket.Add((noPipeOrig, noPipeTrans));
                                    }
                                    TryRegisterTemplate(noPipeOrig, noPipeTrans);
                                }
                            }
                        }
                    }

                    _originals[id] = row[origCol];
                }

                IsLoaded = true;
                Plugin.Log.LogInfo($"[StaticTranslator] CSV cargado: {_translations.Count} traducciones desde {csvPath}");
            }
            catch (Exception ex)
            {
                Plugin.Log.LogError($"[StaticTranslator] Error al leer el CSV: {ex}");
            }
        }

        // -----------------------------------------------------------------------
        // Búsqueda
        // -----------------------------------------------------------------------

        public static IEnumerable<string> AllTranslations => _translations.Values;

        /// <summary>
        /// Busca la traducción de un texto.
        /// Devuelve null si no hay traducción (el llamador decide qué hacer).
        /// </summary>
        public static string? Translate(string original)
        {
            if (!IsLoaded || string.IsNullOrEmpty(original))
                return null;

            string? direct = TranslateSingle(original);
            if (direct != null)
                return PostProcess(direct);

            // Si el texto tiene múltiples líneas concatenadas (ej. 2 líneas de un TextAsset),
            // intentar traducir línea por línea.
            if (original.IndexOf('\n') >= 0)
            {
                string[] lines = original.Replace("\r\n", "\n").Replace("\r", "\n").Split('\n');
                bool anyTranslated = false;
                for (int i = 0; i < lines.Length; i++)
                {
                    if (string.IsNullOrWhiteSpace(lines[i]))
                        continue;
                    string? tr = TranslateSingle(lines[i]) ?? TranslateBySentences(lines[i]);
                    if (tr != null)
                    {
                        lines[i] = tr;
                        anyTranslated = true;
                    }
                }
                if (anyTranslated)
                    return PostProcess(string.Join("\n", lines));
            }

            // Respaldo oración por oración cuando el juego concatena dos segmentos
            // en una misma línea (ej. "Morning... " + "You're up early.")
            string? bySentences = TranslateBySentences(original);
            if (bySentences != null)
                return PostProcess(bySentences);

            return null;
        }

        private static string? TranslateBySentences(string text)
        {
            if (string.IsNullOrWhiteSpace(text))
                return null;
            string[] parts = _sentenceSplitRx.Split(text.Trim());
            if (parts.Length < 2)
                return null;
            bool anyTranslated = false;
            for (int i = 0; i < parts.Length; i++)
            {
                string p = parts[i].Trim();
                if (string.IsNullOrEmpty(p))
                    continue;
                string? tr = TranslateSingle(p);
                if (tr != null)
                {
                    parts[i] = tr;
                    anyTranslated = true;
                }
            }
            return anyTranslated ? string.Join(" ", parts) : null;
        }

        private static string PostProcess(string text)
        {
            if (!Plugin.Config_StripAccents.Value)
                return text;
            return StripAccents(text);
        }

        public static string StripAccents(string text)
        {
            if (string.IsNullOrEmpty(text)) return text;
            string formD = text.Normalize(NormalizationForm.FormD);
            var sb = new StringBuilder(formD.Length);
            for (int i = 0; i < formD.Length; i++)
            {
                char ch = formD[i];
                if (ch == '¿' || ch == '¡')
                    continue;
                if (System.Globalization.CharUnicodeInfo.GetUnicodeCategory(ch) !=
                    System.Globalization.UnicodeCategory.NonSpacingMark)
                {
                    sb.Append(ch);
                }
            }
            return sb.ToString().Normalize(NormalizationForm.FormC);
        }

        private static string? TranslateSingle(string original)
        {
            string id = IdHash.Compute(original);
            if (_translations.TryGetValue(id, out var trans))
            {
                RecordRecent(id);
                return trans;
            }

            return TranslateTemplate(original);
        }

        private static void RecordRecent(string id)
        {
            string csvId = _aliasToCsvId.TryGetValue(id, out var realId) ? realId : id;
            if (!_originals.ContainsKey(csvId)) return;
            if (_recentIds.Count > 0 && _recentIds[0] == csvId) return;
            _recentIds.Remove(csvId);
            _recentIds.Insert(0, csvId);
            if (_recentIds.Count > 60)
                _recentIds.RemoveAt(_recentIds.Count - 1);
        }

        public static List<(string Id, string Original, string Translation)> GetRecentEntries(int limit = 40)
        {
            var result = new List<(string, string, string)>();
            foreach (string id in _recentIds)
            {
                if (_originals.TryGetValue(id, out var orig) && _translations.TryGetValue(id, out var tr))
                {
                    result.Add((id, orig, tr));
                    if (result.Count >= limit) break;
                }
            }
            return result;
        }

        public static List<(string Id, string Original, string Translation)> SearchEntries(string query, int limit = 40)
        {
            var result = new List<(string, string, string)>();
            string q = query?.Trim() ?? string.Empty;
            if (string.IsNullOrEmpty(q))
                return GetRecentEntries(limit);

            foreach (var kv in _originals)
            {
                string id = kv.Key;
                string orig = kv.Value;
                if (!_translations.TryGetValue(id, out var tr)) continue;
                if (orig.IndexOf(q, StringComparison.OrdinalIgnoreCase) >= 0 ||
                    tr.IndexOf(q, StringComparison.OrdinalIgnoreCase) >= 0)
                {
                    result.Add((id, orig, tr));
                    if (result.Count >= limit) break;
                }
            }
            return result;
        }

        public static bool UpdateAndSave(string id, string newTranslation)
        {
            if (string.IsNullOrEmpty(LoadedCsvPath) || !File.Exists(LoadedCsvPath))
                return false;

            try
            {
                var allRows = new List<string[]>();
                string[]? header;
                using (var fs = new FileStream(LoadedCsvPath, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
                using (var reader = new StreamReader(fs, new UTF8Encoding(true)))
                {
                    var csv = new SimpleCsvReader(reader);
                    header = csv.ReadRow();
                    if (header == null) return false;
                    allRows.Add(header);

                    int idCol = Array.IndexOf(header, "id");
                    int transCol = Array.IndexOf(header, "traduccion");
                    if (idCol < 0 || transCol < 0) return false;

                    string[]? row;
                    while ((row = csv.ReadRow()) != null)
                    {
                        if (row.Length > Math.Max(idCol, transCol) && row[idCol].Trim() == id)
                            row[transCol] = newTranslation;
                        allRows.Add(row);
                    }
                }

                using (var fs = new FileStream(LoadedCsvPath, FileMode.Create, FileAccess.Write, FileShare.Read))
                using (var writer = new StreamWriter(fs, new UTF8Encoding(true)))
                {
                    foreach (var row in allRows)
                    {
                        for (int i = 0; i < row.Length; i++)
                        {
                            if (i > 0) writer.Write(',');
                            writer.Write(EscapeCsvField(row[i]));
                        }
                        writer.Write("\r\n");
                    }
                }

                Reload();
                return true;
            }
            catch (Exception ex)
            {
                Plugin.Log.LogError($"[StaticTranslator] Error al guardar edición en CSV: {ex.Message}");
                return false;
            }
        }

        private static string EscapeCsvField(string? field)
        {
            if (string.IsNullOrEmpty(field)) return string.Empty;
            if (field!.IndexOfAny(new[] { ',', '"', '\r', '\n' }) >= 0)
                return "\"" + field.Replace("\"", "\"\"") + "\"";
            return field;
        }

        private static void TryRegisterTemplate(string normOrig, string traduccion)
        {
            var matches = _placeholderRegex.Matches(normOrig);
            if (matches.Count == 0 || matches.Count > 4)
                return;

            // Exigir suficiente texto fijo alrededor para evitar falsos positivos
            string withoutTags = _placeholderRegex.Replace(normOrig, "").Trim();
            if (withoutTags.Length < 6)
                return;

            var sb = new StringBuilder("^");
            var placeholders = new List<string>(matches.Count);
            int last = 0;

            foreach (Match m in matches)
            {
                if (m.Index > last)
                    sb.Append(Regex.Escape(normOrig.Substring(last, m.Index - last)));
                sb.Append("(.+?)");
                placeholders.Add(m.Value);
                last = m.Index + m.Length;
            }
            if (last < normOrig.Length)
                sb.Append(Regex.Escape(normOrig.Substring(last)));
            sb.Append("$");

            _templates.Add(new TemplateEntry(
                new Regex(sb.ToString(), RegexOptions.Compiled | RegexOptions.Singleline),
                placeholders,
                traduccion));
        }

        private static string? TranslateTemplate(string original)
        {
            if (_templates.Count == 0)
                return null;

            string norm = IdHash.Normalize(original);
            foreach (var tpl in _templates)
            {
                var m = tpl.Pattern.Match(norm);
                if (!m.Success)
                    continue;

                string result = tpl.Translation;
                int searchFrom = 0;
                for (int i = 0; i < tpl.Placeholders.Count; i++)
                {
                    string placeholder = tpl.Placeholders[i];
                    string captured = m.Groups[i + 1].Value;
                    int idx = result.IndexOf(placeholder, searchFrom, StringComparison.Ordinal);
                    if (idx < 0)
                        idx = result.IndexOf(placeholder, StringComparison.Ordinal);
                    if (idx >= 0)
                    {
                        result = result.Substring(0, idx) + captured + result.Substring(idx + placeholder.Length);
                        searchFrom = idx + captured.Length;
                    }
                }
                return result;
            }
            return null;
        }

        /// <summary>
        /// Traducción parcial para animaciones typewriter (Substring(0, i)):
        /// si partial es prefijo de un texto original en el CSV, devuelve la
        /// porción proporcional del texto traducido.
        /// </summary>
        public static string? TranslatePrefix(string partial)
        {
            if (!IsLoaded || string.IsNullOrEmpty(partial))
                return null;

            // Si hay saltos de línea (ej. línea 1 completa + línea 2 animándose),
            // traducir las líneas anteriores y animar la última línea.
            int lastNl = partial.LastIndexOf('\n');
            if (lastNl >= 0)
            {
                string head = partial.Substring(0, lastNl);
                string tail = partial.Substring(lastNl + 1);
                string headTr = Translate(head) ?? head;
                string? tailTr = string.IsNullOrEmpty(tail)
                    ? ""
                    : (Translate(tail) ?? TranslatePrefixSingle(tail));
                if (headTr != head || tailTr != null)
                    return headTr + "\n" + (tailTr ?? tail);
                return null;
            }

            return TranslatePrefixSingle(partial);
        }

        private static string? TranslatePrefixSingle(string partial)
        {
            string norm = IdHash.Normalize(partial);
            if (norm.Length == 0)
                return null;

            if (!_prefixIndex.TryGetValue(norm[0], out var bucket))
                return null;

            (string orig, string trans)? match = null;
            int matches = 0;

            foreach (var entry in bucket)
            {
                if (entry.orig.Length > norm.Length && entry.orig.StartsWith(norm, StringComparison.Ordinal))
                {
                    match ??= entry;
                    matches++;
                    if (matches > 1 && norm.Length < 3)
                        break;
                }
            }

            if (match == null)
                return null;

            // Si hay ambigüedad en los primeros 1-2 caracteres, esperar al siguiente carácter
            if (matches > 1 && norm.Length < 3)
                return null;

            var (fullOrig, fullTrans) = match.Value;
            float ratio = (float)norm.Length / fullOrig.Length;
            int targetLen = Math.Max(1, Math.Min(fullTrans.Length, (int)Math.Round(fullTrans.Length * ratio)));

            // Evitar cortar en medio de una etiqueta rich text <...>
            int openTag = fullTrans.LastIndexOf('<', targetLen - 1);
            if (openTag >= 0)
            {
                int closeTag = fullTrans.IndexOf('>', openTag);
                if (closeTag >= targetLen)
                    targetLen = closeTag + 1;
            }

            return fullTrans.Substring(0, Math.Min(targetLen, fullTrans.Length));
        }

        /// <summary>
        /// Versión para texto dinámico: si no hay traducción, devuelve el
        /// original con el prefijo de marcado (configurable) para que el
        /// usuario sepa que falta traducción.
        /// </summary>
        public static string TranslateOrMark(string original)
        {
            var trans = Translate(original);
            if (trans != null)
                return trans;

            if (Plugin.Config_MarkMissing.Value && SeemsTranslatable(original))
                return Plugin.Config_MissingPrefix.Value + original;

            return original;
        }

        // -----------------------------------------------------------------------
        // Heurística "parece texto humano" (misma lógica que is_translatable en Python)
        // -----------------------------------------------------------------------

        private static readonly Regex _noLetters = new Regex(@"^\P{L}+$", RegexOptions.Compiled);
        private static readonly Regex _guidFull  = new Regex(@"^[0-9a-fA-F]{32}$", RegexOptions.Compiled);
        private static readonly Regex _guidDash  = new Regex(
            @"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$",
            RegexOptions.Compiled);

        private static bool SeemsTranslatable(string text)
        {
            if (string.IsNullOrWhiteSpace(text) || text.Trim().Length < 2)
                return false;
            var t = text.Trim();
            if (_noLetters.IsMatch(t)) return false;
            if (_guidFull.IsMatch(t))  return false;
            if (_guidDash.IsMatch(t))  return false;
            return true;
        }
    }
}

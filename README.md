# Contextual.StaticTranslatorUnity

**Contextual.StaticTranslatorUnity** is a desktop (**PyQt6** GUI) and CLI tool for **offline extraction, contextual LLM translation, and runtime injection** for **Unity** games on Windows PC (**Mono x86/x64** and **IL2CPP x64**, including **Unity 6**), without modifying or redistributing original game files.

---

## Why Contextual Translation?

Traditional real-time auto-translators translate strings one by one on the fly with zero awareness of the game's setting, tone, or characters—leading to immersion-breaking errors (e.g., translating a `"Quit"` menu button as `"Stop smoking"`, misgendering the protagonist, or mangling dialogue tags).

**Contextual.StaticTranslatorUnity** takes a different approach:
- **Offline full-game extraction:** Reads all translatable text from the game into a single editable UTF-8 CSV before you play—zero network lag or stuttering in-game.
- **Contextual LLM translation:** Feeds batches of dialogue and UI strings to a local (**LM Studio**) or remote **OpenAI-compatible LLM** along with **custom game context** (protagonist gender, genre, tone, character relationships) and an optional **glossary**, using *Structured Outputs* (`json_schema`) for strict 1-to-1 fidelity.
- **Tag & placeholder preservation:** Protects Unity rich-text tags (`<color=...>`, `<b>`), effect tags (`<shake>`, `<wiggle>`), dialogue placeholders (`@{player}`, `[Name:Heroine]`, `{0}`, `%s`, `\n`, `|`) before sending to the model and validates them on restore.
- **Non-destructive runtime injection:** Loads translations in memory via **BepInEx + HarmonyX** with instant `F6` toggle, leaving original game assets untouched.

---

## Architecture Overview

The project consists of two independent components:

1. **Offline Preparation Tool (`cli/`)** — Python 3.11+ (PyQt6 GUI + Click CLI, packagable via PyInstaller). Scans game files read-only, extracts text to CSV, translates in batches, and deploys the mod into the game directory.
2. **Runtime Loaders (`loader/`)** — C# **BepInEx** plugins (`StaticTranslatorLoader.dll` for Mono, `StaticTranslatorLoader.IL2CPP.dll` for IL2CPP) that intercept text rendering in memory using **HarmonyX**.

```text
[Game Directory]
   │
   ▼  (1. extract_cmd.py — read-only offline scan)
[static_translator.csv]  (SHA-1 id, original, traduccion, tipo, origen)
   │
   ▼  (2. translate_cmd.py — Contextual LLM / Lite Mode)
[Translated CSV]
   │
   ▼  (3. install_cmd.py — 100% offline with bundled BepInEx & loaders)
[Game/BepInEx/plugins/StaticTranslator/textos.csv + Loader + config]
   │
   ▼  (4. On game launch — HarmonyX hooks in memory)
[Translated text in-game, original assets untouched]
```

---

## How Each Component Works

### 1. Static Extraction (`cli/static_translator/extract_cmd.py`)
Scans game files on disk in read-only mode without launching the game:

- **Automatic backend & architecture detection (`backend/detect.py`, `install_cmd.py`)**:
  - Detects **Mono** (`Managed/Assembly-CSharp.dll`) vs **IL2CPP** (`GameAssembly.dll` + `global-metadata.dat`).
  - Detects PE architecture (**32-bit `x86`** vs **64-bit `x64`**).
- **Stripped typetree resolution (`backend/typetree.py`, `backend/cpp2il.py`)**:
  - Uses `TypeTreeGeneratorAPI` (`pythonnet`) over `Managed/` DLLs (Mono) or `load_il2cpp()` / `Cpp2IL` dummy assemblies (IL2CPP) to reconstruct `MonoBehaviour` and `ScriptableObject` layouts when builds strip typetrees.
- **Specialized extractors (`extractors/`)**:
  - `tmp.py` / `ugui_text.py` / `textmesh.py` / `dropdown.py`: standard **TextMeshPro**, **UGUI (`UnityEngine.UI.Text`)**, **`TextMesh`**, and **`Dropdown` / `TMP_Dropdown`** components.
  - `textasset.py`: `TextAsset` files with automatic format detection by extension **or content** (JSON, TSV, CSV, XML/UXML, YAML, key-value pairs, or plain text), skipping binary blobs and internal Unity test metadata.
  - `custom_mono.py`: generic extractor for game-specific `MonoBehaviour` and `ScriptableObject` assets (dialogues, chapters, items, localization tables), including a **binary fallback** (`StringTable` / string scan) when typetrees are unavailable.
  - `dotnet_us.py` (Mono): reads the `#US` (*User Strings*) heap from `Assembly-CSharp.dll` for hardcoded C# strings.
  - `il2cpp_metadata.py` (IL2CPP): reads the `stringLiteral` table from `global-metadata.dat` while filtering engine/runtime noise.
- **Language filtering & CSV contract (`csv_io.py`)**:
  - Optionally filters by source language (`--src`), deduplicates by content, and outputs a UTF-8 CSV (`id,original,traduccion,tipo,origen`) using:
    ```text
    id = sha1(normalize(original))[:16]
    ```
  - `normalize()` is identical in Python and C# to guarantee exact runtime hash matching.

### 2. Contextual Batch Translation (`cli/static_translator/translate_cmd.py`)
Reads the CSV and translates only pending rows (empty `traduccion`), saving progress after every batch (resumable and cancellable at any time):

- **Contextual LLM Mode (Recommended — LM Studio / OpenAI-compatible APIs)**:
  - Sends batches in JSON using *Structured Outputs* (`response_format: json_schema`) for strict 1-to-1 mapping.
  - Supports **Extra Context** (`--context`) to guide tone, protagonist gender, and lore, **custom glossaries** (`--glossary`), **parallel workers** (`--workers`), and **API keys** (`--api-key`) for local or cloud endpoints.
- **Tag & placeholder protection (`protect_tags`)**: replaces rich-text tags (`<color=...>`, `<b>`), effect tags (`<shake>`), bracketed markers (`[Name:Heroine]`), variables (`@{...}`), pause/split pipes (`|`), and format specifiers (`{0}`, `%s`, `\n`) with neutral `%%T0%%` tokens before translation, then restores and validates them afterward.
- **Lite Mode (`--lite`)**: lightweight fallback requiring no GPU or LLM, using `deep-translator` (Google Translate / MyMemory) in batches.

### 3. Integrated Offline Installer (`cli/static_translator/install_cmd.py`)
Deploys the mod into the game folder using bundled packages in `static_translator/bepinex/` and `static_translator/loader/` (**100% offline**):

- **Mono x64**: installs **BepInEx `5.4.23.2` (`win_x64`)** + `StaticTranslatorLoader.dll` (`net471`). Automatically deploys `unstripped_corlib_win_x64.zip` and configures `dll_search_path_override` in `doorstop_config.ini` for builds with stripped corlibs.
- **Mono x86 (32-bit)**: installs **BepInEx `5.4.23.6` (`win_x86`)** + `StaticTranslatorLoader.dll` (`net471`).
- **IL2CPP x64 (incl. Unity 6 / metadata v31)**: installs **BepInEx `6.0.0-be.793`** + `StaticTranslatorLoader.IL2CPP.dll` (`net6.0`).
- Copies the translated CSV to `BepInEx/plugins/StaticTranslator/textos.csv` and writes visual settings (`FontScale`, `AutoFit`, `CustomFont`, `Debug`, etc.) to `BepInEx/config/com.static_translator.loader.cfg`.

### 4. Runtime Loaders (`loader/StaticTranslatorLoader` & `loader/StaticTranslatorLoader.IL2CPP`)
BepInEx plugins that intercept UI text rendering via **HarmonyX** without modifying game files:

- **Supported UI systems**:
  - `TMPro.TMP_Text` (`text` setter and `SetText` overloads bound dynamically with `[HarmonyArgument(0)]` for cross-version TMP compatibility)
  - `Febucci.TextAnimator` (`TAnimPlayerBase.ShowText`, `TypewriterCore.ShowText`, `TextAnimator.SetText`) to preserve `<shake>`, `<wiggle>`, `<bounce>` effects
  - `UnityEngine.UI.Text` (UGUI) and `UnityEngine.TextMesh`
  - `UnityEngine.UI.Dropdown` and `TMPro.TMP_Dropdown`
  - `UnityEngine.UIElements.TextElement` (UI Toolkit / UIElements)
  - `UILabel` (NGUI), `FairyGUI.GTextField` / `GObject` (FairyGUI), and `UnityEngine.GUIContent` (IMGUI)
- **In-memory translation lookup (`CsvLoader.cs`)**:
  - `O(1)` exact lookup by SHA-1 hash.
  - **Template matching** for dynamic runtime variables (`@{...}`, `<...>`, `[...]`, `|`).
  - Automatic fallback indexing for stripped effect tags (`<shake>`) and pause markers (`|`).
  - Line-by-line fallback for `\n`-concatenated blocks and optional *typewriter* prefix matching.
- **Cross-version compatibility & hotkeys**:
  - Protected `RunnerBehaviour` (`HideFlags.HideAndDontSave` + `DontDestroyOnLoad`) for scene rescanning and live hotkeys:
    - **`F6`**: instant toggle between original and translated text.
    - **`F7`**: hot-reload `textos.csv` from disk and update on-screen text immediately without restarting the game.
    - **`F8`**: open/close the **in-game live translation editor** (Mono & IL2CPP) to search, edit, save to CSV, and apply changes live on screen.
  - Reflection-based access for Unity/TMP members that differ across engine versions (e.g., `TMP_Asset.material` field vs property, `TMP_FontAsset.CreateFontAsset(Font)` for universal `CustomFont` support).
  - **`TextStyleHelper.cs` & `StripAccents`**: `FontScale`, smart `AutoFit` (respecting native `AutoSize`, `Overflow`, and World-Space text), custom `.ttf`/`.otf`/OS font loading, and optional `StripAccents` (`--strip-accents`) for game fonts lacking accented glyphs (`áéíóúñ¿¡`).

### 5. Desktop GUI (`cli/static_translator/gui.py`)
**PyQt6** desktop interface wrapping the full workflow (`extract` → `translate` → `install` or individual stages):
- Game folder & CSV auto-linking, source/target language selectors, **Context** input, **Workers**, **Lite Mode** toggle, API settings, glossary, and visual mod options.
- Integrated progress bar in the Game card and clean **User Mode** vs **Debug Mode** live log (`[Hello] => [Hola]`).

---

## Repository Structure

```text
cli/
  cli_entry.py                 # PyInstaller entry point
  static_translator.spec       # Packaging config (PyInstaller onedir)
  static_translator/
    __main__.py                # Click CLI: gui, extract, translate, auto
    gui.py                     # PyQt6 desktop GUI
    icons.py                   # Embedded Lucide-style SVG vector icons
    auto_cmd.py                # Orchestrator: extract → translate → install
    csv_io.py                  # CSV contract, UTF-8 sanitization & SHA-1 hashing
    extract_cmd.py             # Offline asset & metadata extraction
    translate_cmd.py           # Batch translation (Contextual LLM json_schema / Lite Mode)
    install_cmd.py             # x86/x64 detection & offline BepInEx/loader deployment
    assets/                    # GUI images and icons
    backend/                   # Mono/IL2CPP detection, Cpp2IL & TypeTreeGeneratorAPI
    extractors/                # Per-component/asset extractors
    bepinex/                   # Bundled BepInEx 5 (x64/x86), unstripped corlibs & BepInEx 6 IL2CPP
    loader/                    # Pre-built Mono & IL2CPP loader DLLs

loader/
  StaticTranslatorLoader/        # BepInEx 5 plugin (Mono, net471)
  StaticTranslatorLoader.IL2CPP/ # BepInEx 6 plugin (IL2CPP, net6.0)
```

---

## Usage (GUI & CLI)

### Standalone Executable (Windows)
Run `cli/dist/static-translator/static-translator.exe` (bundles the GUI, extractors, BepInEx packages, and both loaders).

### From Source (Python 3.11+)
```powershell
cd cli
python -m static_translator          # Launch the PyQt6 GUI
python -m static_translator --help   # List CLI commands (gui, extract, translate, auto)
```

### Build the Executable
```powershell
cd cli
python -m PyInstaller static_translator.spec --clean --noconfirm
```

---

## Known Issues

- **Unity `6000.4+` (Unity 6.4) with IL2CPP:** The latest available **BepInEx 6 (`6.0.0-be.793`)** build is still experimental on Unity 6.4. `Il2CppInteropGen` can emit duplicate `<>O` internal types in `BepInEx/interop/UnityEngine.CoreModule.dll` (blocking chainloader startup) and `coreclr.dll` may crash (`0xc0000005`) during gameplay due to runtime changes (`Class::Init signatures have been exhausted`). This will be resolved once BepInEx releases a build with official Unity 6.4 support.
- **IL2CPP metadata v39 (Unity 6.3+) `MonoBehaviour` extraction:** `Cpp2IL 2022.0.7` and `TypeTreeGeneratorAPI` currently support up to metadata v29–v31; on v39 games, `TextAsset` files (JSON, TSV, CSV, plain text) extract normally, but stripped `MonoBehaviour` assets may not be readable.
- **Inconsistent Pronouns & Grammatical Gender:** Because strings are extracted into batches without full scene/speaker graphs, pronouns and grammatical gender (e.g., *you* / *I* translated into gendered languages like Spanish) may not always stay 100% consistent across all lines. Providing character and protagonist details in **Extra Context** (LLM Mode) significantly reduces this issue.
- **Lite Mode (Google Translate / MyMemory):** Because public machine-translation endpoints do not accept game context, isolated UI labels (such as `Quit` or `Back`) may be translated out of context, and throughput may slow down after several batches due to rate limits. **Contextual LLM Mode** is strongly recommended for quality.
- **Windows PC only:** Android (`.apk`) games are not currently supported, as Android does not provide Doorstop/BepInEx-style runtime DLL injection and requires APK repacking and re-signing.

---

## Roadmap

- [ ] **Built-in & Custom Glossary Support in GUI:** Add a glossary editor/selector in the PyQt6 GUI (plus a default game-UI glossary for common terms like `Quit`, `Back`, `Continue`, `Load`, etc.) so both LLM and Lite Mode produce consistent terminology.
- [ ] **Optional Local Offline Translation Model:** Add an on-demand downloadable offline model (e.g., lightweight CPU neural models like `Argos Translate` / `Opus-MT` via `CTranslate2`, or an optional small quantized GGUF LLM) so Lite Mode no longer depends on public Google Translate / MyMemory endpoints.
- [ ] **Unity 6.4+ (`6000.4.x`) IL2CPP Support:** Update the bundled BepInEx 6 package once an official build supports Unity 6.4 without `<>O` interop collisions or `coreclr.dll` crashes.
- [ ] **Additional Game Engines:** Expand support beyond Unity to **Ren'Py** (`game/tl/` generation) and **RPG Maker** (MV/MZ JSON & XP/VX Ace).

---

## Legal Notice & Third-Party Components

### Nature of the Tool
- **Contextual.StaticTranslatorUnity does not include, distribute, or link any copyrighted game content.**
- The tool performs strictly local read-only inspection of files already owned on the user's machine, generating external CSV translations and loading them in memory via BepInEx. Original game files remain untouched and the mod can be uninstalled at any time by removing the `BepInEx` folder, `winhttp.dll`, and `doorstop_config.ini`.
- Users are responsible for how they use generated translations and for complying with the licenses and terms of service of their games and any external services used (LM Studio, OpenAI-compatible APIs, Google Translate / MyMemory).

### Third-Party Dependencies & Licenses
This project uses or bundles the following open-source libraries and tools under their respective licenses:
- **BepInEx** (`5.4.23.2`, `5.4.23.6`, and `6.0.0-be.793`) — LGPL-2.1
- **HarmonyX** — MIT
- **Il2CppInterop** — LGPL-3.0 / GPL-3.0
- **UnityPy** — MIT
- **TypeTreeGeneratorAPI** & **pythonnet** — MIT
- **PyQt6** — GPL-3.0 / Commercial
- **Click**, **Rich**, **Requests**, **deep-translator** — BSD / MIT / Apache-2.0

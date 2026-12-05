# StaticTranslatorUnity

**StaticTranslatorUnity** es una herramienta de escritorio (GUI en **PyQt6**) y línea de comandos (CLI) para **extraer, traducir e inyectar en tiempo de ejecución** textos de videojuegos desarrollados en **Unity** (Windows PC, tanto **Mono x86/x64** como **IL2CPP x64**, incluyendo **Unity 6**), sin modificar ni redistribuir los archivos originales del juego.

---

## Arquitectura general

El proyecto se divide en dos bloques independientes:

1. **Herramienta de preparación offline (`cli/`)** — Escrita en Python 3.11+ (con GUI en PyQt6 y empaquetable con PyInstaller). Analiza los archivos del juego en modo solo-lectura, extrae los textos a un CSV, los traduce por lotes y despliega el mod en la carpeta del juego.
2. **Cargadores en tiempo de ejecución (`loader/`)** — Plugins de **BepInEx** en C# (`StaticTranslatorLoader.dll` para Mono y `StaticTranslatorLoader.IL2CPP.dll` para IL2CPP) que interceptan la renderización de texto en memoria mediante **HarmonyX**.

```text
[Carpeta del juego]
   │
   ▼  (1. extract_cmd.py — solo lectura)
[textos.csv]  (id SHA-1, original, traduccion, tipo, origen)
   │
   ▼  (2. translate_cmd.py — LM Studio / API OpenAI / Modo Lite)
[textos.csv traducido]
   │
   ▼  (3. install_cmd.py — 100% offline con ZIPs y DLLs empaquetados)
[Juego/BepInEx/plugins/StaticTranslator/textos.csv + Loader + config]
   │
   ▼  (4. Al abrir el juego — hooks HarmonyX en memoria)
[Textos traducidos en pantalla sin tocar los assets originales]
```

---

## Cómo funciona cada parte

### 1. Extracción estática (`cli/static_translator/extract_cmd.py`)
Analiza los archivos del juego en disco en modo solo-lectura sin necesidad de ejecutarlo:

- **Detección automática de backend y arquitectura (`backend/detect.py`, `install_cmd.py`)**:
  - Detecta si el juego usa **Mono** (`Managed/Assembly-CSharp.dll`) o **IL2CPP** (`GameAssembly.dll` + `global-metadata.dat`).
  - Detecta automáticamente si el ejecutable PE es **32 bits (`x86`)** o **64 bits (`x64`)**.
- **Resolución de *stripped typetrees* (`backend/typetree.py`, `backend/cpp2il.py`)**:
  - Usa `TypeTreeGeneratorAPI` (`pythonnet`) sobre las DLLs de `Managed/` (Mono) o mediante generación de *dummy assemblies* / `load_il2cpp()` (IL2CPP) para reconstruir la estructura de `MonoBehaviour` y `ScriptableObject` cuando el juego fue compilado sin *typetrees*.
- **Extractores especializados (`extractors/`)**:
  - `tmp.py` / `ugui_text.py` / `textmesh.py` / `dropdown.py`: componentes estándar de **TextMeshPro**, **UGUI (`UnityEngine.UI.Text`)**, **`TextMesh`** y **`Dropdown` / `TMP_Dropdown`**.
  - `textasset.py`: archivos `TextAsset` (JSON, XML, UXML, YAML, pares clave-valor, CSV o texto plano), descartando archivos binarios con bytes de control.
  - `custom_mono.py`: extractor genérico para `MonoBehaviour` y `ScriptableObject` propios de cada juego (diálogos, capítulos, ítems, tablas de localización), con **respaldo binario** (`StringTable` / escaneo de cadenas) para estructuras donde no haya *typetree* legible.
  - `dotnet_us.py` (Mono): lectura directa del heap `#US` (*User Strings*) de `Assembly-CSharp.dll` para textos definidos en código C#.
  - `il2cpp_metadata.py` (IL2CPP): lectura de la tabla `stringLiteral` de `global-metadata.dat` filtrando identificadores internos del motor.
- **Filtro de idioma y contrato CSV (`csv_io.py`)**:
  - Filtra opcionalmente por idioma de origen (`--src`), deduplica por contenido y genera un CSV UTF-8 (`id,original,traduccion,tipo,origen`) donde:
    ```text
    id = sha1(normalize(original))[:16]
    ```
  - La función `normalize()` es idéntica en Python y en C# para garantizar coincidencias exactas entre extracción y runtime.

### 2. Traducción por lotes (`cli/static_translator/translate_cmd.py`)
Lee el CSV generado y traduce únicamente las filas con `traduccion` vacía, guardando el progreso tras cada lote (reanudable y cancelable en cualquier momento):

- **Protección de marcadores (`protect_tags`)**: sustituye etiquetas rich-text (`<color=...>`, `<b>`), marcadores entre corchetes (`[Name:Heroine]`), variables (`@{...}`), separadores especiales (`|`) y especificadores de formato (`{0}`, `%s`, `\n`) por tokens neutros `%%T0%%` antes de traducir, y los restaura y valida después.
- **Modo LLM (LM Studio / API compatible con OpenAI)**:
  - Envía lotes en JSON usando *Structured Outputs* (`response_format: json_schema`) para asegurar correspondencia exacta 1-a-1.
  - Soporta **múltiples *workers*** en paralelo (`--workers`), **glosario** (`--glossary`), **contexto extra** sobre el juego (`--context`) y **clave de API** (`--api-key`) para servidores locales o remotos.
- **Modo Lite (`--lite`)**: alternativa sin LLM ni GPU que usa `deep-translator` (Google Translate / MyMemory) en lotes para equipos de bajos recursos.

### 3. Instalador integrado (`cli/static_translator/install_cmd.py`)
Despliega el mod dentro de la carpeta del juego utilizando los binarios empaquetados dentro de `static_translator/bepinex/` y `static_translator/loader/` (**100% offline**):

- **Mono x64**: instala **BepInEx `5.4.23.2` (`win_x64`)** + `StaticTranslatorLoader.dll` (`net471`). Cuando el juego tiene *corlibs* recortadas (*stripped*), despliega también `unstripped_corlib_win_x64.zip` y configura `dll_search_path_override` en `doorstop_config.ini`.
- **Mono x86 (32 bits)**: instala **BepInEx `5.4.23.6` (`win_x86`)** + `StaticTranslatorLoader.dll` (`net471`).
- **IL2CPP x64 (incl. Unity 6 / metadata v31)**: instala **BepInEx `6.0.0-be.793`** + `StaticTranslatorLoader.IL2CPP.dll` (`net6.0`).
- Copia el CSV traducido a `BepInEx/plugins/StaticTranslator/textos.csv` y escribe la configuración (`FontScale`, `AutoFit`, `CustomFont`, `Debug`, etc.) en `BepInEx/config/com.static_translator.loader.cfg`.

### 4. Cargadores en tiempo de ejecución (`loader/StaticTranslatorLoader` y `loader/StaticTranslatorLoader.IL2CPP`)
Plugins de BepInEx que interceptan los componentes visuales de texto mediante **HarmonyX** sin tocar los assets del juego:

- **Sistemas de UI soportados**:
  - `TMPro.TMP_Text` (`text` setter y sobrecargas de `SetText` enlazadas dinámicamente con `[HarmonyArgument(0)]` para compatibilidad entre TMP antiguo y moderno)
  - `UnityEngine.UI.Text` (UGUI) y `UnityEngine.TextMesh`
  - `UnityEngine.UI.Dropdown` y `TMPro.TMP_Dropdown`
  - `UnityEngine.UIElements.TextElement` (UI Toolkit / UIElements, mediante hook dinámico)
  - `UILabel` (NGUI)
  - `FairyGUI.GTextField` / `FairyGUI.GObject` (FairyGUI)
  - `UnityEngine.GUIContent` (IMGUI)
- **Resolución de traducciones en memoria (`CsvLoader.cs`)**:
  - Búsqueda exacta `O(1)` por hash SHA-1.
  - Coincidencia por **plantillas** para textos con variables dinámicas (`@{...}`, `<...>`, `[...]`, `|`).
  - Traducción **línea por línea** para bloques concatenados con `\n`.
  - Soporte opcional para animaciones *typewriter* mediante índice de prefijos (`TranslatePrefix`).
- **Compatibilidad y re-escaneo (`Plugin.cs`, `RunnerBehaviour`)**:
  - Crea un `GameObject` protegido con `HideFlags.HideAndDontSave` y `DontDestroyOnLoad` para re-escanear escenas cargadas y traducir textos estáticos ya instanciados (incluso en juegos que destruyen el objeto gestor de BepInEx).
  - Aislamiento de tipos (`RescanTmp`, `RescanUgui`, `RescanTextMesh`, `TmpFontHolder`) y acceso por reflexión a miembros que cambian entre versiones de Unity (ej. `TMP_Asset.material`), evitando errores en juegos con ensamblados recortados o versiones antiguas de Unity.
  - **Atajo `F6`**: activa o desactiva la traducción al instante dentro del juego para comparar con el texto original.
- **Ajustes visuales (`TextStyleHelper.cs`)**:
  - Escala de fuente (`FontScale`) y auto-ajuste por longitud (`AutoFit`) respetando `AutoSize` nativo y textos *World-Space*.
  - Carga de fuente personalizada (`.ttf`/`.otf` o fuente del sistema) con generación de atlas SDF dinámico para asegurar soporte de tildes, `ñ`, `¿`, `¡`.

### 5. Interfaz gráfica (`cli/static_translator/gui.py`)
Interfaz de escritorio en **PyQt6** que envuelve todo el flujo (`extract` → `translate` → `install` o pasos individuales):
- Selección de carpeta del juego, idioma origen/destino, modo **LLM** o **Modo Lite**, **Contexto extra**, **Clave de API**, workers, glosario y opciones visuales (`FontScale`, `AutoFit`, fuente personalizada).
- Consola de progreso en vivo ejecutando los comandos en subproceso y gestión limpia al cancelar o cerrar.

---

## Estructura del repositorio

```text
cli/
  cli_entry.py                 # Punto de entrada para PyInstaller
  static_translator.spec       # Configuración de empaquetado (PyInstaller onedir)
  static_translator/
    __main__.py                # CLI (Click): gui, extract, translate, auto
    gui.py                     # Interfaz gráfica (PyQt6)
    auto_cmd.py                # Orquestador extract → translate → install
    csv_io.py                  # Contrato CSV, sanitización UTF-8 y hash SHA-1
    extract_cmd.py             # Extracción offline de assets y metadatos
    translate_cmd.py           # Traducción por lotes (LLM json_schema / Modo Lite)
    install_cmd.py             # Detección x86/x64 y despliegue de BepInEx, loader, CSV y config
    assets/                    # Iconos e imágenes de la GUI PyQt6
    backend/                   # Detección Mono/IL2CPP, Cpp2IL y TypeTreeGeneratorAPI
    extractors/                # Extractores por tipo de componente/asset
    bepinex/                   # ZIPs empaquetados (BepInEx 5 x64/x86, unstripped corlibs, BepInEx 6 IL2CPP)
    loader/                    # DLLs compilados empaquetados (Mono e IL2CPP)

loader/
  StaticTranslatorLoader/        # Plugin BepInEx 5 (Mono, net471)
  StaticTranslatorLoader.IL2CPP/ # Plugin BepInEx 6 (IL2CPP, net6.0)
```

---

## Uso (GUI y CLI)

### Ejecutable independiente (Windows)
Ejecuta `cli/dist/static-translator/static-translator.exe` (incluye GUI, extractores, paquetes BepInEx y ambos loaders).

### Desde código fuente (Python 3.11+)
```powershell
cd cli
python -m static_translator          # Abre la interfaz gráfica (PyQt6)
python -m static_translator --help   # Ver comandos CLI (gui, extract, translate, auto)
```

### Compilar el ejecutable
```powershell
cd cli
python -m PyInstaller static_translator.spec --clean --noconfirm
```

## Aviso legal y componentes de terceros

### Naturaleza de la herramienta
- **StaticTranslatorUnity no incluye, distribuye ni enlaza contenido con derechos de autor de ningún videojuego.**
- La herramienta realiza únicamente lectura local de archivos ya presentes en el equipo del usuario y genera traducciones en un archivo CSV externo junto con un plugin en memoria (BepInEx). Los archivos originales del juego permanecen intactos y el mod puede desinstalarse eliminando la carpeta `BepInEx`, `winhttp.dll` y `doorstop_config.ini`.
- El usuario es responsable del uso que haga de las traducciones generadas y de cumplir las licencias o términos de servicio de los juegos y servicios externos utilizados (LM Studio, APIs OpenAI-compatibles, Google Translate / MyMemory).

### Dependencias y licencias de terceros
Este proyecto hace uso o empaqueta las siguientes librerías y herramientas de código abierto, sujetas a sus respectivas licencias:
- **BepInEx** (`5.4.23.2`, `5.4.23.6` y `6.0.0-be.793`) — LGPL-2.1
- **HarmonyX** — MIT
- **Il2CppInterop** — LGPL-3.0 / GPL-3.0
- **UnityPy** — MIT
- **TypeTreeGeneratorAPI** & **pythonnet** — MIT
- **PyQt6** — GPL-3.0 / Comercial
- **Click**, **Rich**, **Requests**, **deep-translator** — BSD / MIT / Apache-2.0

---

## Problemas conocidos

- **Unity `6000.4+` (Unity 6.4) con IL2CPP:** La última compilación disponible de **BepInEx 6 (`6.0.0-be.793`)** aún es experimental en Unity 6.4. Puede generar tipos internos `<>O` duplicados en `BepInEx/interop/UnityEngine.CoreModule.dll` (impidiendo iniciar el chainloader) y provocar cierres inesperados en `coreclr.dll` (`0xc0000005`) durante la partida debido a cambios internos del runtime (`Class::Init signatures have been exhausted`). Se resolverá en cuanto el proyecto BepInEx publique una build más reciente con soporte oficial para Unity 6.4.
- **Metadata IL2CPP v39 (Unity 6.3+) en la extracción de `MonoBehaviour`:** `Cpp2IL 2022.0.7` y `TypeTreeGeneratorAPI` solo soportan metadatos hasta v29–v31; en juegos con metadata v39, los textos en `TextAsset` (JSON, TSV, CSV, texto plano) se extraen con normalidad, pero los `MonoBehaviour` sin *typetree* pueden no leerse.
- **Modo Lite (Google Translate / MyMemory):** Al no aceptar contexto de videojuego, palabras sueltas de interfaz (como `Quit` o `Back`) pueden traducirse de forma literal fuera de contexto, y los endpoints públicos pueden reducir la velocidad tras varios lotes por límites de peticiones (*rate limit*). Para mejor calidad se recomienda el **Modo LLM** con contexto.
- **Solo Windows (PC):** Actualmente no soporta juegos de Android (`.apk`), ya que dependen de empaquetado/re-firmado y no cuentan con carga de plugins vía Doorstop/BepInEx como Windows.

---
const I18N = {
  en: {
    nav_features: "Features",
    nav_how: "How It Works",
    nav_compat: "Compatibility",
    hero_pill: "Contextual LLM Engine • Unity PC",
    hero_title_1: "Contextual LLM Translation for ",
    hero_title_2: "Unity Games",
    hero_desc:
      "Extract all game text offline, translate with local or cloud LLMs using real game context, and inject translations at runtime via BepInEx—zero lag, zero modified game files.",
    cta_download: "Download Latest Release",
    cta_github: "View on GitHub",
    demo_title: "Live Comparison",
    demo_llm: "Contextual LLM",
    demo_lite: "Blind Machine",
    feat_title: "Why Contextual Translation?",
    feat_sub:
      "Built to solve what real-time auto-translators get wrong: tone, protagonist gender, rich-text effects, and in-game performance.",
    f1_t: "Contextual LLM Mode",
    f1_d: "Connect LM Studio or any OpenAI-compatible API with custom game context, glossaries, and strict JSON Schema 1-to-1 batches.",
    f2_t: "Offline Static Extraction",
    f2_d: "Reads TextMeshPro, UGUI, TextAsset (JSON/TSV/CSV/XML/YAML), MonoBehaviour, #US heap, and IL2CPP global-metadata.dat without launching the game.",
    f3_t: "Effects & Tags Preserved",
    f3_d: "Protects <color>, <shake>, <wiggle>, @{player}, [Name], and | markers—plus native hooks for Febucci TextAnimator.",
    f4_t: "100% Offline Installer",
    f4_d: "Auto-detects Mono (x86/x64) and IL2CPP (x64) builds and deploys bundled BepInEx 5/6, unstripped corlibs, and loaders automatically.",
    f5_t: "Zero-Lag Runtime Loader",
    f5_d: "O(1) SHA-1 lookup in memory, instant F6 toggle between original & translated text, AutoFit sizing, and custom .ttf SDF fonts.",
    f6_t: "Safe & Reversible",
    f6_d: "Original game files remain untouched. Uninstall cleanly anytime by removing the BepInEx folder and winhttp.dll.",
    how_title: "How It Works",
    how_sub: "Four automated steps from the PyQt6 desktop app or CLI.",
    s1_t: "Extract Offline",
    s1_d: "Scans assets and scripts read-only into an editable UTF-8 CSV keyed by SHA-1 hash.",
    s2_t: "Translate with Context",
    s2_d: "Translates batches using your LLM + game context & glossary (or Lite Mode without GPU).",
    s3_t: "Install Offline",
    s3_d: "Deploys the right BepInEx version (5 x86/x64 or 6 IL2CPP) and the StaticTranslator loader.",
    s4_t: "Play & Toggle (F6)",
    s4_d: "Launch the game normally. Press F6 anytime to switch between original and translated text.",
    compat_title: "Compatibility & Known Issues",
    compat_sub: "Transparent status across Unity engines and platforms.",
    compat_ok_t: "Supported Today",
    compat_ok_1: "Windows PC Unity games: Mono (32-bit x86 & 64-bit x64) and IL2CPP (64-bit x64).",
    compat_ok_2: "Unity 2019 through Unity 6.3 (TMP, UGUI, TextMesh, Dropdown, UI Toolkit, NGUI, FairyGUI, IMGUI, Febucci TextAnimator).",
    compat_ok_3: "Local LLMs (LM Studio), OpenAI-compatible APIs, and Lite Mode (Google Translate / MyMemory).",
    compat_warn_t: "Known Limitations",
    compat_warn_1: "Unity 6.4+ (6000.4.x) IL2CPP is still experimental in BepInEx 6.0.0-be.793 and may crash in coreclr.dll.",
    compat_warn_2: "IL2CPP metadata v39 stripped MonoBehaviours are not yet readable by Cpp2IL 2022.0.7 (TextAssets still extract normally).",
    compat_warn_3: "Windows PC only for now (Android .apk requires repacking & re-signing and is not supported yet).",
    footer_note: "Contextual.StaticTranslatorUnity • Does not include or distribute copyrighted game content.",
  },
  es: {
    nav_features: "Características",
    nav_how: "Cómo Funciona",
    nav_compat: "Compatibilidad",
    hero_pill: "Motor LLM Contextual • Unity PC",
    hero_title_1: "Traducción Contextual con LLMs para ",
    hero_title_2: "Juegos de Unity",
    hero_desc:
      "Extrae todo el texto del juego offline, traduce con LLMs locales o en la nube usando contexto real del juego e inyéctalo en memoria con BepInEx: cero lag y sin tocar archivos originales.",
    cta_download: "Descargar Última Versión",
    cta_github: "Ver en GitHub",
    demo_title: "Comparación Real",
    demo_llm: "LLM Contextual",
    demo_lite: "Traductor Ciego",
    feat_title: "¿Por qué Traducción Contextual?",
    feat_sub:
      "Diseñado para resolver lo que falla en traductores en vivo: tono, género del protagonista, efectos visuales y fluidez al jugar.",
    f1_t: "Modo LLM Contextual",
    f1_d: "Conecta LM Studio o cualquier API compatible con OpenAI usando contexto del juego, glosarios y lotes estrictos con JSON Schema 1-a-1.",
    f2_t: "Extracción Estática Offline",
    f2_d: "Lee TextMeshPro, UGUI, TextAsset (JSON/TSV/CSV/XML/YAML), MonoBehaviour, heap #US y global-metadata.dat sin abrir el juego.",
    f3_t: "Efectos y Tags Intactos",
    f3_d: "Protege <color>, <shake>, <wiggle>, @{player}, [Name] y | — además incluye hooks nativos para Febucci TextAnimator.",
    f4_t: "Instalador 100% Offline",
    f4_d: "Detecta automáticamente Mono (x86/x64) e IL2CPP (x64) e instala BepInEx 5/6, unstripped corlibs y loaders empaquetados.",
    f5_t: "Loader Sin Lag en Memoria",
    f5_d: "Búsqueda O(1) por SHA-1, tecla F6 para alternar original/español al instante, AutoFit y fuentes .ttf SDF personalizadas.",
    f6_t: "Seguro y Reversible",
    f6_d: "Los archivos originales del juego quedan intactos. Desinstala en segundos borrando la carpeta BepInEx y winhttp.dll.",
    how_title: "Cómo Funciona",
    how_sub: "Cuatro pasos automáticos desde la app de escritorio PyQt6 o la CLI.",
    s1_t: "Extrae Offline",
    s1_d: "Analiza assets y scripts en solo-lectura generando un CSV UTF-8 editable indexado por SHA-1.",
    s2_t: "Traduce con Contexto",
    s2_d: "Traduce por lotes con tu LLM + contexto y glosario del juego (o Modo Lite sin GPU).",
    s3_t: "Instala Offline",
    s3_d: "Despliega el BepInEx adecuado (5 x86/x64 o 6 IL2CPP) junto al loader de StaticTranslator.",
    s4_t: "Juega y Alterna (F6)",
    s4_d: "Abre el juego normalmente. Pulsa F6 en cualquier momento para comparar con el original.",
    compat_title: "Compatibilidad y Problemas Conocidos",
    compat_sub: "Estado transparente entre versiones de Unity y plataformas.",
    compat_ok_t: "Soportado Hoy",
    compat_ok_1: "Juegos Unity de Windows PC: Mono (32-bit x86 y 64-bit x64) e IL2CPP (64-bit x64).",
    compat_ok_2: "Unity 2019 hasta Unity 6.3 (TMP, UGUI, TextMesh, Dropdown, UI Toolkit, NGUI, FairyGUI, IMGUI, Febucci TextAnimator).",
    compat_ok_3: "LLMs locales (LM Studio), APIs OpenAI-compatibles y Modo Lite (Google Translate / MyMemory).",
    compat_warn_t: "Limitaciones Conocidas",
    compat_warn_1: "Unity 6.4+ (6000.4.x) IL2CPP aún es experimental en BepInEx 6.0.0-be.793 y puede crashear en coreclr.dll.",
    compat_warn_2: "MonoBehaviours stripped con metadata IL2CPP v39 aún no son legibles por Cpp2IL 2022.0.7 (los TextAsset sí se extraen).",
    compat_warn_3: "Solo Windows PC por ahora (Android .apk requiere reempaquetar/firmar y aún no está soportado).",
    footer_note: "Contextual.StaticTranslatorUnity • No incluye ni distribuye contenido con derechos de autor de ningún juego.",
  },
};

const DEMOS = {
  llm: [
    { src: '"Quit"', dst: '"Salir"', good: true },
    { src: '"<shake>Hey, @{player}!</shake>"', dst: '"<shake>¡Hola, Javi!</shake>"', good: true },
    { src: '"I\'m tired." (male MC)', dst: '"Estoy cansado."', good: true },
  ],
  lite: [
    { src: '"Quit"', dst: '"Dejar de fumar"', good: false },
    { src: '"<shake>Hey, @{player}!</shake>"', dst: '"<sacudir>Oye, @ {jugador}!"', good: false },
    { src: '"I\'m tired." (no context)', dst: '"Estoy cansada."', good: false },
  ],
};

let currentLang = "en";
let currentDemo = "llm";

function renderDemo() {
  const box = document.getElementById("demo-code");
  box.innerHTML = DEMOS[currentDemo]
    .map(
      (item) => `
      <div class="demo-line">
        <span class="demo-src">${item.src}</span>
        <span class="${item.good ? "demo-good" : "demo-bad"}">→ ${item.dst}</span>
      </div>`
    )
    .join("");
}

function applyLang(lang) {
  currentLang = lang;
  const dict = I18N[lang];
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (dict[key]) el.textContent = dict[key];
  });
  document.getElementById("lang-toggle").textContent = lang === "en" ? "ES" : "EN";
}

document.addEventListener("DOMContentLoaded", () => {
  renderDemo();
  document.getElementById("lang-toggle").addEventListener("click", () => {
    applyLang(currentLang === "en" ? "es" : "en");
  });
  document.querySelectorAll(".demo-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".demo-tab").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      currentDemo = btn.dataset.mode;
      renderDemo();
    });
  });
});

using System;
using System.IO;
using System.Runtime.CompilerServices;
using BepInEx;
using BepInEx.Configuration;
using BepInEx.Logging;
using HarmonyLib;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace StaticTranslatorLoader
{
    [BepInPlugin(PluginInfo.PLUGIN_GUID, PluginInfo.PLUGIN_NAME, PluginInfo.PLUGIN_VERSION)]
    public class Plugin : BaseUnityPlugin
    {
        public static ManualLogSource Log = null!;

        public static ConfigEntry<string> Config_CsvPath        = null!;
        public static ConfigEntry<bool>   Config_MarkMissing    = null!;
        public static ConfigEntry<string> Config_MissingPrefix  = null!;
        public static ConfigEntry<string> Config_CustomFontPath = null!;
        public static ConfigEntry<bool>   Config_AutoFit        = null!;
        public static ConfigEntry<float>  Config_FontScale      = null!;
        public static ConfigEntry<bool>   Config_Debug          = null!;
        public static ConfigEntry<int>    Config_RescanInterval = null!;
        public static ConfigEntry<bool>   Config_TranslateTypewriterPrefixes = null!;
        public static ConfigEntry<bool>   Config_StripAccents   = null!;

        public static volatile bool IsEnabled = true;

        private static Harmony? _harmony;
        private static GameObject? _runnerGo;

        private void Awake()
        {
            Log = Logger;

            Config_CsvPath = Config.Bind("General", "CsvPath",
                Path.Combine(Paths.GameRootPath, "BepInEx", "plugins", "StaticTranslator", "textos.csv"),
                "Ruta al CSV de traducciones.");
            Config_MarkMissing = Config.Bind("General", "MarkMissing", false,
                "Si es true, el texto no encontrado se muestra con un prefijo visual.");
            Config_MissingPrefix = Config.Bind("General", "MissingPrefix", "[?] ",
                "Prefijo para textos sin traducción.");
            Config_CustomFontPath = Config.Bind("General", "CustomFont", "",
                "Ruta a un archivo .ttf/.otf o nombre de fuente del sistema (vacío = usar fuente del juego).");
            Config_AutoFit = Config.Bind("General", "AutoFit", true,
                "Si es true, ajusta el tamaño del texto automáticamente para que quepa en su contenedor.");
            Config_FontScale = Config.Bind("General", "FontScale", 1.0f,
                "Escala de la fuente respecto a su tamaño original (ej. 0.85 o 1.2).");
            Config_Debug = Config.Bind("Debug", "Debug", false,
                "Activa logging verboso.");
            Config_RescanInterval = Config.Bind("General", "RescanIntervalSeconds", 3,
                "Cada cuántos segundos re-escanea la UI (0 = solo al cargar escena).");
            Config_TranslateTypewriterPrefixes = Config.Bind("General", "TranslateTypewriterPrefixes", false,
                "Traduce cada fragmento de una animación typewriter. Déjalo en false para evitar diálogos truncados.");
            Config_StripAccents = Config.Bind("General", "StripAccents", false,
                "Quita tildes (áéíóúüñ) y signos ¿¡ al mostrar la traducción (útil si la fuente del juego los oculta).");

            string csvPath = Config_CsvPath.Value;
            if (!File.Exists(csvPath))
            {
                string localCsv = Path.Combine(Paths.PluginPath, "StaticTranslator", "textos.csv");
                if (File.Exists(localCsv))
                {
                    Log.LogWarning($"[StaticTranslator] CSV configurado no encontrado: {csvPath}. Usando el CSV local: {localCsv}");
                    csvPath = localCsv;
                }
            }
            CsvLoader.Load(csvPath);
            if (!CsvLoader.IsLoaded)
            {
                Log.LogWarning("[StaticTranslator] CSV no cargado. El plugin no traducirá nada.");
                return;
            }

            if (_harmony == null)
            {
                _harmony = new Harmony(PluginInfo.PLUGIN_GUID);
                TryPatch(_harmony, typeof(Hooks.UguiTextHook));
                TryPatch(_harmony, typeof(Hooks.TextMeshHook));
                TryPatch(_harmony, typeof(Hooks.DropdownHook));
                TryPatch(_harmony, typeof(Hooks.TmpHook));
                try { PatchTmpSetText(_harmony); } catch { }
                Hooks.DynamicUiHooks.PatchAll(_harmony);
            }

            EnsureRunner();

            Log.LogInfo($"[StaticTranslator] Plugin activo. {CsvLoader.Count} traducciones cargadas.");
        }

        private static void EnsureRunner()
        {
            if (_runnerGo != null) return;
            _runnerGo = new GameObject("StaticTranslatorRunner");
            _runnerGo.hideFlags = HideFlags.HideAndDontSave;
            DontDestroyOnLoad(_runnerGo);
            _runnerGo.AddComponent<RunnerBehaviour>();
        }

        internal static void UnpatchHarmony()
        {
            _harmony?.UnpatchSelf();
            _harmony = null;
        }

        internal static void ToggleEnabled()
        {
            IsEnabled = !IsEnabled;
            Log.LogInfo($"[StaticTranslator] Mod {(IsEnabled ? "ACTIVADO" : "DESACTIVADO")} (F6).");
            if (IsEnabled)
                RescanScene();
        }

        internal static void ReloadTranslations()
        {
            if (!CsvLoader.Reload())
            {
                Log.LogWarning("[StaticTranslator] No se pudo recargar el CSV (F7).");
                return;
            }
            Log.LogInfo($"[StaticTranslator] Traducciones recargadas (F7): {CsvLoader.Count} entradas.");
            if (IsEnabled)
                RescanScene(useRemembered: true);
        }

        private static void TryPatch(Harmony harmony, Type hookType)
        {
            try
            {
                harmony.CreateClassProcessor(hookType).Patch();
            }
            catch (Exception ex)
            {
                if (Config_Debug.Value)
                    Log.LogWarning($"[StaticTranslator] Hook {hookType.Name} omitido: {ex.Message}");
            }
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        private static void PatchTmpSetText(Harmony harmony)
        {
            var prefix = new HarmonyMethod(typeof(Hooks.TmpHook), nameof(Hooks.TmpHook.OnSetText));
            foreach (var m in typeof(TMPro.TMP_Text).GetMethods(
                System.Reflection.BindingFlags.Instance |
                System.Reflection.BindingFlags.Public |
                System.Reflection.BindingFlags.DeclaredOnly))
            {
                if (m.Name != "SetText") continue;
                var ps = m.GetParameters();
                if (ps.Length >= 1 && ps[0].ParameterType == typeof(string))
                    harmony.Patch(m, prefix: prefix);
            }
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        private static int RescanTmp(ref int found, bool useRemembered)
        {
            int translated = 0;
            var tmpAll = Resources.FindObjectsOfTypeAll<TMPro.TMP_Text>();
            foreach (var obj in tmpAll)
            {
                if (obj == null) continue;
                if (!obj.gameObject.scene.IsValid()) continue;
                if (string.IsNullOrEmpty(obj.text)) continue;

                found++;
                int id = obj.GetInstanceID();
                string orig = (useRemembered && CsvLoader.TryGetOriginal(id, out string rem)) ? rem : obj.text;
                var t = CsvLoader.Translate(orig);
                if (t != null && t != obj.text)
                {
                    CsvLoader.RememberOriginal(id, orig);
                    obj.text = t;
                    obj.maxVisibleCharacters = int.MaxValue;
                    TextStyleHelper.Apply(obj, orig, t);
                    obj.ForceMeshUpdate();
                    translated++;
                }
            }
            return translated;
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        private static int RescanUgui(ref int found, bool useRemembered)
        {
            int translated = 0;
            var uiAll = Resources.FindObjectsOfTypeAll<UnityEngine.UI.Text>();
            foreach (var obj in uiAll)
            {
                if (obj == null) continue;
                if (!obj.gameObject.scene.IsValid()) continue;
                if (string.IsNullOrEmpty(obj.text)) continue;

                found++;
                int id = obj.GetInstanceID();
                string orig = (useRemembered && CsvLoader.TryGetOriginal(id, out string rem)) ? rem : obj.text;
                var t = CsvLoader.Translate(orig);
                if (t != null && t != obj.text)
                {
                    CsvLoader.RememberOriginal(id, orig);
                    obj.text = t;
                    TextStyleHelper.Apply(obj, orig, t);
                    translated++;
                }
            }
            return translated;
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        private static int RescanTextMesh(ref int found, bool useRemembered)
        {
            int translated = 0;
            var tmAll = Resources.FindObjectsOfTypeAll<TextMesh>();
            foreach (var obj in tmAll)
            {
                if (obj == null) continue;
                if (!obj.gameObject.scene.IsValid()) continue;
                if (string.IsNullOrEmpty(obj.text)) continue;

                found++;
                int id = obj.GetInstanceID();
                string orig = (useRemembered && CsvLoader.TryGetOriginal(id, out string rem)) ? rem : obj.text;
                var t = CsvLoader.Translate(orig);
                if (t != null && t != obj.text)
                {
                    CsvLoader.RememberOriginal(id, orig);
                    obj.text = t;
                    translated++;
                }
            }
            return translated;
        }

        internal static void RescanScene(bool useRemembered = false)
        {
            if (!IsEnabled) return;
            int found = 0, translated = 0;

            try { translated += RescanTmp(ref found, useRemembered); }
            catch { }

            try { translated += RescanUgui(ref found, useRemembered); }
            catch { }

            try { translated += RescanTextMesh(ref found, useRemembered); }
            catch { }

            translated += Hooks.DynamicUiHooks.Rescan();

            if (Config_Debug.Value)
                Log.LogDebug($"[StaticTranslator] Rescan: {found} con texto, {translated} traducidos.");
        }
    }

    internal class RunnerBehaviour : MonoBehaviour
    {
        private float _nextRescan = 0f;
        private bool _firstUpdateDone = false;

        private void Awake()
        {
            SceneManager.sceneLoaded += OnSceneLoaded;
        }

        private void OnDestroy()
        {
            SceneManager.sceneLoaded -= OnSceneLoaded;
            Plugin.UnpatchHarmony();
        }

        private void OnSceneLoaded(Scene scene, LoadSceneMode mode)
        {
            _nextRescan = Time.realtimeSinceStartup + 0.5f;
        }

        private void Update()
        {
            if (HotkeyHelper.WasF6Pressed())
                Plugin.ToggleEnabled();
            if (HotkeyHelper.WasF7Pressed())
                Plugin.ReloadTranslations();
            if (HotkeyHelper.WasF8Pressed())
                InGameEditor.Toggle();

            if (!Plugin.IsEnabled) return;

            if (!_firstUpdateDone)
            {
                _firstUpdateDone = true;
                Plugin.RescanScene();
                _nextRescan = Time.realtimeSinceStartup + Plugin.Config_RescanInterval.Value;
                return;
            }

            if (Plugin.Config_RescanInterval.Value <= 0) return;
            if (Time.realtimeSinceStartup >= _nextRescan)
            {
                Plugin.RescanScene();
                _nextRescan = Time.realtimeSinceStartup + Plugin.Config_RescanInterval.Value;
            }
        }

        private void OnGUI()
        {
            if (!InGameEditor.IsOpen) return;
            try { InGameEditor.Draw(); }
            catch { }
        }
    }

    internal static class PluginInfo
    {
        public const string PLUGIN_GUID    = "com.static_translator.loader";
        public const string PLUGIN_NAME    = "StaticTranslatorLoader";
        public const string PLUGIN_VERSION = "0.1.0";
    }
}

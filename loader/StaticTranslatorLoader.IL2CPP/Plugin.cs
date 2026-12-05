using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using BepInEx;
using BepInEx.Configuration;
using BepInEx.Logging;
using BepInEx.Unity.IL2CPP;
using HarmonyLib;
using Il2CppInterop.Runtime;
using Il2CppInterop.Runtime.Injection;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace StaticTranslatorLoader
{
    [BepInPlugin(PluginInfo.PLUGIN_GUID, PluginInfo.PLUGIN_NAME, PluginInfo.PLUGIN_VERSION)]
    public class Plugin : BasePlugin
    {
        public static new ManualLogSource Log = null!;

        public static ConfigEntry<string> Config_CsvPath        = null!;
        public static ConfigEntry<bool>   Config_MarkMissing    = null!;
        public static ConfigEntry<string> Config_MissingPrefix  = null!;
        public static ConfigEntry<string> Config_CustomFontPath = null!;
        public static ConfigEntry<bool>   Config_AutoFit        = null!;
        public static ConfigEntry<float>  Config_FontScale      = null!;
        public static ConfigEntry<bool>   Config_Debug          = null!;
        public static ConfigEntry<int>    Config_RescanInterval = null!;
        public static ConfigEntry<bool>   Config_TranslateTypewriterPrefixes = null!;
        public static ConfigEntry<bool>   Config_SafeMode       = null!;
        public static ConfigEntry<bool>   Config_StripAccents   = null!;

        public static volatile bool IsEnabled = true;

        private static Harmony? _harmony;
        private static GameObject? _runnerGo;

        internal static readonly List<TextTargetType> TextTypes = new();

        public override void Load()
        {
            Log = base.Log;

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
                "Traduce cada fragmento de una animación typewriter. Déjalo en false: algunos juegos usan la longitud original y recortan el diálogo traducido.");
            Config_SafeMode = Config.Bind("General", "SafeMode", true,
                "Usa solo hooks directos de TMP/UGUI y no escanea objetos por reflexión. Recomendado para juegos IL2CPP inestables.");
            Config_StripAccents = Config.Bind("General", "StripAccents", false,
                "Quita tildes (áéíóúüñ) y signos ¿¡ al mostrar la traducción (útil si la fuente del juego los oculta).");

            // Una configuración puede viajar junto con una instalación al copiar el juego.
            // No permitimos que una ruta absoluta vieja desactive por completo el mod.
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

            _harmony = new Harmony(PluginInfo.PLUGIN_GUID);
            PatchTextTypes();

            // El runner siempre se crea para escuchar la tecla F6 (activar/desactivar mod);
            // en SafeMode=true solo omite el rescan periódico por reflexión.
            ClassInjector.RegisterTypeInIl2Cpp<RunnerBehaviour>();
            _runnerGo = new GameObject("StaticTranslatorRunner")
            {
                hideFlags = HideFlags.HideAndDontSave
            };
            UnityEngine.Object.DontDestroyOnLoad(_runnerGo);
            _runnerGo.AddComponent<RunnerBehaviour>();

            Log.LogInfo($"[StaticTranslator] Plugin IL2CPP activo. {CsvLoader.Count} traducciones cargadas. (F6 = activar/desactivar)");
        }

        private static void PatchTextTypes()
        {
            string[] targetNames = Config_SafeMode.Value
                ? new[] { "TMPro.TMP_Text", "UnityEngine.UI.Text" }
                : new[]
                {
                    "TMPro.TMP_Text", "UnityEngine.UI.Text", "UnityEngine.TextMesh",
                    "UnityEngine.UIElements.TextElement", "UILabel", "FairyGUI.GTextField", "FairyGUI.GObject",
                };
            var prefix = new HarmonyMethod(typeof(Il2CppTextHooks), nameof(Il2CppTextHooks.OnSetTextPrefix));
            var patched = new HashSet<MethodBase>();

            foreach (string fullName in targetNames)
            {
                Type? t = FindTypeInAssemblies(fullName);
                if (t == null) continue;

                PropertyInfo? textProp = t.GetProperty("text", BindingFlags.Instance | BindingFlags.Public | BindingFlags.DeclaredOnly)
                                         ?? t.GetProperty("text", BindingFlags.Instance | BindingFlags.Public);
                MethodInfo? setter = textProp?.GetSetMethod(true);
                if (textProp == null || setter == null || setter.IsAbstract || !patched.Add(setter)) continue;

                try
                {
                    _harmony!.Patch(setter, prefix: prefix);
                    if (typeof(UnityEngine.Object).IsAssignableFrom(t))
                        TextTypes.Add(new TextTargetType(t, textProp, fullName.Contains("TMP")));
                    if (Config_Debug.Value)
                        Log.LogInfo($"[StaticTranslator] Patched {fullName}.text");

                    // También parchear TMP_Text.SetText(string, ...) si existe
                    if (fullName == "TMPro.TMP_Text")
                    {
                        foreach (var m in t.GetMethods(BindingFlags.Instance | BindingFlags.Public | BindingFlags.DeclaredOnly))
                        {
                            if (m.Name != "SetText") continue;
                            var ps = m.GetParameters();
                            if (ps.Length >= 1 && ps[0].ParameterType == typeof(string) && patched.Add(m))
                            {
                                _harmony!.Patch(m, prefix: prefix);
                                if (Config_Debug.Value)
                                    Log.LogInfo($"[StaticTranslator] Patched {fullName}.{m.Name}({ps.Length} params)");
                            }
                        }
                    }
                }
                catch (Exception ex)
                {
                    Log.LogWarning($"[StaticTranslator] No se pudo parchear {fullName}: {ex.Message}");
                }
            }

            // GUIContent no se puede parchear de forma fiable con el backend
            // IL2CPP de algunas versiones de BepInEx; no se usa en modo seguro.
            Type? guiContent = Config_SafeMode.Value ? null : FindTypeInAssemblies("UnityEngine.GUIContent");
            if (guiContent != null)
            {
                try
                {
                    var ctor = guiContent.GetConstructor(new[] { typeof(string) });
                    if (ctor != null && patched.Add(ctor))
                        _harmony!.Patch(ctor, prefix: prefix);

                    var setter = guiContent.GetProperty("text", BindingFlags.Instance | BindingFlags.Public)?.GetSetMethod(true);
                    if (setter != null && patched.Add(setter))
                        _harmony!.Patch(setter, prefix: prefix);
                }
                catch (Exception ex)
                {
                    Log.LogWarning($"[StaticTranslator] No se pudo parchear GUIContent: {ex.Message}");
                }
            }

            // Febucci TextAnimator (efectos <shake>, <wiggle>, <bounce>, etc.)
            (string typeName, string methodName)[] textAnimatorTargets =
            {
                ("Febucci.UI.Core.TAnimPlayerBase", "ShowText"),
                ("Febucci.UI.Core.TypewriterCore", "ShowText"),
                ("Febucci.UI.TextAnimator", "SetText"),
                ("Febucci.UI.Core.TAnimCore", "SetText"),
            };
            foreach (var (typeName, methodName) in textAnimatorTargets)
            {
                Type? taType = FindTypeInAssemblies(typeName);
                if (taType == null) continue;
                foreach (var m in taType.GetMethods(BindingFlags.Instance | BindingFlags.Public | BindingFlags.DeclaredOnly))
                {
                    if (m.Name != methodName || m.IsAbstract) continue;
                    var ps = m.GetParameters();
                    if (ps.Length >= 1 && ps[0].ParameterType == typeof(string) && patched.Add(m))
                    {
                        try
                        {
                            _harmony!.Patch(m, prefix: prefix);
                            if (Config_Debug.Value)
                                Log.LogInfo($"[StaticTranslator] Patched {typeName}.{methodName}");
                        }
                        catch (Exception ex)
                        {
                            Log.LogWarning($"[StaticTranslator] No se pudo parchear {typeName}.{methodName}: {ex.Message}");
                        }
                    }
                }
            }

            // Dropdowns (UGUI + TMP)
            var dropPrefix = new HarmonyMethod(typeof(Il2CppTextHooks), nameof(Il2CppTextHooks.OnDropdownRefreshPrefix));
            foreach (string dropName in Config_SafeMode.Value ? Array.Empty<string>() : new[] { "UnityEngine.UI.Dropdown", "TMPro.TMP_Dropdown" })
            {
                Type? dt = FindTypeInAssemblies(dropName);
                MethodInfo? refresh = dt?.GetMethod("RefreshShownValue", BindingFlags.Instance | BindingFlags.Public);
                if (refresh != null && patched.Add(refresh))
                {
                    try { _harmony!.Patch(refresh, prefix: dropPrefix); }
                    catch { }
                }
            }
        }

        private static Type? FindTypeInAssemblies(string fullName)
        {
            foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
            {
                try
                {
                    var t = asm.GetType(fullName, false);
                    if (t != null) return t;
                }
                catch { }
            }
            return null;
        }

        internal static void ToggleEnabled()
        {
            IsEnabled = !IsEnabled;
            Log.LogInfo($"[StaticTranslator] Mod {(IsEnabled ? "ACTIVADO" : "DESACTIVADO")} (F6).");
            if (IsEnabled && !Config_SafeMode.Value)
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

        internal static void RescanScene(bool useRemembered = false)
        {
            if (!IsEnabled) return;
            int found = 0, translated = 0;

            foreach (var tt in TextTypes)
            {
                Il2CppSystem.Type ilType;
                try { ilType = Il2CppType.From(tt.ManagedType); }
                catch { continue; }

                var objects = Resources.FindObjectsOfTypeAll(ilType);
                if (objects == null) continue;

                foreach (var uobj in objects)
                {
                    if (uobj == null) continue;
                    var comp = uobj.TryCast<Component>();
                    if (comp == null || !comp.gameObject.scene.IsValid()) continue;

                    object? typedObj = Activator.CreateInstance(tt.ManagedType, uobj.Pointer);
                    if (typedObj == null) continue;

                    string? cur = tt.TextProp.GetValue(typedObj) as string;
                    if (string.IsNullOrEmpty(cur)) continue;

                    found++;
                    int id = uobj.GetInstanceID();
                    string orig = (useRemembered && CsvLoader.TryGetOriginal(id, out string rem)) ? rem : cur!;
                    string? tr = CsvLoader.Translate(orig);
                    if (tr != null && tr != cur)
                    {
                        CsvLoader.RememberOriginal(id, orig);
                        tt.TextProp.SetValue(typedObj, tr);
                        Il2CppStyleHelper.Apply(typedObj, tt.ManagedType, tt.IsTmp, comp.GetInstanceID(), cur, tr);
                        translated++;
                    }
                }
            }

            if (Config_Debug.Value)
                Log.LogDebug($"[StaticTranslator] Rescan IL2CPP: {found} con texto, {translated} traducidos.");
        }
    }

    internal sealed class TextTargetType
    {
        public readonly Type ManagedType;
        public readonly PropertyInfo TextProp;
        public readonly bool IsTmp;

        public TextTargetType(Type managedType, PropertyInfo textProp, bool isTmp)
        {
            ManagedType = managedType;
            TextProp = textProp;
            IsTmp = isTmp;
        }
    }

    internal static class Il2CppTextHooks
    {
        private static readonly Dictionary<int, string> _lastRaw = new();

        public static void OnSetTextPrefix(object __instance, ref string __0)
        {
            try
            {
                if (InGameEditor.IsDrawing || !Plugin.IsEnabled || string.IsNullOrEmpty(__0) || __instance == null) return;

                string original = __0;
                string? translation = CsvLoader.Translate(original);
                if (translation != null)
                {
                    int id = (__instance as UnityEngine.Object)?.GetInstanceID() ?? __instance.GetHashCode();
                    CsvLoader.RememberOriginal(id, original);
                    __0 = translation;
                    var t = __instance.GetType();
                    Il2CppStyleHelper.Apply(__instance, t, t.FullName?.Contains("TMP") == true, id, original, translation);
                    Il2CppStyleHelper.RevealAllCharacters(__instance, t, translation.Length);
                    return;
                }

                if (!Plugin.Config_TranslateTypewriterPrefixes.Value)
                    return;

                int twId = (__instance as UnityEngine.Object)?.GetInstanceID() ?? __instance.GetHashCode();
                _lastRaw.TryGetValue(twId, out var prev);
                if (_lastRaw.Count > 512) _lastRaw.Clear();
                _lastRaw[twId] = original;

                bool isTypewriterStep = prev != null && original.Length > prev.Length && original.StartsWith(prev);
                if (isTypewriterStep || original.Length >= 2)
                {
                    string? prefixTrans = CsvLoader.TranslatePrefix(original);
                    if (prefixTrans != null)
                    {
                        __0 = prefixTrans;
                        var t = __instance.GetType();
                        Il2CppStyleHelper.Apply(__instance, t, t.FullName?.Contains("TMP") == true, twId, original, prefixTrans);
                    }
                }
            }
            catch { }
        }

        public static void OnDropdownRefreshPrefix(object __instance)
        {
            try
            {
                if (!Plugin.IsEnabled || !CsvLoader.IsLoaded || __instance == null) return;
                var optsProp = __instance.GetType().GetProperty("options", BindingFlags.Instance | BindingFlags.Public);
                if (optsProp?.GetValue(__instance) is not System.Collections.IEnumerable opts) return;
                foreach (var opt in opts)
                {
                    if (opt == null) continue;
                    var textProp = opt.GetType().GetProperty("text", BindingFlags.Instance | BindingFlags.Public);
                    if (textProp?.GetValue(opt) is string cur && !string.IsNullOrEmpty(cur))
                    {
                        string? tr = CsvLoader.Translate(cur);
                        if (tr != null && tr != cur)
                            textProp.SetValue(opt, tr);
                    }
                }
            }
            catch { }
        }
    }

    internal static class Il2CppStyleHelper
    {
        private static readonly Dictionary<int, float> _baseFontSizes = new();
        private static readonly HashSet<int> _fontAppliedIds = new();
        private static bool _fontInitialized;
        private static bool _tmpFontTried;
        private static Font? _customFont;
        private static object? _customTmpFont;

        private static void EnsureCustomFontLoaded()
        {
            if (_fontInitialized) return;
            _fontInitialized = true;
            string spec = Plugin.Config_CustomFontPath.Value?.Trim() ?? string.Empty;
            if (string.IsNullOrEmpty(spec)) return;
            try
            {
                string family = File.Exists(spec) ? Path.GetFileNameWithoutExtension(spec) : spec;
                _customFont = Font.CreateDynamicFontFromOSFont(family, 32);
                if (_customFont != null)
                    _customFont.hideFlags = HideFlags.HideAndDontSave;
            }
            catch (Exception ex)
            {
                Plugin.Log.LogWarning($"[StaticTranslator] No se pudo cargar fuente '{spec}': {ex.Message}");
            }
        }

        private static void EnsureTmpFontLoaded(Type tmpTextType)
        {
            if (_tmpFontTried || _customFont == null) return;
            _tmpFontTried = true;
            try
            {
                var fontProp = tmpTextType.GetProperty("font", BindingFlags.Instance | BindingFlags.Public);
                var tmpFontAssetType = fontProp?.PropertyType;
                if (tmpFontAssetType == null) return;
                var createMethod = tmpFontAssetType.GetMethod(
                    "CreateFontAsset",
                    BindingFlags.Static | BindingFlags.Public,
                    null,
                    new[] { typeof(Font) },
                    null);
                if (createMethod != null)
                {
                    var asset = createMethod.Invoke(null, new object[] { _customFont });
                    if (asset is UnityEngine.Object uo)
                    {
                        uo.hideFlags = HideFlags.HideAndDontSave;
                        _customTmpFont = asset;
                        Plugin.Log.LogInfo($"[StaticTranslator] Fuente TMP dinámica cargada: '{Plugin.Config_CustomFontPath.Value}'");
                    }
                }
            }
            catch (Exception ex)
            {
                Plugin.Log.LogWarning($"[StaticTranslator] No se pudo crear fuente TMP: {ex.Message}");
            }
        }

        public static void Apply(object instance, Type type, bool isTmp, int instanceId, string? original = null, string? translated = null)
        {
            try
            {
                EnsureCustomFontLoaded();
                if (_customFont != null && _fontAppliedIds.Add(instanceId))
                {
                    if (isTmp)
                    {
                        EnsureTmpFontLoaded(type);
                        if (_customTmpFont != null)
                        {
                            var fp = type.GetProperty("font", BindingFlags.Instance | BindingFlags.Public);
                            fp?.SetValue(instance, _customTmpFont);
                        }
                    }
                    else
                    {
                        var fp = type.GetProperty("font", BindingFlags.Instance | BindingFlags.Public);
                        fp?.SetValue(instance, _customFont);
                    }
                }

                float scale = Plugin.Config_FontScale.Value;
                bool autoFit = Plugin.Config_AutoFit.Value;

                var fontSizeProp = type.GetProperty("fontSize", BindingFlags.Instance | BindingFlags.Public);
                if (fontSizeProp == null) return;

                bool alreadyAuto = false;
                if (isTmp)
                    alreadyAuto = Convert.ToBoolean(type.GetProperty("enableAutoSizing")?.GetValue(instance) ?? false);
                else
                    alreadyAuto = Convert.ToBoolean(type.GetProperty("resizeTextForBestFit")?.GetValue(instance) ?? false);

                // Si el componente ya tiene AutoSize nativo activado en Unity, dejamos que Unity
                // ajuste el tamaño automáticamente (solo aplicamos FontScale si el usuario lo cambió).
                if (alreadyAuto)
                {
                    if (Math.Abs(scale - 1f) > 0.001f)
                    {
                        string maxPropName = isTmp ? "fontSizeMax" : "resizeTextMaxSize";
                        var maxProp = type.GetProperty(maxPropName, BindingFlags.Instance | BindingFlags.Public);
                        if (maxProp != null)
                        {
                            if (!_baseFontSizes.TryGetValue(instanceId, out float baseMax))
                            {
                                if (_baseFontSizes.Count > 2048) _baseFontSizes.Clear();
                                baseMax = Convert.ToSingle(maxProp.GetValue(instance) ?? 0f);
                                if (baseMax <= 0f) return;
                                _baseFontSizes[instanceId] = baseMax;
                            }
                            float scaledMax = baseMax * scale;
                            if (maxProp.PropertyType == typeof(float))
                                maxProp.SetValue(instance, scaledMax);
                            else if (maxProp.PropertyType == typeof(int))
                                maxProp.SetValue(instance, Math.Max(1, (int)Math.Round(scaledMax)));
                        }
                    }
                    return;
                }

                if (!_baseFontSizes.TryGetValue(instanceId, out float baseSize))
                {
                    if (_baseFontSizes.Count > 2048) _baseFontSizes.Clear();
                    baseSize = Convert.ToSingle(fontSizeProp.GetValue(instance) ?? 0f);
                    if (baseSize <= 0f) return;
                    _baseFontSizes[instanceId] = baseSize;
                }

                float lengthScale = autoFit ? AutoFitHelper.ComputeLengthScale(original, translated) : 1f;
                // En Canvas World-Space (objetos 3D en mano, carteles, etc.) fontSize puede ser < 1 (ej. 0.05).
                // Nunca imponer un mínimo fijo de 6f/8f si el tamaño original ya es menor.
                float minAllowed = Math.Min(6f, baseSize * 0.25f);
                float targetSize = Math.Max(minAllowed, baseSize * scale * lengthScale);

                if (Math.Abs(scale - 1f) > 0.001f || lengthScale < 0.999f)
                {
                    if (fontSizeProp.PropertyType == typeof(float))
                        fontSizeProp.SetValue(instance, targetSize);
                    else if (fontSizeProp.PropertyType == typeof(int))
                        fontSizeProp.SetValue(instance, Math.Max(1, (int)Math.Round(targetSize)));
                }
            }
            catch { }
        }

        // TMP conserva este límite al recibir un texto nuevo. Si el juego calcula
        // el límite con la frase inglesa, una traducción más larga queda en "¿Sali".
        // Solo se toca la propiedad cuando el componente la expone.
        public static void RevealAllCharacters(object instance, Type type, int translatedLength)
        {
            try
            {
                var prop = type.GetProperty("maxVisibleCharacters", BindingFlags.Instance | BindingFlags.Public);
                if (prop?.CanWrite == true && prop.PropertyType == typeof(int))
                    prop.SetValue(instance, translatedLength);
            }
            catch { }
        }
    }

    public class RunnerBehaviour : MonoBehaviour
    {
        public RunnerBehaviour(IntPtr ptr) : base(ptr) { }

        private float _nextRescan;
        private bool _firstUpdateDone;

        public void Awake()
        {
            SceneManager.sceneLoaded += (Action<Scene, LoadSceneMode>)OnSceneLoaded;
        }

        private void OnSceneLoaded(Scene scene, LoadSceneMode mode)
        {
            _nextRescan = Time.realtimeSinceStartup + 0.5f;
        }

        public void Update()
        {
            if (HotkeyHelper.WasF6Pressed())
                Plugin.ToggleEnabled();
            if (HotkeyHelper.WasF7Pressed())
                Plugin.ReloadTranslations();
            if (HotkeyHelper.WasF8Pressed())
                InGameEditor.Toggle();

            if (Plugin.Config_SafeMode.Value || !Plugin.IsEnabled) return;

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

        public void OnGUI()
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

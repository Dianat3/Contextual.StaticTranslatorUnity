using System;
using System.Collections.Generic;
using System.Reflection;
using HarmonyLib;
using UnityEngine;

namespace StaticTranslatorLoader.Hooks
{
    /// <summary>
    /// Hooks dinámicos por reflexión para sistemas de UI opcionales que pueden
    /// no estar referenciados en tiempo de compilación:
    ///   - UIToolkit / UIElements (UnityEngine.UIElements.TextElement)
    ///   - NGUI (UILabel)
    ///   - FairyGUI (FairyGUI.GTextField / FairyGUI.GObject)
    ///   - IMGUI (UnityEngine.GUIContent ctor(string) y setter de text)
    /// </summary>
    internal static class DynamicUiHooks
    {
        private static readonly string[] _textComponentTypeNames =
        {
            "UnityEngine.UIElements.TextElement",
            "UILabel",
            "FairyGUI.GTextField",
            "FairyGUI.GObject",
        };

        private static readonly List<(Type type, PropertyInfo textProp)> _unityObjTextTypes = new();
        private static readonly HashSet<MethodBase> _patched = new();

        public static void PatchAll(Harmony harmony)
        {
            var textPrefix = new HarmonyMethod(typeof(DynamicUiHooks), nameof(OnSetTextPrefix));

            // 1. UIToolkit, NGUI, FairyGUI (y TMP_Text si Unity.TextMeshPro.dll no existe, ej. Unity 6)
            var names = new List<string>(_textComponentTypeNames);
            if (Type.GetType("TMPro.TMP_Text, Unity.TextMeshPro") == null)
                names.Add("TMPro.TMP_Text");

            foreach (string fullName in names)
            {
                Type? t = FindType(fullName);
                if (t == null) continue;

                PropertyInfo? prop = t.GetProperty("text", BindingFlags.Instance | BindingFlags.Public | BindingFlags.DeclaredOnly)
                                     ?? t.GetProperty("text", BindingFlags.Instance | BindingFlags.Public);
                MethodInfo? setter = prop?.GetSetMethod(true);
                if (prop == null || setter == null || setter.IsAbstract || !_patched.Add(setter))
                    continue;

                try
                {
                    harmony.Patch(setter, prefix: textPrefix);
                    if (typeof(UnityEngine.Object).IsAssignableFrom(t))
                        _unityObjTextTypes.Add((t, prop));

                    if (Plugin.Config_Debug.Value)
                        Plugin.Log.LogInfo($"[StaticTranslator] Hook dinámico activo: {fullName}.text");
                }
                catch (Exception ex)
                {
                    Plugin.Log.LogWarning($"[StaticTranslator] No se pudo parchear {fullName}.text: {ex.Message}");
                }
            }

            // 2. IMGUI (UnityEngine.GUIContent)
            Type? guiContent = FindType("UnityEngine.GUIContent");
            if (guiContent != null)
            {
                try
                {
                    var ctor = guiContent.GetConstructor(new[] { typeof(string) });
                    if (ctor != null && _patched.Add(ctor))
                        harmony.Patch(ctor, prefix: textPrefix);

                    var setter = guiContent.GetProperty("text", BindingFlags.Instance | BindingFlags.Public)?.GetSetMethod(true);
                    if (setter != null && _patched.Add(setter))
                        harmony.Patch(setter, prefix: textPrefix);

                    if (Plugin.Config_Debug.Value)
                        Plugin.Log.LogInfo("[StaticTranslator] Hook dinámico activo: UnityEngine.GUIContent (IMGUI)");
                }
                catch (Exception ex)
                {
                    Plugin.Log.LogWarning($"[StaticTranslator] No se pudo parchear GUIContent: {ex.Message}");
                }
            }

            // 3. Febucci TextAnimator (efectos <shake>, <wiggle>, <bounce>, etc.)
            (string typeName, string methodName)[] textAnimatorTargets =
            {
                ("Febucci.UI.Core.TAnimPlayerBase", "ShowText"),
                ("Febucci.UI.Core.TypewriterCore", "ShowText"),
                ("Febucci.UI.TextAnimator", "SetText"),
                ("Febucci.UI.Core.TAnimCore", "SetText"),
            };

            foreach (var (typeName, methodName) in textAnimatorTargets)
            {
                Type? t = FindType(typeName);
                if (t == null) continue;

                foreach (var m in t.GetMethods(BindingFlags.Instance | BindingFlags.Public | BindingFlags.DeclaredOnly))
                {
                    if (m.Name != methodName || m.IsAbstract) continue;
                    var ps = m.GetParameters();
                    if (ps.Length < 1 || ps[0].ParameterType != typeof(string)) continue;
                    if (!_patched.Add(m)) continue;

                    try
                    {
                        harmony.Patch(m, prefix: textPrefix);
                        if (Plugin.Config_Debug.Value)
                            Plugin.Log.LogInfo($"[StaticTranslator] Hook dinámico activo: {typeName}.{methodName}");
                    }
                    catch (Exception ex)
                    {
                        Plugin.Log.LogWarning($"[StaticTranslator] No se pudo parchear {typeName}.{methodName}: {ex.Message}");
                    }
                }
            }
        }

        public static int Rescan()
        {
            int translated = 0;
            foreach (var (t, prop) in _unityObjTextTypes)
            {
                UnityEngine.Object[] objs;
                try { objs = Resources.FindObjectsOfTypeAll(t); }
                catch { continue; }

                foreach (var obj in objs)
                {
                    if (obj == null) continue;
                    if (obj is Component comp && !comp.gameObject.scene.IsValid()) continue;

                    string? cur = prop.GetValue(obj) as string;
                    if (string.IsNullOrEmpty(cur)) continue;

                    string? tr = CsvLoader.Translate(cur!);
                    if (tr != null && tr != cur)
                    {
                        prop.SetValue(obj, tr);
                        translated++;
                    }
                }
            }
            return translated;
        }

        private static void OnSetTextPrefix(ref string __0)
        {
            try
            {
                if (InGameEditor.IsDrawing || !Plugin.IsEnabled || !CsvLoader.IsLoaded || string.IsNullOrEmpty(__0))
                    return;

                string? tr = CsvLoader.Translate(__0);
                if (tr != null)
                    __0 = tr;
            }
            catch { }
        }

        private static Type? FindType(string fullName)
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
    }
}

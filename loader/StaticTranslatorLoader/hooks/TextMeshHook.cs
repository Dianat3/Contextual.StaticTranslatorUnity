using HarmonyLib;
using UnityEngine;

namespace StaticTranslatorLoader.Hooks
{
    /// <summary>
    /// Hook sobre TextMesh (texto 3D legacy de Unity).
    ///
    /// TextMesh es un componente nativo (no MonoBehaviour de UI),
    /// así que el patch es directo sobre la clase nativa.
    /// </summary>
    [HarmonyPatch(typeof(TextMesh))]
    internal static class TextMeshHook
    {
        [HarmonyPatch("text", MethodType.Setter)]
        [HarmonyPrefix]
        private static void OnSetText(TextMesh __instance, ref string value)
        {
            if (!Plugin.IsEnabled || string.IsNullOrEmpty(value))
                return;

            var translation = CsvLoader.Translate(value);
            if (translation != null)
            {
                if (Plugin.Config_Debug.Value)
                    Plugin.Log.LogDebug($"[TextMesh] {value.Substring(0, System.Math.Min(40, value.Length))} → {translation.Substring(0, System.Math.Min(40, translation.Length))}");

                value = translation;
            }
        }
    }
}

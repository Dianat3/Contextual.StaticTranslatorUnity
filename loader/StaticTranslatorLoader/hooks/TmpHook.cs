using System.Collections.Generic;
using HarmonyLib;
using TMPro;

namespace StaticTranslatorLoader.Hooks
{
    /// <summary>
    /// Hook sobre TextMeshPro y TextMeshProUGUI.
    /// Intercepta el setter de TMP_Text.text para traducciones en tiempo real
    /// y soporta animaciones tipo typewriter (Substring(0, i)).
    /// </summary>
    [HarmonyPatch(typeof(TMP_Text))]
    internal static class TmpHook
    {
        private static readonly Dictionary<int, string> _lastRaw = new();

        [HarmonyPatch("text", MethodType.Setter)]
        [HarmonyPrefix]
        internal static void OnSetText(TMP_Text __instance, [HarmonyArgument(0)] ref string value)
        {
            if (!Plugin.IsEnabled || string.IsNullOrEmpty(value)) return;

            int id = __instance.GetInstanceID();
            _lastRaw.TryGetValue(id, out var prev);
            if (_lastRaw.Count > 512) _lastRaw.Clear();
            _lastRaw[id] = value;

            string original = value;
            var translation = CsvLoader.Translate(original);
            if (translation != null)
            {
                CsvLoader.RememberOriginal(id, original);
                value = translation;
                TextStyleHelper.Apply(__instance, original, translation);
                // El límite puede haber sido calculado con el original (más corto).
                __instance.maxVisibleCharacters = translation.Length;
                return;
            }

            // Detectar progresión typewriter (el juego añade caracteres sobre el prefijo anterior)
            bool isTypewriterStep = prev != null && original.Length > prev.Length && original.StartsWith(prev);
            // Cambiar cada prefijo por una porción traducida hace que los juegos
            // que cuentan caracteres sobre el original corten el resultado.
            // Esperamos a recibir la frase completa (arriba) por defecto.
            if (Plugin.Config_TranslateTypewriterPrefixes.Value && (isTypewriterStep || original.Length >= 2))
            {
                var prefixTrans = CsvLoader.TranslatePrefix(original);
                if (prefixTrans != null)
                {
                    value = prefixTrans;
                    TextStyleHelper.Apply(__instance, original, prefixTrans);
                }
            }
        }
    }
}

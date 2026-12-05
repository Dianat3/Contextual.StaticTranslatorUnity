using System.Collections.Generic;
using HarmonyLib;
using UnityEngine.UI;

namespace StaticTranslatorLoader.Hooks
{
    /// <summary>
    /// Hook sobre Dropdown (UGUI) para traducir sus opciones.
    ///
    /// Estrategia:
    ///   - Patch de AddOptions(List&lt;string&gt;) y AddOptions(List&lt;OptionData&gt;)
    ///     para traducir antes de añadir.
    ///   - Patch de RefreshShownValue() (postfix) para traducir lo que ya está
    ///     en la lista cuando el Dropdown se activa.
    ///
    /// NOTA: TMP_Dropdown tiene la misma API; añadir un patch gemelo con
    ///   [HarmonyPatch(typeof(TMPro.TMP_Dropdown))]
    /// cuando haga falta (descomentar el bloque al final).
    /// </summary>
    [HarmonyPatch(typeof(Dropdown))]
    internal static class DropdownHook
    {
        // --- Traducir al añadir opciones como strings ---
        [HarmonyPatch(nameof(Dropdown.AddOptions), typeof(List<string>))]
        [HarmonyPrefix]
        private static void AddOptionsStrings(ref List<string> options)
        {
            if (!Plugin.IsEnabled || !CsvLoader.IsLoaded || options == null) return;
            for (int i = 0; i < options.Count; i++)
            {
                var t = CsvLoader.Translate(options[i]);
                if (t != null) options[i] = t;
            }
        }

        // --- Traducir al añadir opciones como OptionData ---
        [HarmonyPatch(nameof(Dropdown.AddOptions), typeof(List<Dropdown.OptionData>))]
        [HarmonyPrefix]
        private static void AddOptionsData(ref List<Dropdown.OptionData> options)
        {
            if (!Plugin.IsEnabled || !CsvLoader.IsLoaded || options == null) return;
            foreach (var opt in options)
            {
                if (opt == null || string.IsNullOrEmpty(opt.text)) continue;
                var t = CsvLoader.Translate(opt.text);
                if (t != null) opt.text = t;
            }
        }

        // --- Re-traducir lo que ya había en la lista cuando el Dropdown se refresca ---
        [HarmonyPatch(nameof(Dropdown.RefreshShownValue))]
        [HarmonyPrefix]
        private static void RefreshShownValue(Dropdown __instance)
        {
            if (!Plugin.IsEnabled || !CsvLoader.IsLoaded || __instance.options == null) return;
            foreach (var opt in __instance.options)
            {
                if (opt == null || string.IsNullOrEmpty(opt.text)) continue;
                var t = CsvLoader.Translate(opt.text);
                if (t != null) opt.text = t;
            }
        }
    }

    // ---------------------------------------------------------------------------
    // TMP_Dropdown — TextMeshPro dropdowns
    // ---------------------------------------------------------------------------
    [HarmonyPatch(typeof(TMPro.TMP_Dropdown))]
    internal static class TmpDropdownHook
    {
        [HarmonyPatch(nameof(TMPro.TMP_Dropdown.AddOptions), typeof(List<string>))]
        [HarmonyPrefix]
        private static void AddOptionsStrings(ref List<string> options)
        {
            if (!Plugin.IsEnabled || !CsvLoader.IsLoaded || options == null) return;
            for (int i = 0; i < options.Count; i++)
            {
                var t = CsvLoader.Translate(options[i]);
                if (t != null) options[i] = t;
            }
        }

        [HarmonyPatch(nameof(TMPro.TMP_Dropdown.AddOptions), typeof(List<TMPro.TMP_Dropdown.OptionData>))]
        [HarmonyPrefix]
        private static void AddOptionsData(ref List<TMPro.TMP_Dropdown.OptionData> options)
        {
            if (!CsvLoader.IsLoaded || options == null) return;
            foreach (var opt in options)
            {
                if (opt == null || string.IsNullOrEmpty(opt.text)) continue;
                var t = CsvLoader.Translate(opt.text);
                if (t != null) opt.text = t;
            }
        }

        [HarmonyPatch(nameof(TMPro.TMP_Dropdown.RefreshShownValue))]
        [HarmonyPrefix]
        private static void RefreshShownValue(TMPro.TMP_Dropdown __instance)
        {
            if (!CsvLoader.IsLoaded || __instance.options == null) return;
            foreach (var opt in __instance.options)
            {
                if (opt == null || string.IsNullOrEmpty(opt.text)) continue;
                var t = CsvLoader.Translate(opt.text);
                if (t != null) opt.text = t;
            }
        }
    }
}

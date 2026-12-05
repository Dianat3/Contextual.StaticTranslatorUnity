using HarmonyLib;
using UnityEngine.UI;

namespace StaticTranslatorLoader.Hooks
{
    /// <summary>
    /// Hook sobre UnityEngine.UI.Text (UGUI legacy).
    ///
    /// Cubre también los placeholders de InputField, que son un Text hijo.
    /// </summary>
    [HarmonyPatch(typeof(Text))]
    internal static class UguiTextHook
    {
        [HarmonyPatch("text", MethodType.Setter)]
        [HarmonyPrefix]
        private static void OnSetText(Text __instance, ref string value)
        {
            if (!Plugin.IsEnabled || string.IsNullOrEmpty(value))
                return;

            string original = value;
            var translation = CsvLoader.Translate(original);
            if (translation != null)
            {
                CsvLoader.RememberOriginal(__instance.GetInstanceID(), original);
                if (Plugin.Config_Debug.Value)
                    Plugin.Log.LogDebug($"[UGUI] {original.Substring(0, System.Math.Min(40, original.Length))} → {translation.Substring(0, System.Math.Min(40, translation.Length))}");

                value = translation;
                TextStyleHelper.Apply(__instance, original, translation);
            }
        }

        [HarmonyPatch("OnEnable")]
        [HarmonyPostfix]
        private static void OnEnable(Text __instance)
        {
            if (!Plugin.IsEnabled || !CsvLoader.IsLoaded || string.IsNullOrEmpty(__instance.text))
                return;

            string original = __instance.text;
            var translation = CsvLoader.Translate(original);
            if (translation != null && translation != original)
            {
                CsvLoader.RememberOriginal(__instance.GetInstanceID(), original);
                __instance.text = translation;
                TextStyleHelper.Apply(__instance, original, translation);
            }
        }
    }
}

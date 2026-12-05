using System;
using System.Text.RegularExpressions;

namespace StaticTranslatorLoader
{
    internal static class AutoFitHelper
    {
        private static readonly Regex RichTagRegex = new Regex("<[^>]+>", RegexOptions.Compiled);

        /// <summary>
        /// Calcula un factor de reducción cuando la traducción es más larga que el texto original.
        /// Unity AutoSize solo reduce si hay desbordamiento del RectTransform; si el contenedor
        /// es alto o usa Overflow, esto evita que el texto se salga o solape con otros elementos.
        /// </summary>
        public static float ComputeLengthScale(string? original, string? translated)
        {
            if (string.IsNullOrEmpty(original) || string.IsNullOrEmpty(translated))
                return 1f;

            string origVisible = RichTagRegex.Replace(original!, string.Empty).Trim();
            string transVisible = RichTagRegex.Replace(translated!, string.Empty).Trim();

            int origLen = origVisible.Length;
            int transLen = transVisible.Length;
            if (origLen <= 0 || transLen <= origLen)
                return 1f;

            float ratio = (float)origLen / transLen;
            bool isMultiLine = origLen > 80 || original!.IndexOf('\n') >= 0 || translated!.IndexOf('\n') >= 0;

            float scale = isMultiLine ? (float)Math.Sqrt(ratio) : ratio;
            float minScale = 0.70f;
            if (scale < minScale) scale = minScale;
            if (scale > 1f) scale = 1f;
            return scale;
        }
    }
}

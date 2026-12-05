using System;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;

namespace StaticTranslatorLoader
{
    /// <summary>
    /// Calcula el id de un texto de la misma forma que csv_io.py en Python.
    ///
    /// Algoritmo (DEBE ser idéntico al de Python):
    ///   1. strip()
    ///   2. Unificar saltos de línea a \n
    ///   3. Colapsar runs de espacios/tabs a un único espacio
    ///   4. SHA-1 del resultado en UTF-8
    ///   5. Tomar los primeros 16 caracteres hex (minúscula)
    ///
    /// Si cambias esto, cambia normalize_text() y compute_id() en csv_io.py
    /// y regenera el CSV completo.
    /// </summary>
    public static class IdHash
    {
        // Reutilizamos el mismo objeto SHA1 (thread-safe en .NET 4.6+ para Create())
        private static readonly SHA1 _sha1 = SHA1.Create();
        private static readonly object _lock = new object();

        private static readonly Regex _multiSpace = new Regex(@"[ \t]+", RegexOptions.Compiled);

        /// <summary>
        /// Calcula el id estable de 16 hex chars para el texto dado.
        /// </summary>
        public static string Compute(string text)
        {
            var normalized = Normalize(text);
            byte[] bytes = Encoding.UTF8.GetBytes(normalized);

            byte[] hash;
            lock (_lock)
            {
                hash = _sha1.ComputeHash(bytes);
            }

            // Convertir a hex y tomar los primeros 16 caracteres
            var hex = BitConverter.ToString(hash).Replace("-", "").ToLowerInvariant();
            return hex.Substring(0, 16);
        }

        /// <summary>
        /// Normalización canónica del texto.
        /// </summary>
        public static string Normalize(string text)
        {
            if (string.IsNullOrEmpty(text))
                return string.Empty;

            // 1. strip
            text = text.Trim();

            // 2. Unificar saltos de línea a \n
            text = text.Replace("\r\n", "\n").Replace("\r", "\n");

            // 3. Colapsar runs de espacios/tabs inline a un espacio
            text = _multiSpace.Replace(text, " ");

            return text;
        }
    }
}

using System;
using System.Collections.Generic;
using System.IO;

namespace StaticTranslatorLoader
{
    /// <summary>
    /// Lector CSV mínimo que maneja:
    ///   - Campos entre comillas dobles (con comas, comillas escapadas "" y \n internos).
    ///   - Codificación UTF-8 con BOM.
    ///
    /// No depende de ninguna librería externa para mantener el plugin simple.
    /// Si se quiere más robustez, sustituir por CsvHelper.
    /// </summary>
    internal class SimpleCsvReader : IDisposable
    {
        private readonly TextReader _reader;
        private bool _disposed;

        public SimpleCsvReader(TextReader reader)
        {
            _reader = reader;
        }

        /// <summary>
        /// Lee la siguiente fila del CSV.
        /// Devuelve null al llegar al final del archivo.
        /// </summary>
        public string[]? ReadRow()
        {
            var fields = new List<string>();
            var field  = new System.Text.StringBuilder();
            bool inQuotes = false;
            bool started  = false;

            while (true)
            {
                int ch = _reader.Read();

                if (ch == -1)
                {
                    if (!started && fields.Count == 0)
                        return null;  // EOF sin datos

                    fields.Add(field.ToString());
                    return fields.ToArray();
                }

                char c = (char)ch;

                if (inQuotes)
                {
                    if (c == '"')
                    {
                        // Comilla doble escapada ("") o cierre de campo
                        int next = _reader.Peek();
                        if (next == '"')
                        {
                            _reader.Read();
                            field.Append('"');
                        }
                        else
                        {
                            inQuotes = false;
                        }
                    }
                    else
                    {
                        field.Append(c);
                    }
                }
                else
                {
                    if (c == '"' && field.Length == 0)
                    {
                        inQuotes = true;
                        started  = true;
                    }
                    else if (c == ',')
                    {
                        fields.Add(field.ToString());
                        field.Clear();
                        started = true;
                    }
                    else if (c == '\n')
                    {
                        // Fin de fila
                        fields.Add(field.ToString());
                        return fields.ToArray();
                    }
                    else if (c == '\r')
                    {
                        // Ignorar \r (manejar \r\n)
                        int next = _reader.Peek();
                        if (next == '\n') _reader.Read();

                        fields.Add(field.ToString());
                        return fields.ToArray();
                    }
                    else
                    {
                        field.Append(c);
                        started = true;
                    }
                }
            }
        }

        public void Dispose()
        {
            if (!_disposed)
            {
                _reader.Dispose();
                _disposed = true;
            }
        }
    }
}

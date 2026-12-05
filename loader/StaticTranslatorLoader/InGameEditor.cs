using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;
using UnityEngine;

namespace StaticTranslatorLoader
{
    /// <summary>
    /// Editor en vivo dentro del juego (F8) usando IMGUI nativo de Unity.
    /// Permite ver traducciones recientes o buscar en todo el CSV, editar
    /// cualquier línea y aplicarla inmediatamente al juego y al archivo CSV.
    /// </summary>
    internal static class InGameEditor
    {
        public static bool IsOpen { get; private set; }
        internal static bool IsDrawing { get; private set; }

        private static Rect _winRect = new Rect(40f, 40f, 700f, 520f);
        private static Vector2 _scrollPos;
        private static string _searchQuery = string.Empty;
        private static string _lastSearchQuery = "\0";
        private static string _statusMsg = string.Empty;
        private static List<(string Id, string Original, string Translation)> _entries = new();
        private static readonly Dictionary<string, string> _drafts = new(StringComparer.Ordinal);
        private static bool _stylesInit;
        private static GUIStyle? _winStyle;
        private static GUIStyle? _origStyle;
        private static GUIStyle? _fieldStyle;
        private static GUIStyle? _btnStyle;
        private static GUIStyle? _statusStyle;
        private static Texture2D? _bgTex;
        private static Texture2D? _cardTex;
        private static Texture2D? _btnTex;

        public static void Toggle()
        {
            IsOpen = !IsOpen;
            if (IsOpen)
            {
                _statusMsg = string.Empty;
                _drafts.Clear();
                RefreshList();
                // Centrar suavemente si cabe en la pantalla
                float w = Mathf.Min(720f, Screen.width - 40f);
                float h = Mathf.Min(540f, Screen.height - 60f);
                _winRect = new Rect((Screen.width - w) * 0.5f, (Screen.height - h) * 0.5f, w, h);
            }
        }

        private static void RefreshList()
        {
            _lastSearchQuery = _searchQuery;
            _entries = string.IsNullOrWhiteSpace(_searchQuery)
                ? CsvLoader.GetRecentEntries(40)
                : CsvLoader.SearchEntries(_searchQuery, 40);

            _drafts.Clear();
            foreach (var e in _entries)
                _drafts[e.Id] = e.Translation;
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        public static void Draw()
        {
            if (!IsOpen) return;
            IsDrawing = true;
            try
            {
                EnsureStyles();

                _winRect = GUI.Window(
                    0x53544544, // "STED"
                    _winRect,
                    DrawWindowContents,
                    "StaticTranslator — Editor en vivo (F8)",
                    _winStyle ?? GUI.skin.window);
            }
            finally
            {
                IsDrawing = false;
            }
        }

        private static void EnsureStyles()
        {
            if (_stylesInit) return;
            _stylesInit = true;

            _bgTex = MakeTex(new Color(0.10f, 0.07f, 0.19f, 0.95f));
            _cardTex = MakeTex(new Color(0.16f, 0.11f, 0.28f, 0.95f));
            _btnTex = MakeTex(new Color(0.54f, 0.34f, 0.85f, 1.0f));

            _winStyle = new GUIStyle(GUI.skin.window)
            {
                fontSize = 14,
                fontStyle = FontStyle.Bold,
                padding = new RectOffset(14, 14, 28, 12)
            };
            _winStyle.normal.background = _bgTex;
            _winStyle.onNormal.background = _bgTex;
            _winStyle.normal.textColor = new Color(0.95f, 0.90f, 1.0f);

            _origStyle = new GUIStyle(GUI.skin.label)
            {
                fontSize = 12,
                wordWrap = true
            };
            _origStyle.normal.textColor = new Color(0.78f, 0.74f, 0.90f);

            _fieldStyle = new GUIStyle(GUI.skin.textField)
            {
                fontSize = 13,
                wordWrap = true,
                padding = new RectOffset(6, 6, 5, 5)
            };
            _fieldStyle.normal.background = _cardTex;
            _fieldStyle.focused.background = _cardTex;
            _fieldStyle.normal.textColor = Color.white;
            _fieldStyle.focused.textColor = Color.white;

            _btnStyle = new GUIStyle(GUI.skin.button)
            {
                fontSize = 12,
                fontStyle = FontStyle.Bold,
                padding = new RectOffset(10, 10, 5, 5)
            };
            _btnStyle.normal.background = _btnTex;
            _btnStyle.normal.textColor = Color.white;

            _statusStyle = new GUIStyle(GUI.skin.label)
            {
                fontSize = 12,
                fontStyle = FontStyle.Bold
            };
            _statusStyle.normal.textColor = new Color(0.42f, 0.92f, 0.70f);
        }

        private static Texture2D MakeTex(Color col)
        {
            var tex = new Texture2D(1, 1);
            tex.hideFlags = HideFlags.HideAndDontSave;
            tex.SetPixel(0, 0, col);
            tex.Apply();
            return tex;
        }

        private static void DrawWindowContents(int windowId)
        {
            IsDrawing = true;
            try
            {
                DrawWindowContentsInner();
            }
            finally
            {
                IsDrawing = false;
            }
        }

        private static void DrawWindowContentsInner()
        {
            // Barra superior: búsqueda + refrescar + cerrar
            GUILayout.BeginHorizontal();
            GUILayout.Label("Buscar:", _origStyle, GUILayout.Width(52f));
            string newQuery = GUILayout.TextField(_searchQuery, _fieldStyle, GUILayout.ExpandWidth(true));
            if (newQuery != _searchQuery)
            {
                _searchQuery = newQuery;
                RefreshList();
            }

            if (GUILayout.Button("Actualizar", _btnStyle, GUILayout.Width(86f)))
            {
                GUI.FocusControl(null);
                RefreshList();
                _statusMsg = "Lista actualizada.";
            }

            if (GUILayout.Button("Cerrar (F8)", _btnStyle, GUILayout.Width(90f)))
            {
                IsOpen = false;
                return;
            }
            GUILayout.EndHorizontal();

            GUILayout.Space(6f);

            string subtitle = string.IsNullOrWhiteSpace(_searchQuery)
                ? $"Mostrando {_entries.Count} traducciones recientes (escribe arriba para buscar en las {CsvLoader.Count} del CSV):"
                : $"Resultados para '{_searchQuery}': {_entries.Count}";
            GUILayout.Label(subtitle, _origStyle);
            GUILayout.Space(4f);

            _scrollPos = GUILayout.BeginScrollView(_scrollPos, GUILayout.ExpandHeight(true));
            if (_entries.Count == 0)
            {
                GUILayout.Label("No hay traducciones para mostrar todavía.", _origStyle);
            }
            else
            {
                for (int i = 0; i < _entries.Count; i++)
                {
                    var entry = _entries[i];
                    GUILayout.BeginVertical(GUI.skin.box);
                    GUILayout.Label($"Original: {entry.Original}", _origStyle);

                    GUILayout.BeginHorizontal();
                    GUI.SetNextControlName("st_edit_" + entry.Id);
                    string draft = _drafts.TryGetValue(entry.Id, out var d) ? d : entry.Translation;
                    string edited = GUILayout.TextField(draft, _fieldStyle, GUILayout.ExpandWidth(true));
                    if (edited != draft)
                        _drafts[entry.Id] = edited;

                    if (GUILayout.Button("Aplicar", _btnStyle, GUILayout.Width(72f)))
                    {
                        GUI.FocusControl(null);
                        if (CsvLoader.UpdateAndSave(entry.Id, edited))
                        {
                            _entries[i] = (entry.Id, entry.Original, edited);
                            _drafts[entry.Id] = edited;
                            Plugin.RescanScene(useRemembered: true);
                            _statusMsg = "✔ Guardado en CSV y aplicado en pantalla.";
                        }
                        else
                        {
                            _statusMsg = "✖ No se pudo guardar el CSV.";
                        }
                    }
                    GUILayout.EndHorizontal();
                    GUILayout.EndVertical();
                    GUILayout.Space(4f);
                }
            }
            GUILayout.EndScrollView();

            if (!string.IsNullOrEmpty(_statusMsg))
            {
                GUILayout.Space(4f);
                GUILayout.Label(_statusMsg, _statusStyle);
            }

            GUI.DragWindow(new Rect(0f, 0f, 10000f, 24f));
        }
    }
}

using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;
using UnityEngine;

namespace StaticTranslatorLoader
{
    /// <summary>
    /// Editor en vivo dentro del juego (F8) usando IMGUI nativo de Unity (Mono e IL2CPP).
    /// Usa llamadas GUI.* con Rect explícitos para máxima compatibilidad entre Mono e IL2CPP.
    /// </summary>
    internal static class InGameEditor
    {
        public static bool IsOpen { get; private set; }
        internal static bool IsDrawing { get; private set; }

        private static Rect _winRect = new Rect(40f, 40f, 700f, 520f);
        private static Vector2 _scrollPos;
        private static string _searchQuery = string.Empty;
        private static string _statusMsg = string.Empty;
        private static List<(string Id, string Original, string Translation)> _entries = new();
        private static readonly Dictionary<string, string> _drafts = new(StringComparer.Ordinal);
        private static bool _stylesInit;
        private static GUIStyle? _winStyle;
        private static GUIStyle? _boxStyle;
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
                float w = Mathf.Min(720f, Screen.width - 40f);
                float h = Mathf.Min(540f, Screen.height - 60f);
                _winRect = new Rect((Screen.width - w) * 0.5f, (Screen.height - h) * 0.5f, w, h);
            }
        }

        private static void RefreshList()
        {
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
                    (GUI.WindowFunction)DrawWindowContents,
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

            _boxStyle = new GUIStyle(GUI.skin.box);
            _boxStyle.normal.background = MakeTex(new Color(0.13f, 0.09f, 0.23f, 0.92f));

            _origStyle = new GUIStyle(GUI.skin.label)
            {
                fontSize = 12,
                wordWrap = true
            };
            _origStyle.normal.textColor = new Color(0.78f, 0.74f, 0.90f);

            _fieldStyle = new GUIStyle(GUI.skin.textField)
            {
                fontSize = 13,
                wordWrap = false,
                padding = new RectOffset(6, 6, 4, 4)
            };
            _fieldStyle.normal.background = _cardTex;
            _fieldStyle.focused.background = _cardTex;
            _fieldStyle.normal.textColor = Color.white;
            _fieldStyle.focused.textColor = Color.white;

            _btnStyle = new GUIStyle(GUI.skin.button)
            {
                fontSize = 12,
                fontStyle = FontStyle.Bold,
                padding = new RectOffset(8, 8, 4, 4)
            };
            _btnStyle.normal.background = _btnTex;
            _btnStyle.hover.background = _btnTex;
            _btnStyle.active.background = _btnTex;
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
            float pad = 14f;
            float innerW = _winRect.width - pad * 2f;
            float y = 30f;

            // Barra superior: Buscar + Actualizar + Cerrar
            GUI.Label(new Rect(pad, y + 3f, 54f, 24f), "Buscar:", _origStyle);
            float searchW = innerW - 56f - 90f - 94f - 16f;
            GUI.SetNextControlName("st_search");
            string newQuery = GUI.TextField(new Rect(pad + 56f, y, searchW, 26f), _searchQuery, _fieldStyle);
            if (newQuery != _searchQuery)
            {
                _searchQuery = newQuery;
                RefreshList();
            }

            if (GUI.Button(new Rect(pad + 56f + searchW + 8f, y, 88f, 26f), "Actualizar", _btnStyle))
            {
                GUI.FocusControl(null);
                RefreshList();
                _statusMsg = "Lista actualizada.";
            }

            if (GUI.Button(new Rect(pad + innerW - 92f, y, 92f, 26f), "Cerrar (F8)", _btnStyle))
            {
                IsOpen = false;
                return;
            }

            y += 34f;
            string subtitle = string.IsNullOrWhiteSpace(_searchQuery)
                ? $"Mostrando {_entries.Count} traducciones recientes (escribe arriba para buscar en las {CsvLoader.Count} del CSV):"
                : $"Resultados para '{_searchQuery}': {_entries.Count}";
            GUI.Label(new Rect(pad, y, innerW, 20f), subtitle, _origStyle);
            y += 24f;

            float statusH = string.IsNullOrEmpty(_statusMsg) ? 0f : 24f;
            float scrollH = _winRect.height - y - pad - statusH;
            float rowH = 66f;
            float viewW = innerW - 20f;
            float contentH = Mathf.Max(scrollH, _entries.Count * (rowH + 6f) + 6f);

            _scrollPos = GUI.BeginScrollView(
                new Rect(pad, y, innerW, scrollH),
                _scrollPos,
                new Rect(0f, 0f, viewW, contentH));

            if (_entries.Count == 0)
            {
                GUI.Label(new Rect(8f, 8f, viewW - 16f, 24f), "No hay traducciones para mostrar todavía.", _origStyle);
            }
            else
            {
                float ry = 4f;
                for (int i = 0; i < _entries.Count; i++)
                {
                    var entry = _entries[i];
                    GUI.Box(new Rect(0f, ry, viewW, rowH), string.Empty, _boxStyle);

                    string origSingle = entry.Original.Replace("\r", "").Replace("\n", " ↵ ");
                    GUI.Label(new Rect(8f, ry + 5f, viewW - 16f, 20f), $"Original: {origSingle}", _origStyle);

                    GUI.SetNextControlName("st_edit_" + entry.Id);
                    string draft = _drafts.TryGetValue(entry.Id, out var d) ? d : entry.Translation;
                    string edited = GUI.TextField(new Rect(8f, ry + 30f, viewW - 96f, 28f), draft, _fieldStyle);
                    if (edited != draft)
                        _drafts[entry.Id] = edited;

                    if (GUI.Button(new Rect(viewW - 82f, ry + 30f, 74f, 28f), "Aplicar", _btnStyle))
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

                    ry += rowH + 6f;
                }
            }

            GUI.EndScrollView();

            if (!string.IsNullOrEmpty(_statusMsg))
                GUI.Label(new Rect(pad, _winRect.height - pad - 20f, innerW, 20f), _statusMsg, _statusStyle);

            GUI.DragWindow(new Rect(0f, 0f, 10000f, 26f));
        }
    }
}

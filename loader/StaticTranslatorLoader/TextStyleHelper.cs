using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32;
using TMPro;
using UnityEngine;
using UnityEngine.TextCore;
using UnityEngine.TextCore.LowLevel;
using UnityEngine.UI;

namespace StaticTranslatorLoader
{
    /// <summary>
    /// Aplica fuente personalizada, auto-ajuste al contenedor y escala de fuente
    /// una sola vez por instancia de texto traducida.
    /// </summary>
    internal static class TextStyleHelper
    {
        private static readonly HashSet<int> _fontAppliedIds = new HashSet<int>();
        private static readonly Dictionary<int, float> _baseFontSizes = new Dictionary<int, float>();
        private static bool _fontInitialized;
        private static bool _tmpFontFailed;
        private static string? _resolvedFontFile;
        private static Font? _customFont;

        // Aislado en clase aparte para no exigir Unity.TextMeshPro.dll cuando se usa solo UGUI.
        private static class TmpFontHolder
        {
            public static TMP_FontAsset? CustomTmpFont;
        }

        [DllImport("gdi32.dll", CharSet = CharSet.Unicode)]
        private static extern int AddFontResourceEx(string lpszFilename, uint fl, IntPtr pdv);

        private const uint FR_PRIVATE = 0x10;

        public static void Apply(TMP_Text obj, string? original = null, string? translated = null)
        {
            if (obj == null) return;

            EnsureCustomFontLoaded();
            if (!string.IsNullOrEmpty(_resolvedFontFile))
            {
                Shader? refShader = GetTmpFontShader(obj.font);
                EnsureTmpFontLoaded(refShader);
            }

            int id = obj.GetInstanceID();
            if (_fontAppliedIds.Add(id) && TmpFontHolder.CustomTmpFont != null)
            {
                obj.font = TmpFontHolder.CustomTmpFont;
                obj.ForceMeshUpdate();
                obj.SetAllDirty();
            }

            float scale = Plugin.Config_FontScale.Value;
            if (obj.enableAutoSizing)
            {
                if (Mathf.Abs(scale - 1f) > 0.001f)
                {
                    if (!_baseFontSizes.TryGetValue(id, out float baseMax))
                    {
                        if (_baseFontSizes.Count > 2048) _baseFontSizes.Clear();
                        baseMax = obj.fontSizeMax;
                        if (baseMax <= 0f) return;
                        _baseFontSizes[id] = baseMax;
                    }
                    obj.fontSizeMax = baseMax * scale;
                }
                return;
            }

            if (!_baseFontSizes.TryGetValue(id, out float baseSize))
            {
                if (_baseFontSizes.Count > 2048) _baseFontSizes.Clear();
                baseSize = obj.fontSize;
                if (baseSize <= 0f) return;
                _baseFontSizes[id] = baseSize;
            }

            bool autoFit = Plugin.Config_AutoFit.Value;
            float lengthScale = autoFit ? AutoFitHelper.ComputeLengthScale(original, translated) : 1f;
            float minAllowed = Mathf.Min(6f, baseSize * 0.25f);
            float targetSize = Mathf.Max(minAllowed, baseSize * scale * lengthScale);

            if (Mathf.Abs(scale - 1f) > 0.001f || lengthScale < 0.999f)
                obj.fontSize = targetSize;
        }

        public static void Apply(Text obj, string? original = null, string? translated = null)
        {
            if (obj == null) return;
            EnsureCustomFontLoaded();

            int id = obj.GetInstanceID();
            if (_fontAppliedIds.Add(id) && _customFont != null)
                obj.font = _customFont;

            float scale = Plugin.Config_FontScale.Value;
            if (obj.resizeTextForBestFit)
            {
                if (Mathf.Abs(scale - 1f) > 0.001f)
                {
                    if (!_baseFontSizes.TryGetValue(id, out float baseMax))
                    {
                        if (_baseFontSizes.Count > 2048) _baseFontSizes.Clear();
                        baseMax = obj.resizeTextMaxSize;
                        if (baseMax <= 0f) return;
                        _baseFontSizes[id] = baseMax;
                    }
                    obj.resizeTextMaxSize = Mathf.Max(1, Mathf.RoundToInt(baseMax * scale));
                }
                return;
            }

            if (!_baseFontSizes.TryGetValue(id, out float baseSize))
            {
                if (_baseFontSizes.Count > 2048) _baseFontSizes.Clear();
                baseSize = obj.fontSize;
                if (baseSize <= 0f) return;
                _baseFontSizes[id] = baseSize;
            }

            bool autoFit = Plugin.Config_AutoFit.Value;
            float lengthScale = autoFit ? AutoFitHelper.ComputeLengthScale(original, translated) : 1f;
            int targetSize = Mathf.Max(1, Mathf.RoundToInt(baseSize * scale * lengthScale));

            if (Mathf.Abs(scale - 1f) > 0.001f || lengthScale < 0.999f)
                obj.fontSize = targetSize;
        }

        private static void EnsureCustomFontLoaded()
        {
            if (_fontInitialized)
                return;

            string spec = Plugin.Config_CustomFontPath.Value?.Trim() ?? string.Empty;
            if (string.IsNullOrEmpty(spec))
            {
                _fontInitialized = true;
                return;
            }

            try
            {
                _fontInitialized = true;
                _resolvedFontFile = ResolveFontFilePath(spec);
                string osFamily = spec;

                if (_resolvedFontFile != null)
                {
                    AddFontResourceEx(_resolvedFontFile, FR_PRIVATE, IntPtr.Zero);
                    osFamily = ReadTtfFamilyName(_resolvedFontFile)
                               ?? Path.GetFileNameWithoutExtension(_resolvedFontFile);
                }

                _customFont = Font.CreateDynamicFontFromOSFont(osFamily, 32);
                if (_customFont != null)
                    _customFont.hideFlags = HideFlags.HideAndDontSave;
            }
            catch (Exception ex)
            {
                _tmpFontFailed = true;
                Plugin.Log.LogWarning($"[StaticTranslator] No se pudo cargar la fuente '{spec}': {ex}");
            }
        }

        private static void EnsureTmpFontLoaded(Shader? referenceShader)
        {
            if (TmpFontHolder.CustomTmpFont != null || _tmpFontFailed || _resolvedFontFile == null || referenceShader == null)
                return;

            try
            {
                TmpFontHolder.CustomTmpFont = BuildTmpFontAssetFromFile(_resolvedFontFile, referenceShader);
                if (TmpFontHolder.CustomTmpFont != null)
                    Plugin.Log.LogInfo($"[StaticTranslator] Fuente TMP SDF cargada: '{_resolvedFontFile}'");
                else
                    _tmpFontFailed = true;
            }
            catch (Exception ex)
            {
                _tmpFontFailed = true;
                Plugin.Log.LogWarning($"[StaticTranslator] No se pudo cargar fuente TMP SDF: {ex}");
            }
        }

        private static TMP_FontAsset? BuildTmpFontAssetFromFile(string ttfPath, Shader shader)
        {
            if (FontEngine.InitializeFontEngine() != FontEngineError.Success)
                return null;
            if (FontEngine.LoadFontFace(ttfPath, 64) != FontEngineError.Success)
                return null;

            // Recolectar codepoints: ASCII + Latin-1 + todos los caracteres usados en el CSV
            var unicodes = new HashSet<uint>();
            for (uint c = 0x20; c <= 0x7E; c++) unicodes.Add(c);
            for (uint c = 0xA0; c <= 0xFF; c++) unicodes.Add(c);
            foreach (char ch in "“”‘’—–…•♪♡★☆") unicodes.Add(ch);
            foreach (string tr in CsvLoader.AllTranslations)
            {
                foreach (char ch in tr)
                    if (!char.IsControl(ch))
                        unicodes.Add(ch);
            }

            var glyphToUnicodes = new Dictionary<uint, List<uint>>();
            var glyphIndexes = new List<uint>();
            foreach (uint cp in unicodes)
            {
                if (FontEngine.TryGetGlyphIndex(cp, out uint gIdx) && gIdx != 0)
                {
                    if (!glyphToUnicodes.TryGetValue(gIdx, out var list))
                    {
                        list = new List<uint>();
                        glyphToUnicodes[gIdx] = list;
                        glyphIndexes.Add(gIdx);
                    }
                    list.Add(cp);
                }
            }

            const int atlasSize = 1024;
            const int padding = 6;
            var atlas = new Texture2D(atlasSize, atlasSize, TextureFormat.Alpha8, false);
            atlas.hideFlags = HideFlags.HideAndDontSave;

            var freeRects = new List<GlyphRect> { new GlyphRect(0, 0, atlasSize, atlasSize) };
            var usedRects = new List<GlyphRect>();

            // Llamar a FontEngine.TryAddGlyphsToTexture(List<uint>, int, GlyphPackingMode, List<GlyphRect>, List<GlyphRect>, GlyphRenderMode, Texture2D, out Glyph[])
            var tryAddMethod = typeof(FontEngine).GetMethod(
                "TryAddGlyphsToTexture",
                BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic,
                null,
                new[]
                {
                    typeof(List<uint>), typeof(int), typeof(GlyphPackingMode),
                    typeof(List<GlyphRect>), typeof(List<GlyphRect>),
                    typeof(GlyphRenderMode), typeof(Texture2D), typeof(Glyph[]).MakeByRefType()
                },
                null);

            if (tryAddMethod == null)
            {
                Plugin.Log.LogWarning("[StaticTranslator] FontEngine.TryAddGlyphsToTexture no encontrado.");
                return null;
            }

            object?[] invokeArgs =
            {
                glyphIndexes, padding, GlyphPackingMode.BestShortSideFit,
                freeRects, usedRects, GlyphRenderMode.SDFAA, atlas, null
            };
            tryAddMethod.Invoke(null, invokeArgs);
            var glyphs = invokeArgs[7] as Glyph[];
            if (glyphs == null || glyphs.Length == 0)
            {
                Plugin.Log.LogWarning("[StaticTranslator] No se pudieron renderizar glifos en el atlas SDF.");
                return null;
            }

            var fontAsset = ScriptableObject.CreateInstance<TMP_FontAsset>();
            fontAsset.hideFlags = HideFlags.HideAndDontSave;
            fontAsset.name = $"StaticTranslator_{Path.GetFileNameWithoutExtension(ttfPath)}";
            fontAsset.atlasPopulationMode = AtlasPopulationMode.Static;
            fontAsset.faceInfo = FontEngine.GetFaceInfo();
            SetField(fontAsset, "m_AtlasWidth", atlasSize);
            SetField(fontAsset, "m_AtlasHeight", atlasSize);
            SetField(fontAsset, "m_AtlasPadding", padding);
            SetField(fontAsset, "m_AtlasRenderMode", GlyphRenderMode.SDFAA);
            fontAsset.atlasTextures = new[] { atlas };

            ShaderUtilities.GetShaderPropertyIDs();
            var mat = new Material(shader);
            mat.hideFlags = HideFlags.HideAndDontSave;
            mat.SetTexture(ShaderUtilities.ID_MainTex, atlas);
            mat.SetFloat(ShaderUtilities.ID_TextureWidth, atlasSize);
            mat.SetFloat(ShaderUtilities.ID_TextureHeight, atlasSize);
            mat.SetFloat(ShaderUtilities.ID_GradientScale, padding + 1);
            fontAsset.material = mat;

            var glyphList = fontAsset.glyphTable ?? new List<Glyph>();
            var charList = fontAsset.characterTable ?? new List<TMP_Character>();

            foreach (var g in glyphs)
            {
                if (g == null) continue;
                glyphList.Add(g);
                if (glyphToUnicodes.TryGetValue(g.index, out var cps))
                {
                    foreach (uint cp in cps)
                        charList.Add(new TMP_Character(cp, g));
                }
            }

            if (fontAsset.glyphTable == null)
                SetField(fontAsset, "m_GlyphTable", glyphList);
            if (fontAsset.characterTable == null)
                SetField(fontAsset, "m_CharacterTable", charList);

            fontAsset.ReadFontAssetDefinition();
            return fontAsset;
        }

        private static string? ResolveFontFilePath(string spec)
        {
            if (File.Exists(spec))
                return spec;

            if (!Path.IsPathRooted(spec))
            {
                string pluginLocal = Path.Combine(BepInEx.Paths.PluginPath, "StaticTranslator", spec);
                if (File.Exists(pluginLocal))
                    return pluginLocal;
            }

            string winFonts = Environment.GetFolderPath(Environment.SpecialFolder.Fonts);
            foreach (string ext in new[] { ".ttf", ".otf", "" })
            {
                string candidate = Path.Combine(winFonts, spec + ext);
                if (File.Exists(candidate))
                    return candidate;
            }

            try
            {
                using var key = Registry.LocalMachine.OpenSubKey(@"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts");
                if (key != null)
                {
                    foreach (string valName in key.GetValueNames())
                    {
                        if (valName.IndexOf(spec, StringComparison.OrdinalIgnoreCase) >= 0)
                        {
                            string? file = key.GetValue(valName) as string;
                            if (string.IsNullOrEmpty(file)) continue;
                            string full = Path.IsPathRooted(file!) ? file! : Path.Combine(winFonts, file!);
                            if (File.Exists(full))
                                return full;
                        }
                    }
                }
            }
            catch { }

            return null;
        }

        private static string? ReadTtfFamilyName(string path)
        {
            using var fs = File.OpenRead(path);
            using var br = new BinaryReader(fs);
            if (fs.Length < 12) return null;

            br.ReadUInt32();
            ushort numTables = ReadUInt16BE(br);
            br.ReadUInt16(); br.ReadUInt16(); br.ReadUInt16();

            uint nameOffset = 0;
            for (int i = 0; i < numTables; i++)
            {
                string tag = Encoding.ASCII.GetString(br.ReadBytes(4));
                br.ReadUInt32();
                uint offset = ReadUInt32BE(br);
                br.ReadUInt32();
                if (tag == "name")
                {
                    nameOffset = offset;
                    break;
                }
            }
            if (nameOffset == 0) return null;

            fs.Position = nameOffset;
            br.ReadUInt16();
            ushort count = ReadUInt16BE(br);
            ushort stringOffset = ReadUInt16BE(br);
            long storageStart = nameOffset + stringOffset;

            string? fallback = null;
            for (int i = 0; i < count; i++)
            {
                ushort platformId = ReadUInt16BE(br);
                br.ReadUInt16();
                ushort languageId = ReadUInt16BE(br);
                ushort nameId = ReadUInt16BE(br);
                ushort length = ReadUInt16BE(br);
                ushort offset = ReadUInt16BE(br);

                if (nameId != 1 && nameId != 16) continue;
                long saved = fs.Position;
                fs.Position = storageStart + offset;
                byte[] bytes = br.ReadBytes(length);
                fs.Position = saved;

                string decoded = (platformId == 3 || platformId == 0)
                    ? Encoding.BigEndianUnicode.GetString(bytes)
                    : Encoding.ASCII.GetString(bytes);

                if (string.IsNullOrWhiteSpace(decoded)) continue;
                if (platformId == 3 && languageId == 0x0409)
                    return decoded.Trim();
                fallback ??= decoded.Trim();
            }
            return fallback;
        }

        private static Shader? GetTmpFontShader(TMP_FontAsset? font)
        {
            if (font == null) return null;
            var t = font.GetType();
            var prop = t.GetProperty("material", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
            if (prop != null && prop.GetValue(font, null) is Material pm)
                return pm.shader;
            var field = t.GetField("material", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
            if (field != null && field.GetValue(font) is Material fm)
                return fm.shader;
            return null;
        }

        private static void SetField(object target, string fieldName, object value)
        {
            var f = target.GetType().GetField(fieldName, BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
            f?.SetValue(target, value);
        }

        private static ushort ReadUInt16BE(BinaryReader br) =>
            (ushort)((br.ReadByte() << 8) | br.ReadByte());

        private static uint ReadUInt32BE(BinaryReader br) =>
            ((uint)br.ReadByte() << 24) | ((uint)br.ReadByte() << 16) | ((uint)br.ReadByte() << 8) | br.ReadByte();
    }
}

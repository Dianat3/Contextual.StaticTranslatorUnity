using System.Runtime.InteropServices;

namespace StaticTranslatorLoader
{
    internal static class HotkeyHelper
    {
        private const int VK_F6 = 0x75;
        private const int VK_F7 = 0x76;
        private const int VK_F8 = 0x77;
        private static bool _f6WasDown;
        private static bool _f7WasDown;
        private static bool _f8WasDown;

        [DllImport("user32.dll")]
        private static extern short GetAsyncKeyState(int vKey);

        /// <summary>
        /// Devuelve true exactamente en el frame en que se pulsa F6 (flanco de subida).
        /// Funciona tanto con Input Legacy como con el nuevo Input System de Unity.
        /// </summary>
        public static bool WasF6Pressed()
        {
            bool down = (GetAsyncKeyState(VK_F6) & 0x8000) != 0;
            bool pressed = down && !_f6WasDown;
            _f6WasDown = down;
            return pressed;
        }

        /// <summary>
        /// Devuelve true exactamente en el frame en que se pulsa F7 (flanco de subida)
        /// para recargar traducciones en caliente desde el CSV.
        /// </summary>
        public static bool WasF7Pressed()
        {
            bool down = (GetAsyncKeyState(VK_F7) & 0x8000) != 0;
            bool pressed = down && !_f7WasDown;
            _f7WasDown = down;
            return pressed;
        }

        /// <summary>
        /// Devuelve true exactamente en el frame en que se pulsa F8 (flanco de subida)
        /// para abrir/cerrar el editor de traducciones en vivo.
        /// </summary>
        public static bool WasF8Pressed()
        {
            bool down = (GetAsyncKeyState(VK_F8) & 0x8000) != 0;
            bool pressed = down && !_f8WasDown;
            _f8WasDown = down;
            return pressed;
        }
    }
}

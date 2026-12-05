using System.Runtime.InteropServices;

namespace StaticTranslatorLoader
{
    internal static class HotkeyHelper
    {
        private const int VK_F6 = 0x75;
        private static bool _f6WasDown;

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
    }
}

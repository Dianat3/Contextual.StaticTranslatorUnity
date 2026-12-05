"""
backend/typetree.py — Soporte para builds con stripped typetrees (Mono y IL2CPP).

Cuando Unity compila con "Strip Type Trees", los MonoBehaviours no incluyen
información de layout en los assets. Este módulo:

1. Construye un mapa MonoScript: path_id → (assembly, fullname, classname)
   leyendo los objetos MonoScript nativos (que SÍ tienen typetree siempre).

2. Inicializa un TypeTreeGenerator cargando las DLLs de Managed/ (Mono)
   o las DLL dummy generadas por Cpp2IL (IL2CPP).

3. Expone read_monobehaviour() que para un ObjectReader:
   a. Lee los 20 primeros bytes para extraer el path_id del m_Script.
   b. Busca el classname en el mapa.
   c. Genera el typetree desde el generator.
   d. Llama a read_typetree() con ese typetree.
   Devuelve (classname, dict_de_campos) o (None, None) si falla.

NOTA: el offset del pathID de m_Script en el raw binary:
  - [0..11]  : m_GameObject PPtr (fileID 4B + pathID 8B)
  - [12..15] : m_Enabled (1B) + padding (3B)
  - [16..19] : m_Script fileID (4B)
  - [20..27] : m_Script pathID (8B, signed int64 little-endian)
Esto es válido para Unity 2019+ (serializeFileVersion >= 14, 8-byte pathIDs).
Para versiones anteriores el pathID sería 4 bytes en offset 16.
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path
from typing import Iterator

try:
    import UnityPy
    from UnityPy.helpers.TypeTreeHelper import read_typetree as _read_typetree
    from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator
    _HAVE_TTG = True
except ImportError:
    _HAVE_TTG = False
    TypeTreeGenerator = None


class StrippedTypetreeReader:
    """
    Lector de MonoBehaviours con typetrees eliminados del build.

    Uso:
        reader = StrippedTypetreeReader(unity_version)
        reader.load_dlls(managed_dir)          # Mono
        reader.scan_monoscripts(game_data_dir) # poblar mapa m_Script
        data, classname = reader.read(obj)     # leer un MonoBehaviour
    """

    def __init__(self, unity_version: str):
        self.unity_version = unity_version
        self._monoscript: dict[int, tuple[str, str, str]] = {}
        # (path_id) → (assembly_name, full_classname, short_classname)
        self._generator: "TypeTreeGenerator | None" = None
        self._dlls_loaded = False
        self._failed_nodes: set[tuple[str, str]] = set()
        self._nodes_cache: dict[tuple[str, str], object] = {}

    # ------------------------------------------------------------------
    # Inicialización
    # ------------------------------------------------------------------

    def load_dlls(self, dll_dir: str | Path) -> None:
        """Carga las DLLs de Managed/ en el TypeTreeGenerator."""
        if not _HAVE_TTG:
            raise ImportError(
                "TypeTreeGeneratorAPI no está instalado. "
                "Instálalo con: pip install TypeTreeGeneratorAPI"
            )
        if self._generator is None:
            self._generator = TypeTreeGenerator(self.unity_version)
        self._generator.load_local_dll_folder(str(dll_dir))
        self._dlls_loaded = True
        print(f"  [typetree] DLLs cargadas desde {dll_dir}", file=sys.stderr)

    def load_il2cpp(self, game_assembly: Path, global_metadata: Path) -> None:
        """Carga GameAssembly.dll + global-metadata.dat para IL2CPP."""
        if not _HAVE_TTG:
            raise ImportError("TypeTreeGeneratorAPI no está instalado.")
        if self._generator is None:
            self._generator = TypeTreeGenerator(self.unity_version)
        with open(game_assembly, 'rb') as f:
            ga = f.read()
        with open(global_metadata, 'rb') as f:
            gm = f.read()
        self._generator.load_il2cpp(ga, gm)
        self._dlls_loaded = True
        print(f"  [typetree] IL2CPP cargado", file=sys.stderr)

    def scan_monoscripts(self, game_data_dir: str | Path) -> int:
        """
        Recorre todos los assets del juego buscando objetos MonoScript
        (tipo nativo, siempre tiene typetree) y construye el mapa
        path_id → (assembly, fullname, classname).

        Devuelve el número de MonoScripts encontrados.
        """
        game_data_dir = Path(game_data_dir)
        skip = {'.dll', '.resS', '.resource'}

        for fpath in sorted(game_data_dir.rglob('*')):
            if not fpath.is_file() or fpath.suffix.lower() in skip:
                continue
            try:
                env = UnityPy.load(str(fpath))
                for obj in env.objects:
                    if obj.type.name != 'MonoScript':
                        continue
                    try:
                        data = obj.read_typetree()
                        cn   = data.get('m_ClassName', '')
                        ns   = data.get('m_Namespace', '')
                        asm  = data.get('m_AssemblyName', '')
                        full = f"{ns}.{cn}" if ns else cn
                        self._monoscript[obj.path_id] = (asm, full, cn)
                    except Exception:
                        pass
            except Exception:
                pass

        count = len(self._monoscript)
        print(f"  [typetree] MonoScripts mapeados: {count}", file=sys.stderr)
        return count

    # ------------------------------------------------------------------
    # Lectura
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_script_pathid(raw: bytes, use_8byte_pathid: bool = True) -> int | None:
        """
        Extrae el pathID del campo m_Script del raw binary del MonoBehaviour.

        Layout (Unity 2019+, 8-byte pathIDs):
          [0..11]  m_GameObject: fileID(4) + pathID(8)
          [12..15] m_Enabled(1) + padding(3)
          [16..19] m_Script fileID (4 bytes)
          [20..27] m_Script pathID (8 bytes, little-endian int64)
        """
        if use_8byte_pathid:
            if len(raw) < 28:
                return None
            return struct.unpack_from('<q', raw, 20)[0]
        else:
            # Unity < 2019 (4-byte pathIDs)
            if len(raw) < 20:
                return None
            return struct.unpack_from('<i', raw, 16)[0]

    def get_classname(self, obj) -> tuple[str, str, str] | None:
        """
        Dado un ObjectReader de MonoBehaviour, devuelve
        (assembly, fullname, classname) o None si no se puede resolver.
        """
        try:
            raw = bytes(obj.get_raw_data())
            path_id = self._extract_script_pathid(raw)
            if path_id is None:
                return None
            return self._monoscript.get(path_id)
        except Exception:
            return None

    def read(self, obj) -> tuple[str | None, dict | None]:
        """
        Lee un objeto MonoBehaviour completo usando el typetree generado.

        Returns
        -------
        (classname, fields_dict) o (None, None) si falla.
        """
        if not self._dlls_loaded or self._generator is None:
            return None, None

        info = self.get_classname(obj)
        if info is None:
            return None, None
        asm, fullname, classname = info

        key = (asm or 'Assembly-CSharp', fullname)
        if key in self._failed_nodes:
            return classname, None

        node = self._nodes_cache.get(key)
        if node is None:
            try:
                node = self._generator.get_nodes_up(*key)
            except Exception:
                self._failed_nodes.add(key)
                return classname, None
            if not node:
                self._failed_nodes.add(key)
                return classname, None
            self._nodes_cache[key] = node

        try:
            obj.reset()
            reader = obj.reader
            reader.Position = obj.byte_start
            data = _read_typetree(
                node, reader,
                as_dict=True,
                byte_size=obj.byte_size,
                check_read=False,
                assetsfile=obj.assets_file,
            )
            return classname, data
        except Exception as e:
            print(f"  [typetree] read_typetree({classname}): {e}", file=sys.stderr)
            return classname, None

    # ------------------------------------------------------------------
    # Iterador de MonoBehaviours de texto
    # ------------------------------------------------------------------

    def iter_text_objects(self, env, asset_path: str, text_classes: set[str]):
        """
        Itera sobre los MonoBehaviours del entorno que pertenecen a
        una de las clases de texto indicadas.

        Yields (classname, data_dict, asset_path)
        """
        for obj in env.objects:
            if obj.type.name != 'MonoBehaviour':
                continue
            info = self.get_classname(obj)
            if not info:
                continue
            _, _, classname = info
            if classname not in text_classes:
                continue
            classname_full, data = self.read(obj)
            if data is not None:
                yield classname, data, asset_path

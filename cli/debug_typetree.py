"""debug_ttgen2.py — versión correcta usando obj.reader y generate_monobehaviour_node"""
import struct, sys
import UnityPy
from pathlib import Path
from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator
from UnityPy.helpers.TypeTreeHelper import read_typetree

game_root = Path(r'd:\proyectos\StaticTraslatorUnity\Juego')
game_data = game_root / 'Game_Data'
managed   = game_data / 'Managed'

# 1. Versión Unity
env0 = UnityPy.load(str(game_data / 'level1'))
unity_version = None
for key in env0.files:
    uv = getattr(env0.files[key], 'unity_version', None)
    if uv:
        unity_version = uv
        break
print(f"Unity: {unity_version}")

# 2. TypeTreeGenerator con todas las DLLs
gen = TypeTreeGenerator(unity_version)
gen.load_local_dll_folder(str(managed))
print("DLLs OK")

# 3. Mapa MonoScript → (assembly, fullname)
monoscript_by_pathid = {}   # path_id (int) → (asm, fullname, classname)
for fpath in sorted(game_data.rglob('*')):
    if not fpath.is_file() or fpath.suffix in {'.dll','.resS','.resource'}:
        continue
    try:
        env = UnityPy.load(str(fpath))
        for obj in env.objects:
            if obj.type.name != 'MonoScript':
                continue
            try:
                data = obj.read_typetree()
                cn  = data.get('m_ClassName','')
                ns  = data.get('m_Namespace','')
                asm = data.get('m_AssemblyName','')
                full = f"{ns}.{cn}" if ns else cn
                monoscript_by_pathid[obj.path_id] = (asm, full, cn)
            except Exception:
                pass
    except Exception:
        pass
print(f"MonoScripts: {len(monoscript_by_pathid)}")

# 4. Leer todos los archivos del juego buscando TMP/UGUI/TextMesh
TEXT_CLASSES = {
    'TextMeshProUGUI', 'TextMeshPro',
    'Text',                     # UnityEngine.UI.Text
    'Dropdown', 'TMP_Dropdown',
}

texts_found = []
all_files = [f for f in game_data.rglob('*')
             if f.is_file() and f.suffix not in {'.dll','.resS','.resource'}]

for fpath in all_files:
    try:
        env = UnityPy.load(str(fpath))
        for obj in env.objects:
            if obj.type.name != 'MonoBehaviour':
                continue
            try:
                raw = bytes(obj.get_raw_data())
                if len(raw) < 28:
                    continue
                script_path_id = struct.unpack_from('<q', raw, 20)[0]
                info = monoscript_by_pathid.get(script_path_id)
                if not info:
                    continue
                asm, fullname, classname = info
                if classname not in TEXT_CLASSES:
                    continue

                # Generar typetree desde DLL
                try:
                    node = gen.get_nodes_up(asm or 'Assembly-CSharp', fullname)
                except Exception as e:
                    print(f"  get_nodes_up fallo {classname}: {e}")
                    continue

                # Leer con el reader del objeto + typetree generado
                obj.reset()      # volver al inicio del stream del objeto
                reader = obj.reader
                reader.Position = obj.byte_start

                try:
                    data = read_typetree(
                        node, reader,
                        as_dict=True,
                        byte_size=obj.byte_size,
                        check_read=False,
                        assetsfile=obj.assets_file
                    )
                except Exception as e:
                    print(f"  read_typetree {classname}: {e}")
                    continue

                # Extraer texto según el tipo
                text = None
                if classname in ('TextMeshProUGUI', 'TextMeshPro'):
                    text = data.get('m_text') or data.get('m_Text')
                elif classname == 'Text':
                    text = data.get('m_Text') or data.get('m_text')
                elif classname in ('Dropdown', 'TMP_Dropdown'):
                    opts = data.get('m_Options', [])
                    for opt in (opts if isinstance(opts, list) else []):
                        t = opt.get('m_Text') or opt.get('m_text','')
                        if t: texts_found.append((classname, t, str(fpath)))
                    continue

                if text:
                    texts_found.append((classname, text, str(fpath)))
                    print(f"  [{classname}] {text!r}")

            except Exception as e:
                pass
    except Exception:
        pass

print(f"\nTotal textos encontrados: {len(texts_found)}")
for cls, txt, fp in texts_found[:30]:
    print(f"  [{cls}] {txt!r}")

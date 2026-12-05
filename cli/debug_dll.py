"""
debug_dll.py — prueba cargar typetrees desde las DLLs de Managed/
y luego intentar leer MonoBehaviours.
"""
import UnityPy
import UnityPy.config

managed = r'd:\proyectos\StaticTraslatorUnity\Juego\Game_Data\Managed'
UnityPy.config.dll_search_path = managed
print(f"dll_search_path → {UnityPy.config.dll_search_path}")

path = r'd:\proyectos\StaticTraslatorUnity\Juego\Game_Data\level1'
env = UnityPy.load(path)

resolved = 0
failed = {}
class_names = {}

for obj in env.objects:
    if obj.type.name != 'MonoBehaviour':
        continue
    # Intentar read_typetree() (requiere DLLs)
    try:
        data = obj.read_typetree()
        # Intentar obtener m_Script
        script_ref = data.get('m_Script') or getattr(obj.read(), 'm_Script', None)
        # Si llegamos aquí, el typetree funcionó
        resolved += 1
        # Buscar cualquier campo de texto
        for key, val in data.items():
            if isinstance(val, str) and len(val) > 1:
                print(f"  campo texto [{key}]: {val[:80]!r}")
                break
    except Exception as e:
        err = f"{type(e).__name__}: {str(e)[:60]}"
        failed[err] = failed.get(err, 0) + 1

    # Intentar resolución de clase leyendo m_Script directamente
    try:
        raw = obj.read()
        script_ref = getattr(raw, 'm_Script', None)
        if script_ref:
            s = script_ref.read()
            cn = getattr(s, 'm_ClassName', None) or getattr(s, 'm_Name', None)
            if cn:
                class_names[cn] = class_names.get(cn, 0) + 1
    except Exception:
        pass

print(f"\nread_typetree() resueltos: {resolved}")
print(f"Fallos:")
for e, n in sorted(failed.items(), key=lambda x: -x[1]):
    print(f"  {n:4d}x  {e}")
print(f"\nClases encontradas: {dict(list(class_names.items())[:20])}")

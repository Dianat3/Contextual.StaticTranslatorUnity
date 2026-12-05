"""
debug_level.py — inspecciona los MonoBehaviours de un archivo de nivel
para entender por qué no se resuelve m_Script.
"""
import sys
import UnityPy

path = r'd:\proyectos\StaticTraslatorUnity\Juego\Game_Data\level1'
env = UnityPy.load(path)

mono_count = 0
resolved = 0
failed_reason = {}

for obj in env.objects:
    if obj.type.name != 'MonoBehaviour':
        continue
    mono_count += 1
    try:
        data = obj.read()
        script_ref = getattr(data, 'm_Script', None)
        if script_ref is None:
            failed_reason['no_m_Script'] = failed_reason.get('no_m_Script', 0) + 1
            continue
        # Mostrar los 5 primeros para debug
        if mono_count <= 5:
            print(f"\n--- MonoBehaviour #{mono_count} ---")
            print(f"  script_ref: {script_ref!r}")
            print(f"  type(script_ref): {type(script_ref)}")
        try:
            s = script_ref.read()
            attrs = [a for a in dir(s) if not a.startswith('_')]
            class_name = getattr(s, 'm_ClassName', None) or getattr(s, 'm_Name', None)
            if mono_count <= 5:
                print(f"  attrs disponibles: {attrs[:15]}")
                print(f"  m_ClassName: {getattr(s, 'm_ClassName', 'N/A')}")
                print(f"  m_Name: {getattr(s, 'm_Name', 'N/A')}")
            if class_name:
                resolved += 1
            else:
                failed_reason['no_class_name'] = failed_reason.get('no_class_name', 0) + 1
        except Exception as e:
            err = type(e).__name__
            failed_reason[err] = failed_reason.get(err, 0) + 1
            if mono_count <= 5:
                print(f"  script_ref.read() ERROR: {e}")
    except Exception as e:
        err = type(e).__name__
        failed_reason[f'read_error_{err}'] = failed_reason.get(f'read_error_{err}', 0) + 1

print(f"\n=== RESUMEN level1 ===")
print(f"MonoBehaviours totales : {mono_count}")
print(f"Con clase resuelta     : {resolved}")
print(f"Sin clase              : {mono_count - resolved}")
print(f"Razones de fallo       : {failed_reason}")

# Ver qué tipos de objeto hay además de MonoBehaviour
print("\n=== TIPOS en level1 ===")
from collections import Counter
types = Counter(obj.type.name for obj in env.objects)
for t, n in types.most_common(20):
    print(f"  {t:40s} {n:>5}")

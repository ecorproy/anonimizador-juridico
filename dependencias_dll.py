"""Lista las DLL de una carpeta que un .exe necesita, siguiendo sus importaciones (usa objdump de mingw)."""
import os
import re
import subprocess
import sys

carpeta, exe = sys.argv[1], sys.argv[2]
presentes = {f.lower(): f for f in os.listdir(carpeta)}
necesarias, pendientes = set(), [exe]
while pendientes:
    salida = subprocess.run(["x86_64-w64-mingw32-objdump", "-p", os.path.join(carpeta, pendientes.pop())],
                            capture_output=True, text=True, check=True).stdout
    for nombre in re.findall(r"DLL Name: (\S+)", salida):
        clave = nombre.lower()
        if clave in presentes and clave not in necesarias:
            necesarias.add(clave)
            pendientes.append(presentes[clave])
print("\n".join(sorted(presentes[k] for k in necesarias)))

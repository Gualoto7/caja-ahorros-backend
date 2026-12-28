"""Cobertura por métodos a partir de Coverage.py.

Uso, después de «coverage run»:
    coverage json
    python scripts/cobertura_metodos.py

Un método cuenta como cubierto si las pruebas ejecutaron al menos una línea de
su cuerpo, igual que en JaCoCo. Termina con error si no se llega al 60 %.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

MINIMO = 60


def contar(datos: dict) -> dict[str, list[int]]:
    """Devuelve {carpeta: [métodos cubiertos, métodos totales]}."""
    totales = defaultdict(lambda: [0, 0])
    for archivo, detalle in datos["files"].items():
        carpeta = Path(archivo.replace("\\", "/")).parent.as_posix()
        for nombre, metodo in detalle["functions"].items():
            if nombre and metodo["summary"]["num_statements"]:  # "" es el código fuera de métodos
                totales[carpeta][0] += metodo["summary"]["covered_lines"] > 0
                totales[carpeta][1] += 1
    return dict(totales)


def main() -> int:
    totales = contar(json.loads(Path("coverage.json").read_text(encoding="utf-8")))
    print(f"{'Capa':<20}{'Cubiertos':>10}{'Total':>8}{'Cobertura':>12}")
    for carpeta, (cubiertos, total) in sorted(totales.items()):
        print(f"{carpeta:<20}{cubiertos:>10}{total:>8}{cubiertos / total:>12.1%}")
    cubiertos, total = (sum(columna) for columna in zip(*totales.values()))
    print("-" * 50)
    print(f"{'Métodos':<20}{cubiertos:>10}{total:>8}{cubiertos / total:>12.1%}")
    return 0 if cubiertos * 100 >= MINIMO * total else 1


if __name__ == "__main__":
    sys.exit(main())

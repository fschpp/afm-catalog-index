#!/usr/bin/env python3
"""Valida altas (IX101–IX108 y la puerta). Sin argumentos: todas; `--cambiadas ORIGEN/main`: las que toca el PR.

Por defecto baja el Release y lo pasa por `validar --estricto` (lo mismo que hará la corrida del índice); `--sin-red` solo mira la carpeta.
Sale 1 si hay algún error; los avisos no frenan.
"""
import argparse
import sys
import tempfile

import _arranque as A
from _arranque import bot


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("carpetas", nargs="*", help="carpetas paquetes/<Autor>@<id> (por defecto, todas)")
    ap.add_argument("--cambiadas", default="", metavar="REF", help="solo las carpetas que cambiaron respecto de REF (p. ej. origin/main)")
    ap.add_argument("--sin-red", action="store_true", help="no consultar GitHub ni bajar el zip (solo IX101–IX103, IX107, IX108)")
    args = ap.parse_args(argv)
    carpetas = A.carpetas(args.carpetas, args.cambiadas)
    if not carpetas:
        print("No hay altas que validar.")
        return 0
    from afm import bloqueos as B
    import os
    try:
        bloqueados = B.leer_bloqueados(os.path.join(A.RAIZ, B.BLOCK_FILE))
    except B.BloqueosError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    malas = 0
    with tempfile.TemporaryDirectory(prefix="afm-alta-") as tmp:
        for c in carpetas:
            if args.sin_red:
                hs = bot.validar_alta(c)
            else:
                ad = bot.adoptar(c, A.cliente(), tmp, bloqueados=bloqueados)
                hs = ad.hallazgos
            for h in hs:
                print(h)
            nombre = c.rstrip("/").split("/")[-1]
            if bot.errores(hs):
                malas += 1
                print(f"FALLA: {nombre}")
            else:
                print(f"OK: {nombre}")
    return 1 if malas else 0


if __name__ == "__main__":
    sys.exit(main())

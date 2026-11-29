#!/usr/bin/env python3
"""La puerta de releases: baja el último Release de cada alta y lo pasa por `afm catalogo paquete validar --estricto`.

Se aplica a lo que el índice adopta **sin PR** (un Release nuevo del autor). Informa; la corrida del índice (`construir_indice --releases`) usa la misma
puerta y, si falla, conserva la última versión buena de esa entrada. Sale 1 si alguna entrada no pasa.
"""
import argparse
import os
import sys
import tempfile

import _arranque as A
from _arranque import bot


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("carpetas", nargs="*")
    args = ap.parse_args(argv)
    from afm import bloqueos as B
    try:
        bloqueados = B.leer_bloqueados(os.path.join(A.RAIZ, B.BLOCK_FILE))
    except B.BloqueosError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    malas = 0
    with tempfile.TemporaryDirectory(prefix="afm-puerta-") as tmp:
        for c in A.carpetas(args.carpetas):
            ad = bot.adoptar(c, A.cliente(), tmp, bloqueados=bloqueados)
            for h in ad.hallazgos:
                print(h)
            if ad.ok:
                print(f"OK: {ad.folder} {ad.entry['latest']['version']} (sha256 {ad.entry['latest']['zip']['sha256'][:12]}…)")
            else:
                malas += 1
                print(f"NO PASA: {ad.folder}")
    return 1 if malas else 0


if __name__ == "__main__":
    sys.exit(main())

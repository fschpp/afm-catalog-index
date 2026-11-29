#!/usr/bin/env python3
"""IX106: valida bloqueados.json y rechaza las altas cuyo `id` o autor estén bloqueados (el `sha256` lo mira la corrida del índice). Sale 1 si hay problemas."""
import argparse
import os
import sys

import _arranque as A
from _arranque import bot


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--archivo", default=os.path.join(A.RAIZ, "bloqueados.json"))
    args = ap.parse_args(argv)
    from afm import bloqueos as B
    try:
        bloqueados = B.leer_bloqueados(args.archivo)
    except B.BloqueosError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    entradas = []
    for c in bot.listar_altas(A.RAIZ):
        try:
            meta = bot.leer_meta(c)
        except (OSError, ValueError):
            continue                                   # validar_alta ya lo reporta
        entradas.append({"folder": os.path.basename(c), "id": meta.get("id"), "autor": meta.get("autor")})
    hs = B.comprobar_bloqueados(entradas, bloqueados, modo="listado")
    for h in hs:
        print(h)
    print(f"{len(bloqueados)} bloqueo(s); {len(entradas)} alta(s) revisadas.")
    return 1 if hs else 0


if __name__ == "__main__":
    sys.exit(main())

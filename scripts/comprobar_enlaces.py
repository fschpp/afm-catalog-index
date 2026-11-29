#!/usr/bin/env python3
"""IX105: el repo, el Release y el zip de cada alta resuelven (sin bajar el zip). Sale 1 si alguno no."""
import argparse
import sys

import _arranque as A
from _arranque import bot


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("carpetas", nargs="*")
    ap.add_argument("--cambiadas", default="", metavar="REF")
    args = ap.parse_args(argv)
    gh, malas = A.cliente(), 0
    for c in A.carpetas(args.carpetas, args.cambiadas):
        hs = bot.comprobar_enlace(c, gh)
        for h in hs:
            print(h)
        malas += bool(bot.errores(hs))
        print(("FALLA: " if hs else "OK: ") + c.rstrip("/").split("/")[-1])
    return 1 if malas else 0


if __name__ == "__main__":
    sys.exit(main())

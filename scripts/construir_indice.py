#!/usr/bin/env python3
"""Arma el sitio (`data/index.json`, fichas, portadas reencodadas, descripciones) en --salida.

Con `--releases` consulta GitHub (el modo del CI). Sin él no usa la red: solo reutiliza lo que ya estaba publicado (`--previo`/`--previo-url`).
Una entrada que falla conserva su última versión buena; si no se pudo consultar GitHub para ninguna, sale 1 y no se despliega.
"""
import argparse
import json
import os
import sys
import urllib.parse

import _arranque as A
from _arranque import bot


def _previo(args):
    """`(índice previo | None, función para traer archivos del sitio publicado | None)`."""
    from afm import remoto as R
    if args.previo:
        with open(args.previo, encoding="utf-8") as f:
            return json.load(f), None
    if not args.previo_url:
        return None, None
    base = args.previo_url.rstrip("/") + "/"
    host = (urllib.parse.urlsplit(base).hostname or "").lower()
    policy = R.Policy(hosts=(host,))

    def get(rel: str):
        try:
            with R._request(urllib.parse.urljoin(base, "data/" + rel.lstrip("/")), policy) as resp:
                return R._read_capped(resp, R.MAX_INDEX_BYTES, rel)
        except (OSError, R.RemoteError):
            return None

    raw = get("index.json")
    if raw is None:
        print("AVISO: no hay un índice publicado todavía (primera corrida): se construye sin versión previa.")
        return None, None
    try:
        return json.loads(raw.decode("utf-8")), get
    except ValueError:
        print("AVISO: el índice publicado no es JSON válido: se ignora.")
        return None, None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--releases", action="store_true", help="consultar los Releases de GitHub (necesita red; usa GITHUB_TOKEN si existe)")
    ap.add_argument("--salida", default=os.path.join(A.RAIZ, "_sitio"))
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--previo", metavar="index.json", help="índice anterior (archivo)")
    g.add_argument("--previo-url", metavar="URL", help="sitio ya publicado (base de Pages) del que traer el índice y las fichas anteriores")
    args = ap.parse_args(argv)
    previo, previo_get = _previo(args)
    try:
        index, adopciones, hs = bot.construir(A.RAIZ, A.cliente() if args.releases else None, args.salida, previo=previo,
                                              releases=args.releases, previo_get=previo_get)
    except bot.BotError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:                          # un bloqueados.json inválido, etc.: la corrida entera falla
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    for h in hs:
        print(h)
    listadas = {e["folder"] for e in index["paquetes"]}
    print(f"Índice: {index['cantidad']} paquete(s) → {os.path.join(args.salida, 'data', 'index.json')}")
    for ad in adopciones:
        if ad.folder not in listadas:
            print(f"  fuera del índice: {ad.folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

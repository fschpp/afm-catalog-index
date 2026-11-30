#!/usr/bin/env python3
"""Salud del índice (D31): repo, Release y zip de cada entrada responden; strikes; `inaccesible`; descargas con historial.

Llama a `afm catalogo salud chequear` sobre el `index.json` ya construido (`_sitio/data/index.json`) y lo reescribe con `update_check` y `descargas`
al día. El estado (strikes, máximo de descargas por tag, última versión buena) vive en `.salud/`, que el workflow guarda en la rama `salud`
(`main` está protegida y el bot no empuja ahí).

Un control **suma strikes solo con `--persistir`** (la corrida programada, cada 6 horas). Un push o una corrida manual re-miden sobre una **copia**
del estado y no lo guardan: sin esto, tres pushes seguidos ocultarían una entrada que lleva horas sana. Los códigos de `afm` 0 (todo responde) y 1
(hay strikes o inaccesibles: informativo, el índice igual se escribe) son éxito; 2 (archivo ilegible, tope de la API agotado) falla la corrida y no
se despliega.
"""
import argparse
import os
import shutil
import sys
import tempfile

import _arranque as A

UMBRAL = 4                      # D-13 [P]: cada 6 h ⇒ ≈ un día antes de ocultar una entrada


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--indice", default=os.path.join(A.RAIZ, "_sitio", "data", "index.json"))
    ap.add_argument("--estado", default=os.path.join(A.RAIZ, ".salud"), metavar="DIR", help="carpeta con estado.json y descargas.json")
    ap.add_argument("--persistir", action="store_true", help="guardar strikes e historial (la corrida programada); sin esto se trabaja sobre una copia")
    ap.add_argument("--umbral", type=int, default=UMBRAL)
    args = ap.parse_args(argv)

    from afm.cli import main as afm_main

    with tempfile.TemporaryDirectory(prefix="afm-salud-") as tmp:
        carpeta = args.estado
        if not args.persistir:
            carpeta = os.path.join(tmp, "salud")
            if os.path.isdir(args.estado):
                shutil.copytree(args.estado, carpeta)
        rc = afm_main(["catalogo", "salud", "chequear", args.indice, "--salida", args.indice, "--umbral", str(args.umbral),
                       "--estado", os.path.join(carpeta, "estado.json"), "--historial", os.path.join(carpeta, "descargas.json")])
    return 0 if rc in (0, 1) else rc


if __name__ == "__main__":
    sys.exit(main())

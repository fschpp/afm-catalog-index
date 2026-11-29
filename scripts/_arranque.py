"""Lo común de los scripts: ruta de importación, raíz del repo y cliente de GitHub."""
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)

import bot  # noqa: E402


def cliente() -> "bot.Github":
    return bot.Github(os.environ.get("GITHUB_TOKEN", ""))


def carpetas(args_carpetas, cambiadas_desde: str = "") -> list:
    """Las carpetas pedidas, o las que cambió el PR respecto de `cambiadas_desde`, o todas."""
    if args_carpetas:
        return [os.path.abspath(c) for c in args_carpetas]
    todas = bot.listar_altas(RAIZ)
    if not cambiadas_desde:
        return todas
    import subprocess
    out = subprocess.run(["git", "diff", "--name-only", f"{cambiadas_desde}...HEAD", "--", "paquetes/"], cwd=RAIZ, check=True, capture_output=True, text=True).stdout
    names = {line.split("/")[1] for line in out.splitlines() if line.startswith("paquetes/") and line.count("/") >= 2}
    return [c for c in todas if os.path.basename(c) in names]

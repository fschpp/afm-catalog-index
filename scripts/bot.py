"""Lógica del bot del índice (plan de catálogos en línea, D12). La reutilizan los cinco scripts y las pruebas.

Todo el contenido técnico (esquemas, validación estricta, fichas, entrada del índice, bloqueos) viene de `afm`: este repo no repite reglas.
Solo el bot usa la API de GitHub; la app lee archivos estáticos de Pages (§5.5). Cada función que toca la red recibe el cliente
(`Github`) para poder probarse con uno falso: ninguna prueba sale a internet.

Códigos (§6): IX101 esquema o `descripcion.md` · IX102 nombre de carpeta · IX103 archivos de más · IX104 deriva · IX105 repo, Release o zip
que no resuelven · IX106 bloqueado · IX107 portada · IX108 `fuente`. Además `PUERTA`: la validación estricta del Release.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import tempfile
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from afm import bloqueos as B
from afm import indice as IX
from afm import paquete as Q
from afm import remoto as R
from afm.catalog import CatalogError
from afm.validar import validate_package
from afm.ziplector import ZipError

H = B.Hallazgo
ALTA_FILES = {"meta.json", "descripcion.md", "portada.png", "portada.jpg"}
PORTADA_MAX_BYTES = 2 * 1024 * 1024               # IX107
PORTADA_MAX_PX = 4096                             # IX107: por lado
PORTADA_SALIDA = (640, 360)                       # miniatura que se publica (cabe en este recuadro; sin metadatos)
ZIP_MAX_BYTES = 100 * 1024 * 1024                 # decisión del cliente (D00): 100 MB comprimido
VERSIONES_MAX = 20                                # las que quedan en `versiones`
API = "https://api.github.com"
_FOLDER = re.compile(r"^([A-Za-z0-9][A-Za-z0-9_.-]*)@([a-z0-9]+(?:-[a-z0-9]+)*)$")


class BotError(CatalogError):
    """Falla de la corrida entera (no de una entrada): no se despliega."""


def hallazgos_texto(hs) -> str:
    return "\n".join(str(h) for h in hs)


def errores(hs) -> list:
    return [h for h in hs if h.severidad == "error"]


# ---------------------------------------------------------------------------------------------------------------- altas

def listar_altas(raiz: str) -> list[str]:
    """Carpetas de `paquetes/` (rutas absolutas, en orden). Lo que no es carpeta (`.gitkeep`) se ignora."""
    base = os.path.join(raiz, "paquetes")
    if not os.path.isdir(base):
        return []
    return [os.path.join(base, n) for n in sorted(os.listdir(base)) if os.path.isdir(os.path.join(base, n))]


def leer_meta(carpeta: str) -> dict:
    with open(os.path.join(carpeta, "meta.json"), encoding="utf-8") as f:
        d = json.load(f)
    if not isinstance(d, dict):
        raise ValueError("meta.json tiene que ser un objeto JSON")
    return d


def validar_alta(carpeta: str) -> list:
    """IX101, IX102, IX103, IX107 y IX108 sobre una carpeta `paquetes/<Autor>@<id>/`. No usa la red."""
    folder = os.path.basename(os.path.normpath(carpeta))
    out: list = []

    def err(code, msg):
        out.append(H(code, "error", folder, msg))

    names = sorted(os.listdir(carpeta))
    for n in names:
        if os.path.isdir(os.path.join(carpeta, n)):
            err("IX103", f"«{n}» es una subcarpeta: la carpeta del alta no puede tener nada más que meta.json, descripcion.md y portada")
        elif n not in ALTA_FILES:
            err("IX103", f"«{n}» no es meta.json, descripcion.md ni portada.png/.jpg: sacalo de la carpeta")
    if sum(1 for n in names if n.startswith("portada")) > 1:
        err("IX103", "hay dos portadas (portada.png y portada.jpg): dejá una")

    meta = None
    try:
        meta = leer_meta(carpeta)
    except FileNotFoundError:
        err("IX101", "falta meta.json (lo genera `afm catalogo paquete enviar`)")
    except (OSError, ValueError) as exc:
        err("IX101", f"meta.json no es JSON válido: {exc}")
    desc = os.path.join(carpeta, "descripcion.md")
    if not os.path.isfile(desc):
        err("IX101", "falta descripcion.md")
    elif not open(desc, encoding="utf-8", errors="replace").read().strip():
        err("IX101", "descripcion.md está vacío")

    if meta is not None:
        try:
            import jsonschema
            for e in sorted(jsonschema.Draft202012Validator(IX.schema("meta")).iter_errors(meta), key=lambda e: list(e.path)):
                err("IX101", f"meta.json: {'/'.join(str(x) for x in e.path) or '(raíz)'}: {e.message}")
        except ImportError:
            raise BotError("falta `jsonschema` (pip install jsonschema): sin él no se puede validar meta.json") from None
        m = _FOLDER.match(folder)
        autor, pid = str(meta.get("autor", "")), str(meta.get("id", ""))
        if not m or m.group(1) != autor or m.group(2) != pid:
            err("IX102", f"la carpeta se llama «{folder}» y meta.json dice «{autor}@{pid}»: tienen que coincidir")
        gh = meta.get("github")
        if isinstance(gh, str) and "/" in gh and gh.split("/")[0].lower() != autor.lower():
            err("IX102", f"el autor «{autor}» no es el dueño de github «{gh}»")
        fuente = meta.get("fuente")
        if isinstance(fuente, dict):
            if not fuente.get("sha256"):
                err("IX108", "fuente sin sha256: va en la alta")
            try:
                R.Policy(hosts=()).check(str(fuente.get("url", "")))
            except R.RemoteError as exc:
                err("IX108", str(exc))
        elif not gh:
            err("IX101", "meta.json necesita `github` (seguimiento de Releases) o `fuente` (url + sha256)")

    for n in ("portada.png", "portada.jpg"):
        p = os.path.join(carpeta, n)
        if not os.path.isfile(p):
            continue
        if os.path.getsize(p) > PORTADA_MAX_BYTES:
            err("IX107", f"{n} pesa {os.path.getsize(p) / 1e6:.1f} MB y el tope es {PORTADA_MAX_BYTES // (1024 * 1024)} MB")
            continue
        try:
            from PIL import Image
            with Image.open(p) as im:
                w, h = im.size
            if max(w, h) > PORTADA_MAX_PX:
                err("IX107", f"{n} mide {w}×{h} y el tope es {PORTADA_MAX_PX} px por lado")
        except Exception as exc:                     # imagen ilegible
            err("IX107", f"{n} no es una imagen legible: {exc}")
    return out


# ---------------------------------------------------------------------------------------------------------------- GitHub

class Github:
    """Cliente mínimo. `get_json` y `download` se pueden reemplazar (pruebas). El token solo viaja a `api.github.com`, nunca a una descarga."""

    def __init__(self, token: str = "", *, get_json=None, download=None):
        self.token = token
        self._get_json = get_json or self._real_get_json
        self._download = download or self._real_download

    def _real_get_json(self, url: str):
        if not url.startswith(API + "/"):
            raise R.HostNotAllowed(f"«{url}» no es de la API de GitHub")
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "afm-catalog-index-bot"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(R._read_capped(resp, 16 * 1024 * 1024, "la respuesta de la API").decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise R.RemoteError(f"GitHub respondió HTTP {exc.code} en {url.replace(API, '')}") from None
        except (OSError, ValueError) as exc:
            raise R.NetworkError(f"no se pudo consultar GitHub: {exc}") from None

    @staticmethod
    def _real_download(url: str, dest: str, cap: int) -> None:
        try:
            resp = R._request(url, R.Policy(hosts=()))
            with resp:
                data = R._read_capped(resp, cap, "el zip")
        except OSError as exc:
            raise R.NetworkError(f"no se pudo bajar «{url}»: {exc}") from None
        with open(dest, "wb") as f:
            f.write(data)

    def releases(self, repo: str, *, paginas: int = 5) -> list:
        """Los Releases del repo (los más nuevos primero, como los da la API), hasta `paginas` de 100."""
        out: list = []
        for page in range(1, paginas + 1):
            got = self._get_json(f"{API}/repos/{repo}/releases?per_page=100&page={page}")
            if not isinstance(got, list):
                raise R.RemoteError(f"la API devolvió algo que no es una lista de Releases para {repo}")
            out.extend(r for r in got if isinstance(r, dict))
            if len(got) < 100:
                break
        return out

    def download(self, url: str, dest: str, cap: int = ZIP_MAX_BYTES) -> None:
        self._download(url, dest, cap)


def pick_release(releases, pid: str, *, fijo: str = ""):
    """`(release, asset)` que el índice adopta, o `None`. Ignora borradores; el prerelease no es `latest` salvo que se siga por `release_fijo`.
    Del Release elige `<id>-<version>.zip` y, si no está, cualquier `.zip` (IX105)."""
    def tag_version(r):
        return str(r.get("tag_name", "")).lstrip("vV")

    cands = [r for r in releases if not r.get("draft")]
    if fijo:
        cands = [r for r in cands if r.get("tag_name") == fijo]
    else:
        cands = [r for r in cands if not r.get("prerelease")]
    cands.sort(key=lambda r: str(r.get("published_at") or r.get("created_at") or ""), reverse=True)
    for r in cands:
        zips = [a for a in (r.get("assets") or []) if isinstance(a, dict) and str(a.get("name", "")).lower().endswith(".zip") and a.get("browser_download_url")]
        if not zips:
            continue
        exact = [a for a in zips if a["name"] == f"{pid}-{tag_version(r)}.zip"]
        named = [a for a in zips if a["name"].startswith(f"{pid}-")]
        return r, (exact or named or zips)[0]
    return None


def descargas_zips(releases) -> int | None:
    """Suma de las descargas de los assets `.zip` de todos los Releases vistos; `None` (no 0) si ninguno trae contador (§5.5). El historial es de D31."""
    vals = [a["download_count"] for r in releases for a in (r.get("assets") or [])
            if isinstance(a, dict) and str(a.get("name", "")).lower().endswith(".zip") and isinstance(a.get("download_count"), int)]
    return sum(vals) if vals else None


def comprobar_enlace(carpeta: str, gh: Github) -> list:
    """IX105 sin bajar el zip: el repo y su Release resuelven y hay un `.zip` instalable (o, con `fuente`, que el host esté permitido)."""
    folder = os.path.basename(os.path.normpath(carpeta))
    try:
        meta = leer_meta(carpeta)
    except (OSError, ValueError):
        return [H("IX101", "error", folder, "meta.json ilegible: no se puede comprobar el enlace")]
    if isinstance(meta.get("fuente"), dict):
        try:
            R.Policy(hosts=()).check(str(meta["fuente"].get("url", "")))
        except R.RemoteError as exc:
            return [H("IX108", "error", folder, str(exc))]
        return []
    try:
        rels = gh.releases(str(meta.get("github", "")))
    except R.RemoteError as exc:
        return [H("IX105", "error", folder, f"no se pudo consultar {meta.get('github')}: {exc}")]
    if pick_release(rels, str(meta.get("id", "")), fijo=meta.get("release_fijo", "") if meta.get("seguimiento") == "fijo" else "") is None:
        return [H("IX105", "error", folder, f"{meta.get('github')} no tiene un Release con un .zip instalable (se buscó {meta.get('id')}-<versión>.zip)")]
    return []


# ---------------------------------------------------------------------------------------------------------------- adopción

@dataclass
class Adopcion:
    folder: str
    entry: dict | None = None
    fichas: str = ""
    hallazgos: list = field(default_factory=list)
    zip_path: str = ""

    @property
    def ok(self) -> bool:
        return self.entry is not None and not errores(self.hallazgos)


def _deriva(meta: dict, pkg: Q.Paquete, folder: str) -> list:
    """IX104: `meta.json` contra el `paquete.json` del Release. Aviso, salvo `licencia`, `origen` y `linea` (error)."""
    try:
        ref = IX.meta_from_paquete(pkg, autor=str(meta.get("autor", "")), seguimiento=meta.get("seguimiento", "ultimo"), release_fijo=meta.get("release_fijo", ""))
    except IX.IndiceError:
        ref = {}
    out = []
    for k, v in ref.items():
        if k in ("version", "github") or k not in meta:
            continue
        if meta[k] != v:
            sev = "error" if k in ("licencia", "origen", "linea") else "aviso"
            out.append(H("IX104", sev, folder, f"meta.json dice {k} = {json.dumps(meta[k], ensure_ascii=False)} y el Release trae {json.dumps(v, ensure_ascii=False)}"))
    return out


def adoptar(carpeta: str, gh: Github, trabajo: str, *, bloqueados=(), previo: dict | None = None) -> Adopcion:
    """Lee el alta, elige el Release, baja el zip, pasa la **puerta** (`validar --estricto`), calcula `sha256` y arma la entrada y sus fichas.

    Nunca lanza por culpa de una entrada: lo que falla queda en `hallazgos` y `entry` en `None` (el que llama decide si conserva la versión previa).
    Solo `BotError` (la corrida entera) y los errores de programación salen como excepción."""
    folder = os.path.basename(os.path.normpath(carpeta))
    res = Adopcion(folder)
    alta = validar_alta(carpeta)
    res.hallazgos += alta
    if errores(alta):
        return res
    meta = leer_meta(carpeta)
    pid = meta["id"]
    seguimiento = meta.get("seguimiento", "ultimo")
    release_fijo = meta.get("release_fijo", "")
    os.makedirs(trabajo, exist_ok=True)
    zip_path = os.path.join(trabajo, f"{folder}.zip")
    tag, prerelease, publicado, descargas, retiradas = "", False, "", None, list((previo or {}).get("retiradas") or [])

    try:
        if isinstance(meta.get("fuente"), dict):
            url, nombre = meta["fuente"]["url"], os.path.basename(urllib.parse.urlsplit(meta["fuente"]["url"]).path) or f"{pid}.zip"
            gh.download(url, zip_path)
            from afm.parts import sha256_file
            if sha256_file(zip_path) != meta["fuente"]["sha256"]:
                res.hallazgos.append(H("IX108", "error", folder, "el zip de `fuente` no coincide con el sha256 de la alta"))
                return res
        else:
            releases = gh.releases(meta["github"])
            picked = pick_release(releases, pid, fijo=release_fijo if seguimiento == "fijo" else "")
            if picked is None:
                res.hallazgos.append(H("IX105", "error", folder, f"{meta['github']} no tiene un Release con un .zip instalable (se buscó {pid}-<versión>.zip)"))
                return res
            rel, asset = picked
            url, nombre = asset["browser_download_url"], asset["name"]
            tag, prerelease, publicado = str(rel.get("tag_name", "")), bool(rel.get("prerelease")), str(rel.get("published_at") or "")
            descargas = descargas_zips(releases)
            gh.download(url, zip_path)
    except (R.RemoteError, OSError) as exc:
        res.hallazgos.append(H("IX105", "error", folder, f"no se pudo obtener el zip: {exc}"))
        return res
    res.zip_path = zip_path

    if os.path.getsize(zip_path) > ZIP_MAX_BYTES:
        res.hallazgos.append(H("PUERTA", "error", folder, f"el zip pesa {os.path.getsize(zip_path) / 1e6:.0f} MB y el tope es {ZIP_MAX_BYTES // (1024 * 1024)} MB"))
        return res
    try:
        val = validate_package(zip_path, estricto=True)
    except (CatalogError, ZipError) as exc:
        res.hallazgos.append(H("PUERTA", "error", folder, f"el zip no se puede leer: {exc}"))
        return res
    if not val.ok:
        for f in val.errors[:10]:
            res.hallazgos.append(H("PUERTA", "error", folder, str(f)))
        return res
    pkg = val.paquete
    if pkg.id != pid:
        res.hallazgos.append(H("IX104", "error", folder, f"el paquete del Release se llama «{pkg.id}» y la alta «{pid}»"))
        return res
    res.hallazgos += _deriva(meta, pkg, folder)
    if errores(res.hallazgos):
        return res

    folder_rel = f"paquetes/{folder}"
    portada = next((n for n in ("portada.png", "portada.jpg") if os.path.isfile(os.path.join(carpeta, n))), "")
    try:
        entry = IX.entry_from_zip(zip_path, url=url, autor=meta["autor"], tag=tag, prerelease=prerelease, publicado=publicado, zip_nombre=nombre,
                                  portada=f"{folder_rel}/portada.png" if portada else "", descripcion_url=f"{folder_rel}/descripcion.md",
                                  seguimiento=seguimiento, release_fijo=release_fijo, update_check="ok", descargas=None, retiradas=retiradas)
        res.fichas = IX.dump_json(IX.fichas_from_zip(zip_path))
    except (IX.IndiceError, ZipError) as exc:
        res.hallazgos.append(H("PUERTA", "error", folder, str(exc)))
        return res
    for k in ("nombre", "descripcion", "categorias", "etiquetas"):   # el listado lo decide la alta (cambiarlo es un PR), no el Release
        if k in meta:
            entry[k] = meta[k]
    entry["descargas"] = {"total": descargas, "reciente": None, "ventana_dias": 0, "as_of": ""} if descargas is not None else None
    if entry["descargas"] is not None:
        from datetime import datetime, timezone
        entry["descargas"]["as_of"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    entry["versiones"] = _versiones(previo, entry["latest"])
    bl = B.comprobar_bloqueados([entry], list(bloqueados), modo="alta")
    res.hallazgos += bl
    if errores(bl):
        return res
    res.entry = entry
    return res


def _versiones(previo: dict | None, latest: dict) -> list:
    """Las versiones anteriores que el índice ya conocía + la `latest` de antes si cambió; sin repetir, las más nuevas primero, hasta `VERSIONES_MAX`."""
    vistas, out = {latest["version"]}, []
    pool = []
    if previo:
        if isinstance(previo.get("latest"), dict):
            pool.append(previo["latest"])
        pool += [r for r in (previo.get("versiones") or []) if isinstance(r, dict)]
    for r in pool:
        v = r.get("version")
        if v and v not in vistas:
            vistas.add(v)
            out.append(r)
    return out[:VERSIONES_MAX]


# ---------------------------------------------------------------------------------------------------------------- sitio

PAGINA = """<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Índice de catálogos de Action Figure Maker</title></head>
<body style="font-family:system-ui,sans-serif;max-width:40rem;margin:3rem auto;padding:0 1rem">
<h1>Índice de catálogos de Action Figure Maker</h1>
<p>Esta página la lee la aplicación, no las personas: el listado está en <a href="data/index.json">data/index.json</a>.</p>
<p>Para proponer un paquete sin usar git: <a href="alta/">ayudante de alta</a>. El código y las reglas están en el <a href="https://github.com/fschpp/afm-catalog-index">repositorio del índice</a>.</p>
</body></html>
"""


def reencodar_portada(src: str, dst: str) -> None:
    """Miniatura PNG sin metadatos (EXIF, texto) dentro de `PORTADA_SALIDA`. Lo que el autor subió nunca se publica tal cual."""
    from PIL import Image
    with Image.open(src) as im:
        im = im.convert("RGBA" if "A" in im.getbands() else "RGB")      # convert() devuelve una copia: no arrastra los chunks de texto ni el perfil
        im.thumbnail(PORTADA_SALIDA)
        im.info.clear()
        im.save(dst, format="PNG", optimize=True)


def escribir_sitio(salida: str, index: dict, adopciones, altas_dir: str = "") -> None:
    """`salida/data/index.json`, `data/fichas/…`, `data/paquetes/<folder>/portada.png` y `descripcion.md`. Escribe en una carpeta nueva y la mueve al final."""
    data = os.path.join(salida, "data")
    os.makedirs(os.path.join(data, "fichas"), exist_ok=True)
    for ad in adopciones:
        if ad.entry is None:
            continue
        carpeta = os.path.join(altas_dir, ad.folder) if altas_dir else ""
        if ad.fichas:
            rel = (ad.entry["latest"].get("fichas") or f"fichas/{IX.ficha_name(ad.folder, ad.entry['latest']['version'])}")
            with open(os.path.join(data, *rel.split("/")), "w", encoding="utf-8", newline="\n") as f:
                f.write(ad.fichas)
        dest = os.path.join(data, "paquetes", ad.folder)
        os.makedirs(dest, exist_ok=True)
        if carpeta and os.path.isfile(os.path.join(carpeta, "descripcion.md")):
            shutil.copyfile(os.path.join(carpeta, "descripcion.md"), os.path.join(dest, "descripcion.md"))
        for n in ("portada.png", "portada.jpg"):
            if carpeta and os.path.isfile(os.path.join(carpeta, n)):
                reencodar_portada(os.path.join(carpeta, n), os.path.join(dest, "portada.png"))
    with open(os.path.join(data, "index.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(IX.dump_json(index))
    open(os.path.join(salida, ".nojekyll"), "w").close()
    sitio = os.path.join(os.path.dirname(altas_dir), "sitio") if altas_dir else ""
    if sitio and os.path.isdir(sitio):                          # D32: el ayudante de alta (HTML estático) se publica en /alta/
        shutil.copytree(sitio, os.path.join(salida, "alta"), dirs_exist_ok=True)
    with open(os.path.join(salida, "index.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(PAGINA)


def construir(raiz: str, gh: Github | None, salida: str, *, previo: dict | None = None, releases: bool = False,
              previo_get=None) -> tuple[dict, list, list]:
    """Arma el sitio. `releases=True` consulta GitHub; sin eso solo se reutilizan las entradas del `previo` (sin red).

    Una entrada que falla **conserva su última versión buena** (la del `previo`) con `update_check = "error: …"`; una alta nueva que falla no entra.
    Lo bloqueado se retira (IX106). `BotError` si no se pudo consultar GitHub para ninguna entrada: mejor no desplegar que desplegar un índice vacío.
    `previo_get(ruta_bajo_data) -> bytes | None` trae un archivo del sitio ya publicado (las fichas de lo que se conserva: Pages reemplaza todo en cada despliegue).
    Devuelve `(index, adopciones, hallazgos)`."""
    bloqueados = B.leer_bloqueados(os.path.join(raiz, B.BLOCK_FILE))
    prev = {e["folder"]: e for e in (previo or {}).get("paquetes", []) if isinstance(e, dict) and e.get("folder")}
    altas = listar_altas(raiz)
    adopciones, hallazgos, entradas = [], [], []
    red_caida = 0
    with tempfile.TemporaryDirectory(prefix="afm-indice-") as tmp:
        for carpeta in altas:
            folder = os.path.basename(carpeta)
            if releases:
                ad = adoptar(carpeta, gh, os.path.join(tmp, "zips"), bloqueados=bloqueados, previo=prev.get(folder))
            else:
                ad = Adopcion(folder, hallazgos=validar_alta(carpeta))
            adopciones.append(ad)
            hallazgos += ad.hallazgos
            if ad.ok:
                entradas.append(ad.entry)
                continue
            if any(h.codigo == "IX105" and "no se pudo" in h.mensaje for h in ad.hallazgos):
                red_caida += 1
            old = prev.get(folder)
            bloq = any(h.codigo == B.CODE for h in ad.hallazgos)
            if old is not None and not bloq and not [h for h in ad.hallazgos if h.codigo in ("IX101", "IX102", "IX103", "IX107", "IX108")]:
                keep = dict(old)
                keep["update_check"] = "error: " + "; ".join(h.mensaje for h in errores(ad.hallazgos))[:300] if ad.hallazgos else keep.get("update_check", "ok")
                ad.entry = keep                       # su última versión buena, con su ficha tal como estaba publicada
                fp = (old.get("latest") or {}).get("fichas")
                raw = previo_get(fp) if (fp and previo_get) else None
                ad.fichas = raw.decode("utf-8") if raw else ""
                if fp and not raw:
                    hallazgos.append(H("AVISO", "aviso", folder, f"no se pudo recuperar la ficha publicada «{fp}»: la compatibilidad antes de descargar no estará disponible hasta la próxima corrida buena"))
                entradas.append(keep)
        if releases and altas and red_caida == len(altas):
            raise BotError("no se pudo consultar GitHub para ninguna entrada: no se despliega (el índice publicado queda como estaba)")
        index = IX.build_index(entradas, bloqueados=B.a_json(bloqueados))
        index, retirados = B.retirar(index, bloqueados)
        hallazgos += retirados
        listadas = {e["folder"] for e in index["paquetes"]}
        for ad in adopciones:
            if ad.folder not in listadas:
                ad.entry = None
        escribir_sitio(salida, index, adopciones, os.path.join(raiz, "paquetes"))
    return index, adopciones, hallazgos

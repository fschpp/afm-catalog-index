"""D12 · el bot del índice, sin red: un GitHub falso y un paquete real mínimo (`tests/fixtures/paquete-ejemplo-1.0.0.zip`, generado con `afm`)."""
import io
import json
import os
import shutil
import zipfile

import pytest
from PIL import Image

import bot
from afm import bloqueos as B
from afm import indice as IX
from afm import paquete as Q
from afm import remoto as R

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
ZIP = os.path.join(FIX, "paquete-ejemplo-1.0.0.zip")
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = "ejemplo/paquete-ejemplo"


def sha(p):
    from afm.parts import sha256_file
    return sha256_file(p)


def zip_con_version(dst, version):
    """El mismo paquete con otra `version` en el manifiesto (el manifiesto no figura en `archivos`)."""
    with zipfile.ZipFile(ZIP) as zi, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zo:
        for info in zi.infolist():
            data = zi.read(info.filename)
            if info.filename == "paquete.json":
                d = json.loads(data)
                d["version"] = version
                data = json.dumps(d, indent=2, ensure_ascii=False).encode("utf-8")
            zo.writestr(info, data)


def release(tag, *, asset=None, prerelease=False, draft=False, fecha="2026-11-01T00:00:00Z", descargas=3):
    name = asset if asset is not None else f"paquete-ejemplo-{tag.lstrip('v')}.zip"
    assets = [{"name": name, "browser_download_url": f"https://github.com/{REPO}/releases/download/{tag}/{name}", "download_count": descargas}] if name else []
    return {"tag_name": tag, "prerelease": prerelease, "draft": draft, "published_at": fecha, "assets": assets}


class FakeGh(bot.Github):
    """`repos[repo]` = lista de Releases (o una excepción); `zips[url]` = ruta del zip que se "baja"."""

    def __init__(self, repos, zips):
        super().__init__("")
        self.repos, self.zips, self.bajados = repos, zips, []

    def releases(self, repo, **kw):
        got = self.repos.get(repo)
        if isinstance(got, Exception):
            raise got
        if got is None:
            raise R.RemoteError(f"GitHub respondió HTTP 404 en /repos/{repo}/releases")
        return got

    def download(self, url, dest, cap=bot.ZIP_MAX_BYTES):
        self.bajados.append(url)
        if url not in self.zips:
            raise R.NetworkError(f"no se pudo bajar «{url}»: HTTP 404")
        shutil.copyfile(self.zips[url], dest)


def url_de(tag):
    return f"https://github.com/{REPO}/releases/download/{tag}/paquete-ejemplo-{tag.lstrip('v')}.zip"


def meta_base(**cambios):
    pkg = Q.Paquete.load(os.path.join(FIX, "paquete.json"))
    m = IX.meta_from_paquete(pkg, autor="ejemplo")
    m.update(cambios)
    return m


def hacer_alta(raiz, meta=None, *, portada=True, folder="ejemplo@paquete-ejemplo", descripcion="# Paquete de ejemplo\n\nTexto largo.\n"):
    c = os.path.join(raiz, "paquetes", folder)
    os.makedirs(c, exist_ok=True)
    with open(os.path.join(c, "meta.json"), "w", encoding="utf-8") as f:
        f.write(IX.dump_json(meta or meta_base()))
    if descripcion is not None:
        with open(os.path.join(c, "descripcion.md"), "w", encoding="utf-8") as f:
            f.write(descripcion)
    if portada:
        from PIL.PngImagePlugin import PngInfo
        info = PngInfo()
        info.add_text("comentario", "no debe salir")
        Image.new("RGB", (1280, 720), (40, 90, 160)).save(os.path.join(c, "portada.png"), pnginfo=info)
    return c


@pytest.fixture
def raiz(tmp_path):
    r = tmp_path / "repo"
    (r / "paquetes").mkdir(parents=True)
    (r / "bloqueados.json").write_text("[]\n", encoding="utf-8")
    return str(r)


@pytest.fixture
def gh():
    return FakeGh({REPO: [release("v1.0.0")]}, {url_de("v1.0.0"): ZIP})


def codigos(hs):
    return sorted({h.codigo for h in hs if h.severidad == "error"})


# ---------------------------------------------------------------------------------------------------- validar_alta (IX101–IX103, IX107, IX108)

def test_una_alta_buena_no_tiene_hallazgos(raiz):
    assert bot.validar_alta(hacer_alta(raiz)) == []


def test_el_ejemplo_del_repo_es_una_alta_valida():
    assert bot.validar_alta(os.path.join(RAIZ, "ejemplos", "TuNombre@paquete-ejemplo")) == []


def test_ix101_esquema_y_descripcion(raiz, tmp_path):
    c = hacer_alta(raiz, descripcion=None)
    assert any("falta descripcion.md" in h.mensaje for h in bot.validar_alta(c))
    c2 = hacer_alta(raiz, meta_base(licencia=5), folder="ejemplo@paquete-ejemplo")
    assert "IX101" in codigos(bot.validar_alta(c2))
    os.remove(os.path.join(c2, "meta.json"))
    assert any("falta meta.json" in h.mensaje for h in bot.validar_alta(c2))


def test_ix101_sin_github_ni_fuente(raiz):
    m = meta_base()
    m.pop("github")
    assert any("github" in h.mensaje and "fuente" in h.mensaje for h in bot.validar_alta(hacer_alta(raiz, m)))


def test_ix102_el_nombre_de_la_carpeta(raiz):
    c = hacer_alta(raiz, folder="otro@paquete-ejemplo")
    assert "IX102" in codigos(bot.validar_alta(c))
    c2 = hacer_alta(raiz, meta_base(autor="intruso"), folder="intruso@paquete-ejemplo")
    assert any("no es el dueño" in h.mensaje for h in bot.validar_alta(c2))


def test_ix103_nada_mas_que_los_tres_archivos(raiz):
    c = hacer_alta(raiz)
    open(os.path.join(c, "extra.stl"), "w").close()
    os.mkdir(os.path.join(c, "sub"))
    shutil.copyfile(os.path.join(c, "portada.png"), os.path.join(c, "portada.jpg"))
    msgs = " | ".join(h.mensaje for h in bot.validar_alta(c) if h.codigo == "IX103")
    assert "extra.stl" in msgs and "subcarpeta" in msgs and "dos portadas" in msgs


def test_ix107_portada(raiz):
    c = hacer_alta(raiz)
    with open(os.path.join(c, "portada.png"), "ab") as f:
        f.write(b"\0" * (bot.PORTADA_MAX_BYTES + 1))
    assert any("tope es 2 MB" in h.mensaje for h in bot.validar_alta(c))
    Image.new("L", (bot.PORTADA_MAX_PX + 1, 8)).save(os.path.join(c, "portada.png"))
    assert any("px por lado" in h.mensaje for h in bot.validar_alta(c))
    open(os.path.join(c, "portada.png"), "wb").write(b"no es una imagen")
    assert any("no es una imagen legible" in h.mensaje for h in bot.validar_alta(c))


def test_ix108_fuente(raiz):
    m = meta_base()
    m.pop("github")
    m["fuente"] = {"tipo": "url", "url": "https://ejemplo.org/p.zip", "sha256": "a" * 64}
    assert any("no está en la lista permitida" in h.mensaje for h in bot.validar_alta(hacer_alta(raiz, m)))
    m["fuente"] = {"tipo": "url", "url": "https://github.com/x/y/releases/download/v1/p.zip", "sha256": ""}
    assert "IX108" in codigos(bot.validar_alta(hacer_alta(raiz, m)))


# ---------------------------------------------------------------------------------------------------- Releases

def test_pick_release_ignora_borradores_y_prerelease_y_prefiere_el_nombre():
    rels = [release("v2.0.0-beta", prerelease=True, fecha="2026-11-20T00:00:00Z"), release("v1.5.0", draft=True, fecha="2026-11-19T00:00:00Z"),
            release("v1.1.0", asset="cualquiera.zip", fecha="2026-11-10T00:00:00Z"), release("v1.0.0", fecha="2026-11-01T00:00:00Z")]
    rel, asset = bot.pick_release(rels, "paquete-ejemplo")
    assert (rel["tag_name"], asset["name"]) == ("v1.1.0", "cualquiera.zip")
    rels[2]["assets"].append({"name": "paquete-ejemplo-1.1.0.zip", "browser_download_url": "https://github.com/x/y/z.zip"})
    assert bot.pick_release(rels, "paquete-ejemplo")[1]["name"] == "paquete-ejemplo-1.1.0.zip"
    assert bot.pick_release(rels, "paquete-ejemplo", fijo="v2.0.0-beta")[0]["tag_name"] == "v2.0.0-beta"
    assert bot.pick_release([release("v1.0.0", asset="")], "paquete-ejemplo") is None
    assert bot.pick_release([], "paquete-ejemplo") is None


def test_descargas_null_y_no_cero():
    assert bot.descargas_zips([release("v1.0.0", descargas=4), release("v0.9.0", descargas=6)]) == 10
    assert bot.descargas_zips([{"assets": [{"name": "x.zip"}]}]) is None
    assert bot.descargas_zips([release("v1.0.0", descargas=0)]) == 0


def test_ix105_enlaces(raiz, gh):
    c = hacer_alta(raiz)
    assert bot.comprobar_enlace(c, gh) == []
    assert "IX105" in codigos(bot.comprobar_enlace(c, FakeGh({}, {})))                                   # el repo no existe
    assert "IX105" in codigos(bot.comprobar_enlace(c, FakeGh({REPO: [release("v1.0.0", asset="")]}, {})))   # Release sin zip


# ---------------------------------------------------------------------------------------------------- adoptar (la puerta)

def test_adoptar_un_release_valido(raiz, gh, tmp_path):
    ad = bot.adoptar(hacer_alta(raiz), gh, str(tmp_path / "t"))
    assert ad.ok and not bot.errores(ad.hallazgos)
    e = ad.entry
    assert (e["folder"], e["autor"], e["latest"]["version"], e["latest"]["tag"]) == ("ejemplo@paquete-ejemplo", "ejemplo", "1.0.0", "v1.0.0")
    assert e["latest"]["zip"]["sha256"] == sha(ZIP) and e["latest"]["zip"]["tamano"] == os.path.getsize(ZIP)
    assert e["latest"]["zip"]["nombre"] == "paquete-ejemplo-1.0.0.zip" and e["update_check"] == "ok"
    assert e["portada"] == "paquetes/ejemplo@paquete-ejemplo/portada.png" and e["descripcion_url"].endswith("descripcion.md")
    assert e["descargas"]["total"] == 3 and e["piezas"] and ad.fichas
    js = pytest.importorskip("jsonschema")
    js.Draft202012Validator(IX.schema("indice")).validate(IX.build_index([e]))


def test_el_listado_lo_decide_la_alta_no_el_release(raiz, gh, tmp_path):
    ad = bot.adoptar(hacer_alta(raiz, meta_base(descripcion="Texto de la alta.", categorias=["heroes"])), gh, str(tmp_path / "t"))
    assert ad.entry["descripcion"] == "Texto de la alta." and ad.entry["categorias"] == ["heroes"]
    assert any(h.codigo == "IX104" and h.severidad == "aviso" for h in ad.hallazgos) and ad.ok


def test_ix104_cambiar_la_licencia_es_error(raiz, gh, tmp_path):
    ad = bot.adoptar(hacer_alta(raiz, meta_base(licencia="MIT")), gh, str(tmp_path / "t"))
    assert not ad.ok and "IX104" in codigos(ad.hallazgos)


def test_ix105_sin_release_o_sin_zip(raiz, tmp_path):
    c = hacer_alta(raiz)
    assert "IX105" in codigos(bot.adoptar(c, FakeGh({REPO: []}, {}), str(tmp_path / "a")).hallazgos)
    caido = FakeGh({REPO: [release("v1.0.0")]}, {})                 # el asset no se puede bajar
    ad = bot.adoptar(c, caido, str(tmp_path / "b"))
    assert not ad.ok and any("no se pudo obtener el zip" in h.mensaje for h in ad.hallazgos)


def test_la_puerta_rechaza_un_zip_que_no_pasa_estricto(raiz, tmp_path):
    malo = str(tmp_path / "malo.zip")
    with zipfile.ZipFile(ZIP) as zi, zipfile.ZipFile(malo, "w") as zo:
        for n in zi.namelist():
            if n != "README.md":                                      # estricto lo exige
                zo.writestr(n, zi.read(n))
    g = FakeGh({REPO: [release("v1.0.0")]}, {url_de("v1.0.0"): malo})
    ad = bot.adoptar(hacer_alta(raiz), g, str(tmp_path / "t"))
    assert not ad.ok and codigos(ad.hallazgos) == ["PUERTA"]
    basura = tmp_path / "basura.zip"
    basura.write_bytes(b"no soy un zip")
    ad = bot.adoptar(hacer_alta(raiz), FakeGh({REPO: [release("v1.0.0")]}, {url_de("v1.0.0"): str(basura)}), str(tmp_path / "u"))
    assert codigos(ad.hallazgos) == ["PUERTA"]


def test_la_puerta_es_estricta_los_avisos_cuentan_como_errores(raiz, tmp_path):
    sin_portada = str(tmp_path / "sin_portada.zip")
    with zipfile.ZipFile(ZIP) as zi, zipfile.ZipFile(sin_portada, "w") as zo:
        for n in zi.namelist():
            if n == "previews/portada.png":                          # sin portada es un aviso: solo el modo estricto lo frena
                continue
            data = zi.read(n)
            if n == "paquete.json":
                d = json.loads(data)
                d["archivos"].pop("previews/portada.png", None)
                data = json.dumps(d, indent=2, ensure_ascii=False).encode("utf-8")
            zo.writestr(n, data)
    from afm.validar import validate_package
    assert validate_package(sin_portada).ok and not validate_package(sin_portada, estricto=True).ok
    g = FakeGh({REPO: [release("v1.0.0")]}, {url_de("v1.0.0"): sin_portada})
    ad = bot.adoptar(hacer_alta(raiz), g, str(tmp_path / "t"))
    assert not ad.ok and codigos(ad.hallazgos) == ["PUERTA"] and any("portada" in h.mensaje for h in ad.hallazgos)


def test_tope_de_100_mb_del_zip(raiz, gh, tmp_path, monkeypatch):
    monkeypatch.setattr(bot, "ZIP_MAX_BYTES", 100)
    ad = bot.adoptar(hacer_alta(raiz), gh, str(tmp_path / "t"))
    assert codigos(ad.hallazgos) == ["PUERTA"] and "tope es" in ad.hallazgos[0].mensaje
    assert bot.ZIP_MAX_BYTES == 100 and 100 * 1024 * 1024 == 104857600


def test_ix106_bloqueado_por_id_autor_o_sha(raiz, gh, tmp_path):
    c = hacer_alta(raiz)
    for contenido in ({"id": "paquete-ejemplo"}, {"autor": "EJEMPLO"}, {"sha256": sha(ZIP)}):
        with open(os.path.join(raiz, "bloqueados.json"), "w", encoding="utf-8") as f:
            json.dump([{**contenido, "motivo": "reclamo de prueba", "fecha": "2026-11-29"}], f)
        ad = bot.adoptar(c, gh, str(tmp_path / "t"), bloqueados=B.leer_bloqueados(os.path.join(raiz, "bloqueados.json")))
        assert not ad.ok and "IX106" in codigos(ad.hallazgos), contenido


# ---------------------------------------------------------------------------------------------------- construir

def c_alta(raiz):
    return os.path.join(raiz, "paquetes", "ejemplo@paquete-ejemplo")


def construir(raiz, gh, tmp_path, **kw):
    out = str(tmp_path / "sitio")
    shutil.rmtree(out, ignore_errors=True)
    return bot.construir(raiz, gh, out, releases=True, **kw), out


def test_un_release_nuevo_entra_sin_pr_y_el_sitio_queda_completo(raiz, gh, tmp_path):
    hacer_alta(raiz)
    (index, ads, hs), out = construir(raiz, gh, tmp_path)
    assert index["cantidad"] == 1 and index["paquetes"][0]["latest"]["version"] == "1.0.0" and not bot.errores(hs)
    data = os.path.join(out, "data")
    assert json.load(open(os.path.join(data, "index.json"), encoding="utf-8")) == index
    assert os.path.isfile(os.path.join(data, "fichas", "ejemplo@paquete-ejemplo-1.0.0.json"))
    d = os.path.join(data, "paquetes", "ejemplo@paquete-ejemplo")
    assert open(os.path.join(d, "descripcion.md"), encoding="utf-8").read().startswith("# Paquete de ejemplo")
    with Image.open(os.path.join(c_alta(raiz), "portada.png")) as orig:
        assert orig.text.get("comentario") == "no debe salir"                  # la fuente sí trae metadatos
    with Image.open(os.path.join(d, "portada.png")) as im:
        assert im.size == (640, 360) and im.format == "PNG" and not getattr(im, "text", {})
    assert os.path.isfile(os.path.join(out, "index.html")) and os.path.isfile(os.path.join(out, ".nojekyll"))
    # ahora el autor etiqueta 1.1.0: no hace falta ningún PR
    z11 = str(tmp_path / "p11.zip")
    zip_con_version(z11, "1.1.0")
    g2 = FakeGh({REPO: [release("v1.1.0", fecha="2026-11-20T00:00:00Z"), release("v1.0.0")]}, {url_de("v1.1.0"): z11, url_de("v1.0.0"): ZIP})
    (index2, _a, _h), _o = construir(raiz, g2, tmp_path, previo=index)
    e = index2["paquetes"][0]
    assert e["latest"]["version"] == "1.1.0" and [v["version"] for v in e["versiones"]] == ["1.0.0"]
    assert e["versiones"][0]["zip"]["sha256"] == sha(ZIP)


def test_un_release_invalido_conserva_la_ultima_version_buena(raiz, gh, tmp_path):
    hacer_alta(raiz)
    (bueno, _a, _h), _o = construir(raiz, gh, tmp_path)
    basura = tmp_path / "basura.zip"
    basura.write_bytes(b"no soy un zip")
    roto = FakeGh({REPO: [release("v1.1.0", fecha="2026-11-20T00:00:00Z")]}, {url_de("v1.1.0"): str(basura)})
    fichas = {bueno["paquetes"][0]["latest"]["fichas"]: b'{"ficha": "publicada"}'}
    (index, ads, hs), out = construir(raiz, roto, tmp_path, previo=bueno, previo_get=lambda rel: fichas.get(rel))
    e = index["paquetes"][0]
    assert e["latest"]["version"] == "1.0.0" and e["update_check"].startswith("error:")
    assert e["update_check"].startswith("error:") and "no se puede leer" in e["update_check"]
    assert open(os.path.join(out, "data", *e["latest"]["fichas"].split("/")), encoding="utf-8").read() == '{"ficha": "publicada"}'


def test_una_alta_nueva_que_falla_no_entra(raiz, tmp_path):
    hacer_alta(raiz)
    g = FakeGh({REPO: [release("v1.0.0", asset="")]}, {})
    (index, ads, hs), out = construir(raiz, g, tmp_path)
    assert index["cantidad"] == 0 and "IX105" in codigos(hs)


def test_si_github_no_responde_para_nadie_no_se_despliega(raiz, tmp_path):
    hacer_alta(raiz)
    caido = FakeGh({REPO: R.NetworkError("no se pudo consultar GitHub: timeout")}, {})
    with pytest.raises(bot.BotError, match="no se despliega"):
        construir(raiz, caido, tmp_path)


def test_lo_bloqueado_se_retira_y_se_publica_la_lista(raiz, gh, tmp_path):
    hacer_alta(raiz)
    (bueno, _a, _h), _o = construir(raiz, gh, tmp_path)
    with open(os.path.join(raiz, "bloqueados.json"), "w", encoding="utf-8") as f:
        json.dump([{"id": "paquete-ejemplo", "motivo": "reclamo", "fecha": "2026-11-29"}], f)
    (index, _a, hs), _o = construir(raiz, gh, tmp_path, previo=bueno)
    assert index["cantidad"] == 0 and index["bloqueados"][0]["id"] == "paquete-ejemplo" and "IX106" in codigos(hs)


def test_sin_releases_reutiliza_el_previo_sin_tocar_la_red(raiz, gh, tmp_path):
    hacer_alta(raiz)
    (bueno, _a, _h), _o = construir(raiz, gh, tmp_path)
    out = str(tmp_path / "s2")
    index, _ads, _hs = bot.construir(raiz, None, out, previo=bueno, releases=False)
    assert index["paquetes"] == bueno["paquetes"] and gh.bajados == [url_de("v1.0.0")]          # una sola bajada: la primera corrida
    sin_previo, _ads, _hs = bot.construir(raiz, None, str(tmp_path / "s3"), releases=False)
    assert sin_previo["cantidad"] == 0


def test_dos_corridas_dan_el_mismo_indice(raiz, gh, tmp_path):
    hacer_alta(raiz)
    (a, _x, _y), _o = construir(raiz, gh, tmp_path)
    (b, _x, _y), _o = construir(raiz, gh, tmp_path, previo=a)
    a.pop("generado"), b.pop("generado")
    for e in (*a["paquetes"], *b["paquetes"]):
        e["descargas"].pop("as_of")
    assert a == b


# ---------------------------------------------------------------------------------------------------- cliente real (sin red)

def test_el_cliente_real_solo_habla_con_la_api_y_con_hosts_de_github():
    g = bot.Github("secreto")
    with pytest.raises(R.HostNotAllowed):
        g._real_get_json("https://ejemplo.org/repos/x/y/releases")
    with pytest.raises(R.HostNotAllowed):
        bot.Github._real_download("https://ejemplo.org/p.zip", "/tmp/x.zip", 10)
    with pytest.raises(R.HostNotAllowed):
        bot.Github._real_download("http://github.com/x/p.zip", "/tmp/x.zip", 10)


# ---------------------------------------------------------------------------------------------------- scripts

def test_scripts_sin_red(raiz, monkeypatch, tmp_path, capsys):
    import _arranque
    import comprobar_bloqueados as CB
    import construir_indice as CI
    import validar_alta as VA
    monkeypatch.setattr(_arranque, "RAIZ", raiz)
    monkeypatch.setattr(CB.A, "RAIZ", raiz)
    c = hacer_alta(raiz)
    assert VA.main([c, "--sin-red"]) == 0 and "OK: ejemplo@paquete-ejemplo" in capsys.readouterr().out
    assert CB.main([]) == 0
    with open(os.path.join(raiz, "bloqueados.json"), "w", encoding="utf-8") as f:
        json.dump([{"autor": "ejemplo", "motivo": "reclamo", "fecha": "2026-11-29"}], f)
    assert CB.main([]) == 1 and "IX106" in capsys.readouterr().out
    with open(os.path.join(raiz, "bloqueados.json"), "w", encoding="utf-8") as f:
        f.write('[{"motivo": "sin criterio"}]')
    assert CB.main([]) == 1
    open(os.path.join(c, "meta.json"), "w").write("{}")
    assert VA.main([c, "--sin-red"]) == 1


def test_construir_indice_script_sin_releases_ni_previo(raiz, monkeypatch, tmp_path, capsys):
    import _arranque
    import construir_indice as CI
    monkeypatch.setattr(CI.A, "RAIZ", raiz)
    hacer_alta(raiz)
    assert CI.main(["--salida", str(tmp_path / "x")]) == 0
    assert json.load(open(tmp_path / "x" / "data" / "index.json", encoding="utf-8"))["cantidad"] == 0
    assert "fuera del índice: ejemplo@paquete-ejemplo" in capsys.readouterr().out


# ---------------------------------------------------------------------------------------------------------- ayudante de alta (D32)

def test_el_ayudante_de_alta_se_publica_en_alta(raiz, gh, tmp_path):
    hacer_alta(raiz)
    os.makedirs(os.path.join(raiz, "sitio"))
    open(os.path.join(raiz, "sitio", "index.html"), "w", encoding="utf-8").write("<!doctype html>ayudante")
    _r, out = construir(raiz, gh, tmp_path)
    assert open(os.path.join(out, "alta", "index.html"), encoding="utf-8").read().endswith("ayudante")
    assert 'href="alta/"' in open(os.path.join(out, "index.html"), encoding="utf-8").read()


def test_las_listas_del_ayudante_son_las_de_afm():
    """El HTML copia categorías, licencias, orígenes y tipos: si afm agrega uno y la página no, la alta falla recién en el PR."""
    import re
    from afm import paquete as P
    html = open(os.path.join(RAIZ, "sitio", "index.html"), encoding="utf-8").read()

    def lista(nombre):
        return tuple(json.loads(re.search(rf"var {nombre}=(\[.*?\]);", html).group(1)))
    assert lista("CATEGORIAS") == tuple(P.CATEGORIES)
    assert lista("LICENCIAS") == tuple(P.LICENSES)
    assert lista("ORIGENES") == tuple(P.ORIGINS)
    assert set(lista("TIPOS")) == {"heroe", "piezas", "linea", "coleccion"}

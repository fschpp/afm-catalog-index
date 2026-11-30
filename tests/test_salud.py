"""scripts/salud.py: solo la corrida programada guarda strikes; los códigos 0 y 1 de afm son éxito. La lógica de fondo se prueba en afm (tests/test_salud.py)."""
import json
import os

import pytest

import salud


@pytest.fixture
def indice(tmp_path):
    p = tmp_path / "index.json"
    p.write_text(json.dumps({"schema_version": 1, "generado": "2026-11-29T00:00:00+00:00", "cantidad": 0, "categorias": [], "paquetes": []}), encoding="utf-8")
    return p


def test_sin_persistir_no_deja_estado(indice, tmp_path):
    estado = tmp_path / ".salud"
    assert salud.main(["--indice", str(indice), "--estado", str(estado)]) == 0
    assert not estado.exists(), "un push re-mide sobre una copia: no suma strikes ni guarda historial"


def test_persistir_guarda_el_estado(indice, tmp_path):
    estado = tmp_path / ".salud"
    assert salud.main(["--indice", str(indice), "--estado", str(estado), "--persistir"]) == 0
    assert os.path.isfile(estado / "estado.json") and os.path.isfile(estado / "descargas.json")
    assert json.loads(indice.read_text(encoding="utf-8"))["cantidad"] == 0


def test_los_codigos_de_afm(indice, tmp_path, monkeypatch):
    import afm.cli
    visto = {}

    def falso(rc):
        def main(argv):
            visto["argv"] = argv
            return rc
        return main

    for rc, esperado in ((0, 0), (1, 0), (2, 2)):
        monkeypatch.setattr(afm.cli, "main", falso(rc))
        assert salud.main(["--indice", str(indice), "--estado", str(tmp_path / "s"), "--umbral", "3"]) == esperado
    assert visto["argv"][:4] == ["catalogo", "salud", "chequear", str(indice)] and visto["argv"][visto["argv"].index("--umbral") + 1] == "3"


def test_sin_persistir_parte_de_una_copia_del_estado(indice, tmp_path, monkeypatch):
    import afm.cli
    estado = tmp_path / ".salud"
    estado.mkdir()
    (estado / "estado.json").write_text('{"marca": 1}', encoding="utf-8")
    usado = {}

    def main(argv):
        ruta = argv[argv.index("--estado") + 1]
        usado["ruta"], usado["copiado"] = ruta, open(ruta, encoding="utf-8").read()
        return 0
    monkeypatch.setattr(afm.cli, "main", main)
    assert salud.main(["--indice", str(indice), "--estado", str(estado)]) == 0
    assert usado["copiado"] == '{"marca": 1}' and not usado["ruta"].startswith(str(estado))

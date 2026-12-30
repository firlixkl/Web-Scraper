import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ojeador import bd, config, navegador  # noqa: E402

WEB = "http://localhost:9"


@pytest.fixture
def conn(monkeypatch, tmp_path):
    monkeypatch.setenv("OJEADOR_BD", str(tmp_path / "prueba.db"))
    with bd.conectar() as c:
        yield c


@pytest.fixture
def mercado():
    """Un mercado real apuntando a una web simulada, sin esperas."""
    def crear(nombre="vinted", **ajustes):
        base = {
            "web": WEB, "activo": True, "busquedas": ["reloj"], "segundos_de_carga": 0.1,
            "ritmo": {"segundos": 0},
            "busqueda": {"url": WEB + "/buscar?q={texto}"},
        }
        if nombre == "vinted":
            base["avisos"] = {"url": WEB + "/"}
        return config.mercado(nombre, {**base, **ajustes})
    return crear


@pytest.fixture
def web(monkeypatch):
    """Sirve las páginas de un diccionario {ruta: html o código}. Nada sale a internet."""
    paginas, visitas = {}, []

    def responder(r):
        ruta = r.request.url.removeprefix(WEB).split("?")[0]
        visitas.append(ruta)
        p = paginas.get(ruta, 404)
        r.fulfill(status=p if isinstance(p, int) else 200, content_type="text/html; charset=utf-8",
                  body="" if isinstance(p, int) else p)

    monkeypatch.setattr(navegador.Navegador, "_filtrar", staticmethod(responder))
    paginas["visitas"] = visitas
    return paginas


@pytest.fixture
def con_sesion():
    def crear(m):
        ruta = navegador.ruta_sesion(m)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps({"cookies": [], "origins": []}))
        return ruta
    return crear

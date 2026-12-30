from types import SimpleNamespace

import pytest

from ojeador import bd
from ojeador.config import Extraccion
from ojeador.extraccion import Ficha, extraer_pendientes, por_reglas


@pytest.mark.parametrize("titulo,desc,esperado", [
    ("Seiko 5 SNK809", "Año 2018, impecable", ("reloj", "Seiko", "SNK809", 2018, "como_nuevo")),
    ("Orient Bambino RA-AC0005S10B", "a estrenar", ("reloj", "Orient", "RA-AC0005S10B", None, "nuevo")),
    ("Seiko 6139-6002", "", ("reloj", "Seiko", "6139-6002", None, None)),
    ("Omega De Ville", "años 60", ("reloj", "Omega", None, None, None)),
    ("Grand Seiko SBGA211", None, ("reloj", "Grand Seiko", "SBGA211", None, None)),
    ("Correa para Casio", "", ("pieza_o_accesorio", "Casio", None, None, None)),
    ("Lote de relojes", "no funcionan", ("lote", None, None, None, "averiado")),
])
def test_reglas(titulo, desc, esperado):
    f = por_reglas(titulo, desc)
    assert (f.tipo, f.marca, f.referencia, f.anio, f.estado_articulo) == esperado


class ClienteFalso:
    def __init__(self, stop="end_turn"):
        self.stop, self.peticiones, self.messages = stop, [], self

    def parse(self, **k):
        self.peticiones.append(k)
        ficha = Ficha(tipo="reloj", marca="Seiko", modelo="5", referencia=None, anio=None,
                      estado_articulo=None, confianza=0.9)
        return SimpleNamespace(stop_reason=self.stop,
                               parsed_output=ficha if self.stop == "end_turn" else None)


def _guardar(conn, m, titulo):
    bd.observar(conn, m, "1", "u", "ficha", {"titulo": titulo, "estado": "activo"})


def test_claude_no_repite_salvo_que_cambie_el_texto(conn, mercado):
    m = mercado()
    cfg, cliente = Extraccion(metodo="claude"), ClienteFalso()
    _guardar(conn, m, "Seiko 5")
    assert extraer_pendientes(conn, cfg, cliente) == {"extraidos": 1, "dudosos": 0}
    assert extraer_pendientes(conn, cfg, cliente)["extraidos"] == 0
    _guardar(conn, m, "Seiko 5 automático")
    assert extraer_pendientes(conn, cfg, cliente)["extraidos"] == 1
    assert len(cliente.peticiones) == 2


def test_claude_sin_resultado_queda_dudoso(conn, mercado):
    m = mercado()
    _guardar(conn, m, "Seiko 5")
    r = extraer_pendientes(conn, Extraccion(metodo="claude"), ClienteFalso("refusal"))
    assert r == {"extraidos": 1, "dudosos": 1}


def test_peticion_real_del_sdk():
    """El SDK acepta la petición y entiende la respuesta (sin salir a internet)."""
    import json

    import anthropic
    import httpx2

    from ojeador.extraccion import por_claude

    vista = {}

    def responder(req):
        vista.update(json.loads(req.content))
        ficha = {"tipo": "reloj", "marca": "Seiko", "modelo": None, "referencia": None, "anio": None,
                 "estado_articulo": "usado", "confianza": 0.8}
        return httpx2.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "m",
            "content": [{"type": "text", "text": json.dumps(ficha)}], "stop_reason": "end_turn",
            "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}})

    cliente = anthropic.Anthropic(api_key="prueba", http_client=anthropic.DefaultHttpxClient(
        transport=httpx2.MockTransport(responder)))
    f = por_claude(cliente, "claude-opus-5-6", "Seiko", None)
    assert (f.marca, f.estado_articulo) == ("Seiko", "usado")
    assert vista["output_config"]["effort"] == "low"
    assert vista["output_config"]["format"]["type"] == "json_schema"

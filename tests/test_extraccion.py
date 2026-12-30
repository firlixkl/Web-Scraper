from types import SimpleNamespace

import pytest

from ojeador import bd
from ojeador.config import ConfigExtraccion
from ojeador.extraccion import Ficha, extraer_pendientes, por_reglas
from ojeador.modelo import Anuncio, quitar_contacto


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


def test_quitar_contacto():
    assert quitar_contacto("Llama al 612 345 678 o a@b.es") == "Llama al [teléfono] o [correo]"
    assert quitar_contacto("+34 612345678") == "[teléfono]"
    for referencia in ("Seiko 6139-6002", "Seiko 7009-876A", "Omega 166.010"):
        assert quitar_contacto(referencia) == referencia


class ClienteFalso:
    def __init__(self, stop="end_turn"):
        self.stop, self.peticiones, self.messages = stop, [], self

    def parse(self, **k):
        self.peticiones.append(k)
        ficha = Ficha(tipo="reloj", marca="Seiko", modelo="5", referencia=None, anio=None,
                      estado_articulo=None, confianza=0.9)
        return SimpleNamespace(stop_reason=self.stop,
                               parsed_output=ficha if self.stop == "end_turn" else None)


def _anuncio(titulo):
    return Anuncio("x", "1", titulo, "u", 10)


def test_claude_no_repite_salvo_que_cambie_el_texto(conn):
    cfg, cliente = ConfigExtraccion(metodo="claude"), ClienteFalso()
    bd.guardar(conn, _anuncio("Seiko 5"), "busqueda")
    assert extraer_pendientes(conn, cfg, cliente) == {"extraidos": 1, "dudosos": 0}
    assert extraer_pendientes(conn, cfg, cliente)["extraidos"] == 0
    bd.guardar(conn, _anuncio("Seiko 5 automático"), "seguimiento")
    assert extraer_pendientes(conn, cfg, cliente)["extraidos"] == 1
    assert len(cliente.peticiones) == 2


def test_claude_sin_resultado_queda_dudoso(conn):
    bd.guardar(conn, _anuncio("Seiko 5"), "busqueda")
    r = extraer_pendientes(conn, ConfigExtraccion(metodo="claude"), ClienteFalso("refusal"))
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

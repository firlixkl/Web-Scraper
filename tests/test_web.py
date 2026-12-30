"""El navegador es real, pero las páginas son simuladas: nada sale a internet."""

import dataclasses

import pytest

from ojeador import ciclo, conectores
from ojeador.conectores import web
from ojeador.conectores.web import ConectorWeb, _titulo, id_de, precio
from ojeador.config import ConfigMercado
from ojeador.modelo import DESCONOCIDO
from ojeador.ritmo import Bloqueado

WEB = "http://localhost:9"
URLS = {"wallapop": WEB + "/item/seiko-5-1234567890", "vinted": WEB + "/items/1234567890-seiko-5"}
OTRAS = {"wallapop": "/item/omega-9876543210", "vinted": "/items/9876543210-omega"}


def listado(sitio):
    if sitio == "wallapop":  # el enlace envuelve la tarjeta
        return """<a href="/item/seiko-5-1234567890?x=1" title="Seiko 5"><img src="https://cdn/f.jpg">
            <b>1.085,50 €</b><h3>Seiko 5</h3></a>
            <a href="/item/omega-9876543210"><b>420 €</b><p>Omega vintage</p><span>Reservado</span></a>
            <a href="/item/x-1111111111" style="display:none">9 €</a>"""
    # el enlace es una capa, y los datos están a su lado
    return """<div><div><a href="/items/1234567890-seiko-5?ref=c" style="display:block;height:9px"
            title="Seiko 5, marca: Seiko, estado: Bueno, 1.085,50 €"></a><img src="https://cdn/f.jpg">
            <p>Seiko</p><p>1.085,50 €</p><p>1.140,00 € incl.</p></div>
        <div><a href="/items/9876543210-omega" style="display:block;height:9px"
            title="Omega vintage, marca: Omega"></a><p>420,00 €</p><p>441,70 €</p><p>Reservado</p></div></div>"""


def ficha(sitio, extra="<button>Comprar</button>"):
    return f"""<main><h1>Seiko 5</h1><s>100 €</s><span>85 €</span>{extra}
        <div class="item_Description_x">Funciona. Llama al 612345678</div>
        <div style="display:none">Vendido</div></main>
        <section><h2>Similares</h2><div><a href="{OTRAS[sitio]}" style="display:block;height:9px"></a>
        <b>5 €</b><span>Vendido</span></div></section>"""


class RitmoFalso:
    def __init__(self): self.pedidas = []
    def pedir(self, tipo): self.pedidas.append(tipo)


@pytest.fixture(params=["wallapop", "vinted"])
def sitio(request):
    return request.param


@pytest.fixture
def conector(monkeypatch, sitio):
    creados = []
    monkeypatch.setitem(web.SITIOS, sitio, dataclasses.replace(web.SITIOS[sitio], web=WEB))

    def crear(responder, ritmo=None, m=None):
        for c in creados:
            c.cerrar()  # Playwright no admite dos a la vez
        monkeypatch.setattr(ConectorWeb, "_filtrar", staticmethod(responder))
        m = m or ConfigMercado(sitio, terminos=["reloj"], opciones={"segundos_de_carga": 0.1})
        creados.append(ConectorWeb(m, ritmo or RitmoFalso()))
        return creados[-1]

    yield crear
    for c in creados:
        c.cerrar()


def html(cuerpo, status=200):
    return lambda r: r.fulfill(status=status, content_type="text/html; charset=utf-8", body=cuerpo)


def test_textos():
    assert [precio(t) for t in ("85 €", "1.085,50€", "12500 €", "gratis")] == [85, 1085.5, 12500, None]
    assert _titulo("Seiko 5, verde, marca: Seiko, estado: Bueno") == "Seiko 5, verde"
    for nombre, url in URLS.items():
        assert id_de(nombre, url) == "1234567890"


def test_url_de_busqueda():
    m = ConfigMercado("vinted", opciones={"precio_max": 50})
    assert ConectorWeb(m, None).url_busqueda("reloj viejo") == (
        "https://www.vinted.es/catalog?search_text=reloj+viejo&price_to=50&order=newest_first")


def test_buscar_lee_lo_visible(conector, sitio):
    c = conector(html(listado(sitio)))
    a, b = c.buscar()
    assert (a.id_externo, a.titulo, a.precio, a.estado, a.url) == (
        "1234567890", "Seiko 5", 1085.5, "activo", URLS[sitio])
    assert a.fotos == ["https://cdn/f.jpg"]
    assert (b.titulo, b.precio, b.estado) == ("Omega vintage", 420, "reservado")
    assert c.ritmo.pedidas == ["busqueda"]


def test_rechazo_o_captcha(conector, sitio):
    paginas = [html("no", 403), html("", 429), html("", 401), html("<p>Demuestra que eres humano</p>")]
    for responder in paginas:
        c = conector(responder)
        with pytest.raises(Bloqueado):
            list(c.buscar())
        with pytest.raises(Bloqueado):
            c.revisar("1", URLS[sitio])


@pytest.mark.parametrize("extra,estado", [
    ("<button>Comprar ahora</button>", "activo"), ("<span>Vendido</span>", "vendido"),
    ("<span>Reservado</span><button>Chat</button>", "reservado"), ("", DESCONOCIDO)])
def test_revisar(conector, sitio, extra, estado):
    a = conector(html(ficha(sitio, extra))).revisar("1234567890", URLS[sitio])
    assert a.estado == estado
    if estado != DESCONOCIDO:
        assert a.precio == 85 and a.descripcion.startswith("Funciona")


def test_revisar_borrado_o_averia(conector, sitio):
    assert conector(html("", 404)).revisar("1", URLS[sitio]) is None
    assert conector(html("No existe", 410)).revisar("1", URLS[sitio]) is None
    with pytest.raises(RuntimeError):
        conector(html("", 503)).revisar("1", URLS[sitio])


def test_lo_nuevo_se_visita_en_el_mismo_ciclo(conn, conector, sitio, monkeypatch, capsys):
    def responder(r):
        html(ficha(sitio) if "/item" in r.request.url else listado(sitio))(r)

    m = ConfigMercado(sitio, activo=True, terminos=["reloj"], segundos_entre_consultas=0,
                      opciones={"segundos_de_carga": 0.1})
    monkeypatch.setattr(conectores, "crear", lambda m, r: conector(responder, r, m))
    assert ciclo.mercado(conn, m)["revisados"] == 2
    textos = conn.execute("SELECT descripcion FROM anuncios").fetchall()
    assert all("[teléfono]" in t["descripcion"] for t in textos)
    assert ciclo.mercado(conn, m)["revisados"] == 0  # hasta que toque la siguiente revisión
    antes = conn.execute("SELECT count(*) n FROM capturas").fetchone()["n"]
    ciclo.probar(conn, m)
    assert conn.execute("SELECT count(*) n FROM capturas").fetchone()["n"] == antes == 6
    assert "2 anuncios" in capsys.readouterr().out

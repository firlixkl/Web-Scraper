"""Rondas completas con un navegador real sobre páginas simuladas."""

import json

import pytest
from paginas import OTRA, URL, ficha, listado, portada

from ojeador import bd, navegador, ronda
from ojeador.config import Config, Extraccion


@pytest.fixture(params=["wallapop", "vinted"])
def sitio(request):
    return request.param


def datos(conn, id="1234567890"):
    f = conn.execute("SELECT datos FROM anuncios WHERE id_externo=?", (id,)).fetchone()
    return f and json.loads(f["datos"])


def test_buscar_y_visitar(conn, mercado, web, sitio):
    web |= {"/buscar": listado(sitio), URL[sitio]: ficha(sitio), OTRA[sitio]: 404}
    m = mercado(sitio, fuentes=["busqueda", "ficha"], minutos_entre={"busqueda": 60})
    assert ronda.mercado(conn, m) == {"nuevos": 2, "vistos": 2, "fichas": 1, "retirados": 1, "sin_datos": 0, "corazones": 0}
    d = datos(conn)
    assert (d["titulo"], d["precio"], d["estado"], d["favoritos"], d["visitas"]) == (
        "Seiko 5", 85, "activo", 7, 1204)
    assert d["ciudad"].startswith("Madrid") and "[teléfono]" in d["descripcion"]
    assert d["fecha_subida"].startswith("2026-12-12") if sitio == "wallapop" else d["marca_anuncio"] == "Seiko"
    assert d["fotos"] == ["https://cdn/f.jpg"]  # sin la cara del vendedor
    primera = json.loads(conn.execute("SELECT datos FROM observaciones ORDER BY id").fetchone()["datos"])
    assert (primera["titulo"], primera["precio"]) == ("Seiko 5", 1085.5)
    assert datos(conn, "9876543210")["titulo"] == "Omega vintage"
    n = len(web["visitas"])
    assert ronda.mercado(conn, m) == {"fichas": 0, "retirados": 0, "sin_datos": 0, "corazones": 0}
    assert len(web["visitas"]) == n  # no tocaba nada: ninguna consulta


def test_un_aviso_lleva_a_su_ficha(conn, mercado, web, con_sesion):
    m = mercado(sesion=True, fuentes=["avisos", "ficha"])
    sesion = con_sesion(m)
    web |= {"/": portada((URL["vinted"], "Seiko 5 se ha vendido", "hace 2 horas")),
            URL["vinted"]: ficha("vinted", "<span>Vendido</span>")}
    assert ronda.mercado(conn, m)["avisos"] == 1
    assert datos(conn)["estado"] == "vendido"
    assert datos(conn, "9876543210") is None  # lo de la portada no es un aviso
    v = conn.execute("SELECT * FROM ventas").fetchone()
    assert 0.03 < v["dias_hasta_venta"] < 0.05  # subido hace 3 h, vendido hace 2 h
    assert ronda.mercado(conn, m)["avisos"] == 0  # ya anotado
    assert oct(sesion.stat().st_mode)[-3:] == "600"


def test_sin_sesion_o_caducada_no_sigue(conn, mercado, web, con_sesion, caplog):
    m = mercado(sesion=True)
    assert ronda.mercado(conn, m) == {}
    assert not conn.execute("SELECT 1 FROM consultas").fetchone()
    assert "falta iniciar sesión" in caplog.text
    con_sesion(m)
    web |= {"/": "<h1>Entra</h1>", "/buscar": "<h1>Entra</h1>"}
    ronda.mercado(conn, m)
    assert "ha caducado" in caplog.text and web["visitas"] == ["/buscar"]


@pytest.mark.parametrize("respuesta", [403, 429, "<p>Demuestra que eres humano</p>"])
def test_un_rechazo_para_todo(conn, mercado, web, respuesta):
    web |= {"/buscar": respuesta}
    m = mercado(fuentes=["busqueda", "ficha"], busquedas=["a", "b"])
    ronda.mercado(conn, m)
    ronda.mercado(conn, m)  # en pausa: no llega a consultar
    assert web["visitas"] == ["/buscar"]


@pytest.mark.parametrize("pagina", [503, "<h1>Otra cosa</h1>", ficha("vinted", boton="")])
def test_lo_que_no_se_entiende_no_se_guarda(conn, mercado, web, pagina):
    web |= {"/buscar": listado("vinted"), URL["vinted"]: pagina, OTRA["vinted"]: pagina}
    assert ronda.mercado(conn, mercado(fuentes=["busqueda", "ficha"]))["sin_datos"] == 2
    assert conn.execute("SELECT count(*) n FROM observaciones WHERE fuente='ficha'").fetchone()["n"] == 0


def test_un_fallo_en_los_avisos_no_impide_buscar(conn, mercado, web):
    web |= {"/": "<h1>Sin campana</h1>", "/buscar": listado("vinted")}
    assert ronda.mercado(conn, mercado(fuentes=["avisos", "busqueda"]))["nuevos"] == 2


def test_ronda_completa_y_exclusiva(conn, mercado, web):
    web |= {"/buscar": listado("vinted"), URL["vinted"]: ficha("vinted")}
    m = mercado(fuentes=["busqueda", "ficha"])
    with bd.en_exclusiva("vinted"), pytest.raises(RuntimeError):
        ronda.mercado(conn, m)
    ronda.completa(conn, Config({"vinted": m}, Extraccion()))
    assert conn.execute("SELECT marca FROM extracciones").fetchone()["marca"] == "Seiko"


def test_probar_no_guarda(conn, mercado, web, capsys):
    web |= {"/": portada((URL["vinted"], "Seiko 5 ha bajado de precio", "ayer")),
            "/buscar": listado("vinted"), URL["vinted"]: ficha("vinted")}
    ronda.probar(conn, mercado(fuentes=["avisos", "busqueda", "ficha"]))
    salida = capsys.readouterr().out
    assert "[bajada_precio]" in salida and "2 anuncios" in salida and "NO ENCONTRADO" not in salida
    assert conn.execute("SELECT count(*) n FROM anuncios").fetchone()["n"] == 0


def test_guardar_sesion(conn, mercado, web, monkeypatch):
    web |= {"/": "<h1>Hola</h1>"}
    lanzar = navegador._lanzar
    monkeypatch.setattr(navegador, "_lanzar", lambda pw, visible: lanzar(pw, visible=False))
    m = mercado(web="data:text/html,hola")
    ruta = navegador.iniciar_sesion(m, esperar=lambda _: None)
    assert "cookies" in json.loads(ruta.read_text())


def _con_corazones(mercado, con_sesion, **k):
    m = mercado(sesion=True, fuentes=["busqueda", "ficha"], favoritos_dia=1, cadencia=[{"cada_horas": 0}], **k)
    con_sesion(m)
    return m


def test_corazon_una_vez_y_con_tope(conn, mercado, web, con_sesion):
    web |= {"/buscar": listado("vinted"), URL["vinted"]: ficha("vinted"), OTRA["vinted"]: ficha("vinted")}
    m = _con_corazones(mercado, con_sesion)
    n = ronda.mercado(conn, m)
    assert (n["fichas"], n["corazones"]) == (2, 1)  # dos relojes, pero el tope es uno al día
    assert conn.execute("SELECT confirmado FROM corazones").fetchall()[0][0] == 1
    m.favoritos_dia = 10
    assert ronda.mercado(conn, m)["corazones"] == 1  # solo al que faltaba
    assert ronda.mercado(conn, m)["corazones"] == 0
    assert datos(conn)["favoritos"] == 7


def test_no_da_corazon_a_lo_vendido(conn, mercado, web, con_sesion):
    web |= {"/buscar": listado("vinted"), URL["vinted"]: ficha("vinted", "<span>Vendido</span>")}
    assert ronda.mercado(conn, _con_corazones(mercado, con_sesion))["corazones"] == 0


def test_corazon_sin_confirmar(conn, mercado, web, con_sesion, caplog):
    rota = ficha("vinted").replace("this.setAttribute('aria-pressed', 'true')", "")
    web |= {"/buscar": listado("vinted"), URL["vinted"]: rota}
    m = _con_corazones(mercado, con_sesion)
    m.favoritos_dia = 10
    ronda.mercado(conn, m)
    ronda.mercado(conn, m)  # no insiste
    assert [f[0] for f in conn.execute("SELECT confirmado FROM corazones")] == [0]
    assert "no lo veo marcado" in caplog.text


def test_nuestro_corazon_no_cuenta(conn, mercado, web):
    web |= {"/buscar": listado("vinted"),
            URL["vinted"]: ficha("vinted").replace('aria-pressed="false" data-n', 'aria-pressed="true" data-n')}
    ronda.mercado(conn, mercado(fuentes=["busqueda", "ficha"]))
    f = conn.execute("SELECT favoritos, datos FROM observaciones WHERE fuente='ficha' AND estado='activo'").fetchone()
    assert f["favoritos"] == 6 and json.loads(f["datos"])["favoritos"] == 7

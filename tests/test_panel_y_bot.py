import importlib
import sqlite3
import sys

import pytest

from ojeador import bd
from ojeador.__main__ import importar
from ojeador.config import RAIZ


@pytest.fixture
def seis(conn, mercado):
    for i in range(6):
        bd.observar(conn, mercado(), str(i), f"https://x/{i}", "ficha", {
            "titulo": f"Reloj {i}", "precio": 10.0 + i, "estado": "activo", "fotos": ["https://cdn/f"]})


def test_panel(conn, seis):
    from fastapi.testclient import TestClient

    sys.modules.pop("api", None)
    web = TestClient(importlib.import_module("api").app)
    assert web.get("/").status_code == 200
    precios = [a["precio"] for a in web.get("/api/anuncios?orden=precio_desc").json()]
    assert len(precios) == 6 and precios == sorted(precios, reverse=True)
    assert web.get("/api/anuncios").json()[0]["fotos"] == ["https://cdn/f"]
    assert web.get("/api/stats").json()["favoritos"] == 0
    e = web.get("/api/anuncios").json()[0]
    assert web.post(f"/api/favorito/{e['id']}").json()["favorito"] is True
    assert web.get("/api/anuncios?favorito=1").json()[0]["favorito_precio_inicial"] == e["precio"]
    assert web.post("/api/favorito/9999").status_code == 404


def test_bot_oculta_sin_borrar_historico(conn, seis, monkeypatch):
    monkeypatch.syspath_prepend(str(RAIZ / "TelegramBot"))
    import telegram_db as t

    nuevos = t.obtener_nuevos()
    assert len(nuevos) == 6
    assert t.borrar_anuncio(nuevos[0]["id"]) and not t.borrar_anuncio(nuevos[0]["id"])
    t.marcar_notificado(nuevos[1]["id"])
    assert len(t.obtener_nuevos()) == 4
    assert conn.execute("SELECT count(*) n FROM observaciones").fetchone()["n"] == 6


def test_importar_base_antigua(conn, tmp_path):
    ruta = tmp_path / "relojes.db"
    v = sqlite3.connect(ruta)
    v.execute("""CREATE TABLE anuncios (id INTEGER, id_externo, plataforma, titulo, descripcion, precio,
        fotos, url, favorito, ciudad, envio, estado, termino_busqueda, fecha_publicacion,
        fecha_scrapeado, fecha_primera_vez, nuevo)""")
    v.execute("""INSERT INTO anuncios VALUES (1,'a','wallapop','Seiko','d',50,'["f"]','https://es.wallapop.com/item/seiko-123456789',1,'Madrid',1,
        'vendido','reloj','2026-07-01 10:00','2026-07-03 10:00','2026-07-02 10:00',0)""")
    v.commit()
    v.close()
    assert importar(conn, str(ruta)) == 1
    assert importar(conn, str(ruta)) == 0
    a = conn.execute("SELECT * FROM anuncios").fetchone()
    assert a["estado"] == "reservado" and a["favorito"] and a["primera_vez"].startswith("2026-07-02")
    assert a["id_externo"] == "123456789"
    assert conn.execute("SELECT momento FROM observaciones").fetchone()["momento"].startswith("2026-07-03")

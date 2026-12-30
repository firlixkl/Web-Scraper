import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from ojeador import bd
from ojeador.ritmo import Freno, LimiteAlcanzado

AHORA = datetime.now(timezone.utc)
ACTIVO = {"titulo": "Seiko 5", "precio": 85.0, "estado": "activo"}


def uno(conn, sql, *p):
    return conn.execute(sql, p).fetchone()


def obs(conn, m, datos, fuente="ficha", dias=0, id="1"):
    return bd.observar(conn, m, id, f"u/{id}", fuente, datos, momento=AHORA - timedelta(days=dias))


def test_historico(conn, mercado):
    m = mercado()
    assert obs(conn, m, ACTIVO | {"descripcion": "d", "favoritos": 3}, dias=2)
    assert not obs(conn, m, ACTIVO | {"descripcion": "d", "favoritos": 9, "precio": 70.0}, dias=1)
    filas = conn.execute("SELECT * FROM observaciones ORDER BY id").fetchall()
    assert [(f["precio"], f["favoritos"]) for f in filas] == [(85, 3), (70, 9)]
    assert "descripcion" in filas[0]["datos"] and "descripcion" not in filas[1]["datos"]
    for sql in ("UPDATE observaciones SET fuente='x'", "DELETE FROM observaciones"):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(sql)


def test_un_listado_no_pisa_la_ficha_ni_borra_datos(conn, mercado):
    m = mercado()
    obs(conn, m, {"titulo": "Seiko", "precio": 85.0, "estado": "activo"}, "busqueda", dias=3)
    obs(conn, m, ACTIVO | {"descripcion": "d", "fecha_subida": "2026-12-01T10:00+00:00"}, dias=2)
    obs(conn, m, {"titulo": "Sei…", "precio": 70.0, "estado": "activo"}, "busqueda", dias=1)
    obs(conn, m, ACTIVO | {"precio": 70.0, "fecha_subida": "2026-12-02T00:00+00:00"})
    a = uno(conn, "SELECT * FROM anuncios")
    assert (a["titulo"], a["descripcion"], a["precio"]) == ("Seiko 5", "d", 70)
    assert a["fecha_subida"].startswith("2026-12-01")


def test_cola_de_fichas(conn, mercado):
    m = mercado(cadencia=[{"hasta_dias": 2, "cada_horas": 12}, {"cada_horas": 100}])

    def horas(id):
        t = uno(conn, "SELECT proxima_ficha p FROM anuncios WHERE id_externo=?", id)["p"]
        return round((datetime.fromisoformat(t) - AHORA).total_seconds() / 3600)

    obs(conn, m, ACTIVO, id="joven")
    obs(conn, m, ACTIVO, dias=10, id="viejo")
    obs(conn, m, ACTIVO, id="viejo")
    assert (horas("joven"), horas("viejo")) == (12, 100)
    assert not bd.fichas_pendientes(conn, m)
    obs(conn, m, ACTIVO, "busqueda", dias=1, id="nuevo")
    obs(conn, m, ACTIVO, "busqueda", id="viejo")  # sin cambios: no adelanta la visita
    obs(conn, m, ACTIVO | {"precio": 50.0}, "busqueda", id="joven")
    bd.anotar_aviso(conn, m, "viejo", "u/viejo", {"tipo": "vendido", "texto": "x", "fecha": None})
    assert [f["id_externo"] for f in bd.fichas_pendientes(conn, m)] == ["viejo", "nuevo", "joven"]
    obs(conn, m, ACTIVO | {"estado": "vendido"}, id="viejo")
    bd.posponer(conn, m, uno(conn, "SELECT id FROM anuncios WHERE id_externo='nuevo'")["id"])
    assert [f["id_externo"] for f in bd.fichas_pendientes(conn, m)] == ["joven"]


def test_avisos_sin_repetir(conn, mercado):
    m = mercado()

    def aviso(texto, dias):
        f = None if dias is None else bd.iso(AHORA - timedelta(days=dias))
        return bd.anotar_aviso(conn, m, "1", "u", {"tipo": "bajada_precio", "texto": texto, "fecha": f})

    assert aviso("baja a 50 €", 5) and not aviso("baja a 50 €", 4)
    assert aviso("baja a 40 €", 4) and aviso("baja a 50 €", 1)
    assert aviso("sin fecha", None) and not aviso("sin fecha", None)


def test_ventas_usa_la_fecha_del_aviso(conn, mercado):
    m = mercado()
    obs(conn, m, ACTIVO | {"fecha_subida": bd.iso(AHORA - timedelta(days=10))}, dias=9)
    bd.anotar_aviso(conn, m, "1", "u", {"tipo": "vendido", "texto": "x",
                                        "fecha": bd.iso(AHORA - timedelta(days=3))})
    assert uno(conn, "SELECT count(*) n FROM ventas")["n"] == 0  # hasta que la ficha lo confirme
    obs(conn, m, {"titulo": "Seiko 5", "estado": "vendido"})
    v = uno(conn, "SELECT * FROM ventas")
    assert (round(v["dias_hasta_venta"], 2), v["ultimo_precio_pedido"]) == (7, 85)
    obs(conn, m, ACTIVO, id="2")
    obs(conn, m, {"estado": "retirado"}, id="2")
    assert uno(conn, "SELECT count(*) n FROM ventas")["n"] == 1  # retirado no es vendido


def test_freno(conn, mercado):
    esperas = []
    f = Freno(conn, mercado(ritmo={"segundos": 30, "max_dia": 2}, minutos_entre={"busqueda": 60}),
              dormir=esperas.append)
    assert f.toca("busqueda")
    f.pedir("busqueda")
    assert not f.toca("busqueda") and f.toca("ficha")
    f.pedir("ficha")
    assert len(esperas) == 1 and 29 < esperas[0] <= 30
    with pytest.raises(LimiteAlcanzado):
        f.pedir("ficha")


def test_copia_diaria(conn, mercado):
    obs(conn, mercado(), ACTIVO)
    copia = bd.copia_diaria(conn, conservar=2)
    assert sqlite3.connect(copia).execute("SELECT count(*) FROM observaciones").fetchone()[0] == 1
    assert bd.copia_diaria(conn) is None  # una al día
    for dia in ("2020-01-01", "2020-01-02"):
        (copia.parent / f"ojeador-{dia}.db").touch()
    copia.unlink()
    bd.copia_diaria(conn, conservar=2)
    assert sorted(f.name for f in copia.parent.iterdir()) == ["ojeador-2020-01-02.db", copia.name]
    assert json.loads(uno(conn, "SELECT datos FROM anuncios")["datos"]) == ACTIVO

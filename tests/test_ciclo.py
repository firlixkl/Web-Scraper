import sqlite3

import pytest

from ojeador import bd, ciclo, conectores
from ojeador.config import RAIZ, Config, ConfigExtraccion, ConfigMercado, ErrorConfig, leer
from ojeador.modelo import Anuncio
from ojeador.ritmo import Bloqueado, LimiteAlcanzado, Ritmo


def ejemplo(**k):
    return ConfigMercado("ejemplo", activo=True, **{
        "segundos_entre_consultas": 0, "horas_entre_revisiones": 0, **k})


def uno(conn, sql, *p):
    return conn.execute(sql, p).fetchone()


def test_historico_completo(conn):
    n = ciclo.mercado(conn, ejemplo())
    assert n == {"nuevos": 6, "vistos": 6, "revisados": 5, "retirados": 1, "sin_datos": 0}
    e1 = uno(conn, "SELECT * FROM anuncios WHERE id_externo='e1'")
    assert (e1["estado"], float(e1["precio"])) == ("vendido", 70)
    assert "pepe@" not in e1["descripcion"]
    capturas = conn.execute(
        "SELECT * FROM capturas WHERE anuncio_id=? ORDER BY id", (e1["id"],)).fetchall()
    assert [(float(c["precio"]), c["estado"], c["favoritos"]) for c in capturas] == [
        (85, "activo", 4), (70, "vendido", 9)]
    # El texto solo se repite si cambia.
    assert capturas[0]["titulo"] and capturas[1]["titulo"] is None
    # Retirado no cuenta como venta.
    ventas = conn.execute("SELECT * FROM ventas").fetchall()
    assert [(v["anuncio_id"], float(v["ultimo_precio_pedido"])) for v in ventas] == [(e1["id"], 70)]


def test_el_historico_no_se_toca(conn):
    ciclo.mercado(conn, ejemplo(), seguir=False)
    for sql in ("UPDATE capturas SET precio=1", "DELETE FROM capturas"):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(sql)


def test_campos_configurables(conn):
    ciclo.mercado(conn, ejemplo(campos=["fotos"]), seguir=False)
    assert uno(conn, "SELECT count(*) n FROM anuncios WHERE descripcion IS NOT NULL OR ciudad IS NOT NULL")["n"] == 0
    assert uno(conn, "SELECT count(*) n FROM capturas WHERE favoritos IS NOT NULL OR descripcion IS NOT NULL")["n"] == 0
    with pytest.raises(ErrorConfig):
        ejemplo(campos=["telefono"])


def test_ritmo_espera_y_tope(conn):
    esperas = []
    r = Ritmo(conn, ejemplo(segundos_entre_consultas=30, max_consultas_dia=2), dormir=esperas.append)
    r.pedir("busqueda")
    r.pedir("busqueda")
    assert len(esperas) == 1 and 29 < esperas[0] <= 30
    with pytest.raises(LimiteAlcanzado):
        r.pedir("busqueda")


def test_un_bloqueo_para_todo(conn, monkeypatch):
    class Rechaza:
        def __init__(self, ritmo): self.ritmo = ritmo
        def buscar(self):
            self.ritmo.pedir("busqueda")
            raise Bloqueado("403")
            yield
        def cerrar(self): pass

    monkeypatch.setattr(conectores, "crear", lambda m, r: Rechaza(r))
    ciclo.mercado(conn, ejemplo())
    ciclo.mercado(conn, ejemplo())  # en pausa: no llega a consultar
    assert uno(conn, "SELECT count(*) n FROM consultas")["n"] == 1


def test_un_solo_proceso_por_mercado(conn):
    with bd.en_exclusiva("ejemplo"):
        with pytest.raises(RuntimeError):
            ciclo.mercado(conn, ejemplo())


def test_una_revision_incompleta_no_borra_datos(conn):
    a = dict(plataforma="x", id_externo="1", titulo="t", url="u")
    assert bd.guardar(conn, Anuncio(**a, precio=10, descripcion="d", fotos=["f"], envio=True), "busqueda")
    assert not bd.guardar(conn, Anuncio(**a, precio=None), "seguimiento")
    f = uno(conn, "SELECT * FROM anuncios")
    assert (float(f["precio"]), f["descripcion"], f["fotos"], f["envio"]) == (10, "d", '["f"]', 1)


def test_ciclo_completo_con_config_de_ejemplo(conn):
    cfg = leer(RAIZ / "config.ejemplo.yaml")
    assert [m.nombre for m in cfg.mercados.values() if m.activo] == ["ejemplo"]
    assert cfg.mercados["vinted"].segundos_entre_consultas == 20
    ciclo.completo(conn, cfg)
    assert uno(conn, "SELECT count(*) n FROM extracciones")["n"] == 6


def test_un_mercado_que_falla_no_detiene_el_resto(conn):
    cfg = Config({"ebay": ConfigMercado("ebay", activo=True), "ejemplo": ejemplo()},
                 ConfigExtraccion())
    ciclo.completo(conn, cfg)
    assert uno(conn, "SELECT count(*) n FROM anuncios")["n"] == 6


def test_copia_diaria(conn):
    ciclo.mercado(conn, ejemplo(), seguir=False)
    copia = bd.copia_diaria(conn, conservar=2)
    assert sqlite3.connect(copia).execute("SELECT count(*) FROM capturas").fetchone()[0] == 6
    assert bd.copia_diaria(conn) is None  # una al día
    for dia in ("2020-01-01", "2020-01-02"):
        (copia.parent / f"ojeador-{dia}.db").touch()
    copia.unlink()
    bd.copia_diaria(conn, conservar=2)
    assert sorted(f.name for f in copia.parent.iterdir()) == ["ojeador-2020-01-02.db", copia.name]

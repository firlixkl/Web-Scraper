import pytest

from ojeador import config, fuentes
from ojeador.config import ErrorConfig


def test_config_de_ejemplo():
    c = config.leer(config.RAIZ / "config.ejemplo.yaml")
    assert not any(m.activo for m in c.mercados.values())
    v, w = c.mercados["vinted"], c.mercados["wallapop"]
    assert v.fuentes == ["avisos", "busqueda", "ficha"] and v.sesion and w.fuentes == ["busqueda", "ficha"]
    assert (v.ritmo.segundos, w.ritmo.segundos) == (20, 15)
    assert v.id_de("https://www.vinted.es/items/1234567890-seiko?x=1") == "1234567890"
    assert w.id_de("https://es.wallapop.com/item/seiko-1234567890") == "1234567890"


def test_los_ajustes_mandan_sobre_la_descripcion():
    m = config.mercado("vinted", {"campos": {"ciudad": None, "titulo": {"selector": "h2"}}})
    assert "ciudad" not in m.campos and m.campos["titulo"]["selector"] == "h2" and "precio" in m.campos


@pytest.mark.parametrize("ajustes", [
    {"fuentes": ["telepatia"]}, {"inventada": 1}, {"ritmo": {"prisa": 1}},
    {"favoritos_dia": 5},  # sin sesión
    {"campos": {"x": {"tipo": "texto"}}}, {"campos": {"x": {"selector": "a", "tipo": "raro"}}},
    {"cadencia": [{"hasta_dias": 2, "cada_horas": 1}]}])
def test_errores_claros(ajustes):
    with pytest.raises(ErrorConfig, match="vinted"):
        config.mercado("vinted", ajustes)


def test_wallapop_no_tiene_avisos_descritos():
    with pytest.raises(ErrorConfig, match="panel"):
        config.mercado("wallapop", {"fuentes": ["avisos"]})


def test_mercado_nuevo_solo_con_un_archivo(tmp_path, monkeypatch):
    (tmp_path / "mercados").mkdir()
    (tmp_path / "mercados" / "otro.yaml").write_text("""
web: https://otro.example
enlace: /anuncio/
id: '(\\d+)$'
estados: {vendido: [Fuera]}
campos: {titulo: {selector: h1}, color: {etiqueta: Color}}
""")
    monkeypatch.setattr(config, "RAIZ", tmp_path)
    assert config.mercado("otro").id_de("/anuncio/a-77") == "77"
    with pytest.raises(ErrorConfig):
        config.mercado("ebay")


def test_fuente_nueva(monkeypatch):
    monkeypatch.setitem(fuentes.FUENTES, "movil", lambda conn, m, nav: {})
    assert config.mercado("wallapop", {"fuentes": ["movil"]}).fuentes == ["movil"]


@pytest.mark.parametrize("valor, franja", [("[30, 135]", (30, 135)), ("45", (45, 45))])
def test_descanso_entre_rondas(tmp_path, valor, franja):
    (tmp_path / "c.yaml").write_text(f"minutos_entre_rondas: {valor}")
    assert config.leer(tmp_path / "c.yaml").minutos_entre_rondas == franja


@pytest.mark.parametrize("valor", ["[135, 30]", "[30]", "0", "pronto"])
def test_descanso_mal_escrito(tmp_path, valor):
    (tmp_path / "c.yaml").write_text(f"minutos_entre_rondas: {valor}")
    with pytest.raises(ErrorConfig, match="minutos_entre_rondas"):
        config.leer(tmp_path / "c.yaml")


def test_descansos_al_azar_dentro_de_la_franja(monkeypatch, conn):
    from ojeador import __main__ as principal

    esperas = []

    def dormir(s):
        esperas.append(s / 60)
        if len(esperas) == 200:
            raise KeyboardInterrupt

    monkeypatch.setattr(principal.ronda, "completa", lambda *a: None)
    monkeypatch.setattr(principal.time, "sleep", dormir)
    with pytest.raises(KeyboardInterrupt):
        principal.servicio(config.RAIZ / "config.ejemplo.yaml")
    assert 30 <= min(esperas) < 50 and 115 < max(esperas) <= 135


def test_chromium_del_sistema(monkeypatch):
    from types import SimpleNamespace

    from ojeador import navegador

    pw = SimpleNamespace(chromium=SimpleNamespace(executable_path="/no/existe"))
    monkeypatch.delenv("CHROMIUM_RUTA", raising=False)
    monkeypatch.setattr(navegador.shutil, "which", lambda _: "/usr/bin/chromium")
    assert navegador._ruta_chromium(pw) == "/usr/bin/chromium"
    pw.chromium.executable_path = __file__  # el de Playwright, si está, tiene preferencia
    assert navegador._ruta_chromium(pw) is None
    monkeypatch.setenv("CHROMIUM_RUTA", "/otro")
    assert navegador._ruta_chromium(pw) == "/otro"

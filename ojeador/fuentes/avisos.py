"""Lee el panel de avisos. Cada aviso adelanta la visita a la ficha de su anuncio."""

from .. import bd, lectura


def captar(conn, m, nav) -> dict:
    n = {"avisos": 0}
    for t in nav.enlaces("avisos", m.avisos["url"], m.avisos.get("clic", "")):
        n["avisos"] += bd.anotar_aviso(conn, m, m.id_de(t["url"]), t["url"], lectura.aviso(m, t))
    return n

"""
Consultas del panel web (api.py) y del bot de Telegram sobre la base común.

La recogida de datos está en el paquete `ojeador`. Aquí se mantienen los nombres de
columna que ya usaban el panel y el bot.
"""

import json
from datetime import datetime
from zoneinfo import ZoneInfo

from ojeador import bd

_MADRID = ZoneInfo("Europe/Madrid")
_ORDENES = {
    "precio": "precio ASC NULLS LAST",
    "precio_desc": "precio DESC NULLS LAST",
    "fecha_scrapeado": "ultima_vez DESC",
    "fecha_publicacion": "fecha_subida DESC NULLS LAST",
    "titulo": "titulo ASC",
}


def _fecha(v):
    return datetime.fromisoformat(v).astimezone(_MADRID).strftime("%Y-%m-%d %H:%M") if v else None


def _fila(f) -> dict:
    datos = json.loads(f["datos"])
    return {
        "id": f["id"],
        "id_externo": f["id_externo"],
        "plataforma": f["plataforma"],
        "titulo": f["titulo"],
        "descripcion": f["descripcion"],
        "precio": f["precio"],
        "fotos": json.dumps(datos.get("fotos", [])),
        "url": f["url"],
        "favorito": f["favorito"],
        "favorito_precio_inicial": f["favorito_precio_inicial"],
        "favorito_estado_inicial": f["favorito_estado_inicial"],
        "ciudad": datos.get("ciudad"),
        "envio": int(bool(datos.get("envio"))),
        "estado": f["estado"],
        "termino_busqueda": f["busqueda"],
        "fecha_publicacion": _fecha(f["fecha_subida"]),
        "fecha_scrapeado": _fecha(f["ultima_vez"]),
        "fecha_primera_vez": _fecha(f["primera_vez"]),
        "nuevo": int(not f["notificado"]),
    }


def inicializar() -> None:
    with bd.conectar():
        pass


def obtener_anuncios(plataforma=None, precio_max=None, precio_min=None, solo_activos=True,
                     favorito=None, orden="precio", limite=200) -> list[dict]:
    condiciones, params = ["NOT oculto", "titulo IS NOT NULL"], []
    if solo_activos:
        condiciones.append("estado = 'activo'")
    for sql, valor in (("plataforma = ?", plataforma), ("precio >= ?", precio_min),
                       ("precio <= ?", precio_max)):
        if valor is not None:
            condiciones.append(sql)
            params.append(valor)
    if favorito in (0, 1):
        condiciones.append("favorito = ?")
        params.append(favorito)
    sql = (f"SELECT * FROM anuncios WHERE {' AND '.join(condiciones)} "
           f"ORDER BY {_ORDENES.get(orden, _ORDENES['precio'])}, id LIMIT ?")
    with bd.conectar() as conn:
        return [_fila(f) for f in conn.execute(sql, (*params, limite))]


def obtener_anuncio(anuncio_id: int) -> dict | None:
    with bd.conectar() as conn:
        f = conn.execute("SELECT * FROM anuncios WHERE id=? AND NOT oculto", (anuncio_id,)).fetchone()
    return _fila(f) if f else None


def obtener_nuevos(limite: int = 20) -> list[dict]:
    """Anuncios activos que el bot aún no ha enviado."""
    with bd.conectar() as conn:
        return [_fila(f) for f in conn.execute(
            """SELECT * FROM anuncios WHERE NOT notificado AND NOT oculto AND estado='activo'
               ORDER BY primera_vez, id LIMIT ?""", (limite,))]


def marcar_notificado(anuncio_id: int) -> None:
    with bd.conectar() as conn:
        conn.execute("UPDATE anuncios SET notificado=1 WHERE id=?", (anuncio_id,))


def alternar_favorito(anuncio_id: int) -> bool | None:
    """Devuelve el nuevo valor, o None si el anuncio no existe."""
    with bd.conectar() as conn:
        f = conn.execute(
            """UPDATE anuncios SET favorito = NOT favorito,
                   favorito_precio_inicial = CASE WHEN favorito THEN NULL ELSE precio END,
                   favorito_estado_inicial = CASE WHEN favorito THEN NULL ELSE estado END
               WHERE id=? AND NOT oculto RETURNING favorito""", (anuncio_id,)).fetchone()
    return bool(f["favorito"]) if f else None


def ocultar_anuncio(anuncio_id: int) -> bool:
    """Lo quita del panel y del bot. El histórico se conserva para los datasets."""
    with bd.conectar() as conn:
        return conn.execute("UPDATE anuncios SET oculto=1 WHERE id=? AND NOT oculto",
                            (anuncio_id,)).rowcount > 0


def estadisticas() -> dict:
    with bd.conectar() as conn:
        f = conn.execute(
            """SELECT count(*) AS total,
                      count(*) FILTER (WHERE estado='activo') AS activos,
                      count(*) FILTER (WHERE estado='vendido') AS vendidos,
                      count(*) FILTER (WHERE favorito) AS favoritos,
                      count(*) FILTER (WHERE NOT notificado) AS sin_notificar,
                      round(COALESCE(avg(precio) FILTER (WHERE estado='activo'), 0), 2)
                          AS precio_medio
               FROM anuncios WHERE NOT oculto""").fetchone()
    return dict(f)

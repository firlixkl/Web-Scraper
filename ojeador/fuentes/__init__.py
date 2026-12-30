"""
Las formas de captar datos. Todas hablan con la base de la misma manera, así que un
mercado puede usar unas u otras (`fuentes` en config.yaml).

Para añadir una: una función que reciba (conn, mercado, navegador) y devuelva un
recuento, apuntada en FUENTES. Podría leer una API oficial o los avisos de un móvil.
"""

from .avisos import captar as avisos
from .busqueda import captar as busqueda
from .ficha import captar as ficha

# En orden de ejecución: los avisos y la búsqueda dicen qué fichas visitar.
FUENTES = {"avisos": avisos, "busqueda": busqueda, "ficha": ficha}

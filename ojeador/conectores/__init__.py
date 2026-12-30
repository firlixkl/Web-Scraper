"""Un conector por mercado. Para añadir otro: crea su archivo y apúntalo aquí."""

from typing import Iterable, Protocol

from ..config import ConfigMercado, ErrorConfig
from ..modelo import Anuncio
from ..ritmo import Ritmo


class Conector(Protocol):
    """Traduce un mercado al formato común. No sabe nada de la base de datos."""

    def buscar(self) -> Iterable[Anuncio]:
        """Anuncios de las búsquedas configuradas."""

    def revisar(self, id_externo: str, url: str) -> Anuncio | None:
        """Estado actual de un anuncio; None si ya no existe."""

    def cerrar(self) -> None: ...


def crear(m: ConfigMercado, ritmo: Ritmo) -> Conector:
    if m.nombre == "ejemplo":
        from .ejemplo import ConectorEjemplo

        return ConectorEjemplo(m, ritmo)
    if m.nombre in ("wallapop", "vinted"):
        from .web import ConectorWeb

        return ConectorWeb(m, ritmo)
    raise ErrorConfig(f"No hay conector para el mercado '{m.nombre}'")

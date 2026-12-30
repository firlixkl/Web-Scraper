"""Formato común al que cada conector convierte sus anuncios."""

import re
from dataclasses import dataclass, field
from datetime import datetime

ACTIVO = "activo"
RESERVADO = "reservado"
VENDIDO = "vendido"
RETIRADO = "retirado"  # ya no existe, sin prueba de que se vendiera
DESCONOCIDO = "desconocido"  # la revisión no permitió saberlo

# Datos que se pueden dejar de recoger desde la configuración (`campos`).
CAMPOS_OPCIONALES = ("descripcion", "fotos", "ciudad", "favoritos", "visitas")

_CORREO = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_TELEFONO = re.compile(r"(?<![\w-])(?:(?:\+|00)34[\s.-]?)?[6789]\d{2}(?:[\s.-]?\d{3}){2}(?![\w-])")


def quitar_contacto(texto: str | None) -> str | None:
    """Tapa correos y teléfonos españoles que el vendedor escriba en el texto."""
    if not texto:
        return texto
    return _TELEFONO.sub("[teléfono]", _CORREO.sub("[correo]", texto))


@dataclass
class Anuncio:
    plataforma: str
    id_externo: str
    titulo: str
    url: str
    precio: float | None
    moneda: str = "EUR"
    estado: str = ACTIVO
    descripcion: str | None = None
    fotos: list[str] = field(default_factory=list)
    ciudad: str | None = None
    envio: bool | None = None
    favoritos: int | None = None
    visitas: int | None = None
    termino_busqueda: str | None = None
    fecha_publicacion: datetime | None = None
    # Viene de un listado: falta visitar su ficha.
    parcial: bool = False

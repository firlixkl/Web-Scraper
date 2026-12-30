"""Mercado inventado que lee ejemplos/anuncios.yaml. No sale a internet."""

from datetime import datetime, timezone
from pathlib import Path

import yaml

from ..config import RAIZ, ConfigMercado
from ..modelo import Anuncio
from ..ritmo import Ritmo


class ConectorEjemplo:
    def __init__(self, m: ConfigMercado, ritmo: Ritmo):
        self.m, self.ritmo = m, ritmo
        archivo = Path(m.opciones.get("archivo", RAIZ / "ejemplos" / "anuncios.yaml"))
        self.datos = yaml.safe_load(archivo.read_text(encoding="utf-8"))

    def _anuncio(self, d: dict, **cambios) -> Anuncio:
        datos = {k: v for k, v in d.items() if k != "seguimiento"} | cambios
        return Anuncio(
            plataforma="ejemplo",
            url=f"https://example.com/{d['id_externo']}",
            fecha_publicacion=datetime(2026, 12, 1, tzinfo=timezone.utc),
            **datos,
        )

    def buscar(self):
        self.ritmo.pedir("busqueda")
        return [self._anuncio(d) for d in self.datos]

    def revisar(self, id_externo, url):
        self.ritmo.pedir("seguimiento")
        d = next((d for d in self.datos if d["id_externo"] == id_externo), None)
        if d is None or d.get("seguimiento") == "borrado":
            return None
        return self._anuncio(d, **(d.get("seguimiento") or {}))

    def cerrar(self):
        pass

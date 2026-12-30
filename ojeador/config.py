"""Lectura de config.yaml y de las variables de entorno."""

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import load_dotenv

from .modelo import CAMPOS_OPCIONALES

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")


class ErrorConfig(ValueError):
    pass


@dataclass
class ConfigMercado:
    nombre: str
    activo: bool = False
    terminos: list[str] = field(default_factory=list)
    campos: list[str] = field(default_factory=lambda: list(CAMPOS_OPCIONALES))
    segundos_entre_consultas: float = 30
    max_consultas_dia: int = 100
    horas_pausa_si_bloqueo: float = 24
    horas_entre_revisiones: float = 24
    max_revisiones_por_ciclo: int = 50
    # Opciones propias de cada conector.
    opciones: dict = field(default_factory=dict)

    def __post_init__(self):
        sobran = set(self.campos) - set(CAMPOS_OPCIONALES)
        if sobran:
            raise ErrorConfig(f"{self.nombre}: campos desconocidos {sorted(sobran)}")
        if self.segundos_entre_consultas < 0 or self.max_consultas_dia < 0:
            raise ErrorConfig(f"{self.nombre}: los límites no pueden ser negativos")


@dataclass
class ConfigExtraccion:
    metodo: str = "reglas"  # "reglas" (sin coste) o "claude"
    modelo: str = "claude-opus-5-6"
    confianza_minima: float = 0.7
    max_por_ciclo: int = 200

    def __post_init__(self):
        if self.metodo not in ("reglas", "claude"):
            raise ErrorConfig(f"extraccion.metodo no válido: {self.metodo}")


@dataclass
class Config:
    mercados: dict[str, ConfigMercado]
    extraccion: ConfigExtraccion


def _crear(clase, datos: dict, donde: str, **extra):
    try:
        return clase(**extra, **(datos or {}))
    except TypeError as e:
        raise ErrorConfig(f"Opción no reconocida en {donde}: {e}") from e


def leer(ruta: str | Path | None = None) -> Config:
    ruta = Path(ruta or os.getenv("OJEADOR_CONFIG") or RAIZ / "config.yaml")
    if not ruta.exists():
        raise ErrorConfig(f"No existe {ruta}. Copia config.ejemplo.yaml a config.yaml.")
    datos = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
    return Config(
        mercados={
            n: _crear(ConfigMercado, m, f"mercados.{n}", nombre=n)
            for n, m in (datos.get("mercados") or {}).items()
        },
        extraccion=_crear(ConfigExtraccion, datos.get("extraccion"), "extraccion"),
    )


def ruta_bd() -> Path:
    return Path(os.getenv("OJEADOR_BD") or RAIZ / "datos" / "ojeador.db")

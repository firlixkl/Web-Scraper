"""Une la descripción de cada mercado (mercados/*.yaml) con los ajustes de config.yaml."""

import os
import re
from dataclasses import dataclass, field, fields
from pathlib import Path

import yaml
from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")

TIPOS = ("texto", "entero", "precio", "fecha", "imagenes")


class ErrorConfig(ValueError):
    pass


@dataclass
class Ritmo:
    segundos: float = 20
    max_dia: int = 700
    horas_pausa_si_bloqueo: float = 24


@dataclass
class Mercado:
    nombre: str
    web: str
    enlace: str
    id: str
    estados: dict[str, list[str]]
    campos: dict[str, dict]
    activo: bool = False
    sesion: bool = False
    sesion_iniciada: str = ""
    fuentes: list[str] = field(default_factory=lambda: ["busqueda", "ficha"])
    busqueda: dict = field(default_factory=dict)
    avisos: dict = field(default_factory=dict)
    favorito: dict = field(default_factory=dict)
    favoritos_dia: int = 0
    busquedas: list[str] = field(default_factory=list)
    minutos_entre: dict = field(default_factory=dict)
    ritmo: Ritmo = field(default_factory=Ritmo)
    fichas_por_ronda: int = 25
    cadencia: list[dict] = field(default_factory=lambda: [{"cada_horas": 48}])
    segundos_de_carga: float = 6

    def __post_init__(self):
        from .fuentes import FUENTES

        def exigir(bien, que):
            if not bien:
                raise ErrorConfig(f"{self.nombre}: {que}")

        for f in self.fuentes:
            exigir(f in FUENTES, f"no existe la fuente '{f}' (hay {', '.join(FUENTES)})")
        exigir("avisos" not in self.fuentes or self.avisos.get("url"),
               "usa la fuente 'avisos', pero no describe su panel")
        exigir(not self.favoritos_dia or (self.sesion and {"boton", "marcado"} <= set(self.favorito)),
               "para dar favoritos hacen falta la sesión y los selectores de `favorito`")
        exigir(set(self.estados) <= {"activo", "reservado", "vendido"}, "hay estados desconocidos")
        exigir(self.cadencia and "hasta_dias" not in self.cadencia[-1],
               "el último tramo de la cadencia no lleva hasta_dias")
        self.campos = {n: c for n, c in self.campos.items() if c}
        for n, c in self.campos.items():
            exigir(sum(k in c for k in ("selector", "etiqueta", "patron")) == 1,
                   f"el campo '{n}' necesita un selector, una etiqueta o un patrón")
            exigir(c.get("tipo", "texto") in TIPOS, f"el campo '{n}' tiene un tipo desconocido")
            if "patron" in c:
                exigir(re.compile(c["patron"]).groups >= 1, f"el patrón de '{n}' necesita un grupo")

    def id_de(self, url: str) -> str:
        """El número de la dirección, que no cambia aunque cambie el título."""
        slug = url.split("?")[0].split("#")[0].rstrip("/").rsplit("/", 1)[-1]
        m = re.search(self.id, slug)
        return m[1] if m else slug


@dataclass
class Extraccion:
    metodo: str = "reglas"  # "reglas" (sin coste) o "claude"
    modelo: str = "claude-opus-5-6"
    confianza_minima: float = 0.7
    max_por_ronda: int = 200

    def __post_init__(self):
        if self.metodo not in ("reglas", "claude"):
            raise ErrorConfig(f"extraccion.metodo no válido: {self.metodo}")


@dataclass
class Config:
    mercados: dict[str, Mercado]
    extraccion: Extraccion
    minutos_entre_rondas: tuple[float, float] = (30, 135)  # se sortea entre los dos


def _unir(base: dict, encima: dict) -> dict:
    r = dict(base)
    for k, v in encima.items():
        r[k] = _unir(r[k], v) if isinstance(v, dict) and isinstance(r.get(k), dict) else v
    return r


def _crear(clase, datos: dict, donde: str):
    sobran = set(datos) - {f.name for f in fields(clase)}
    if sobran:
        raise ErrorConfig(f"{donde}: opciones desconocidas {', '.join(sorted(sobran))}")
    try:
        return clase(**datos)
    except TypeError as e:
        raise ErrorConfig(f"{donde}: {e}") from e


def mercado(nombre: str, ajustes: dict | None = None) -> Mercado:
    archivo = RAIZ / "mercados" / f"{nombre}.yaml"
    if not archivo.exists():
        raise ErrorConfig(f"Falta mercados/{nombre}.yaml, que describe cómo leer ese mercado")
    datos = _unir(yaml.safe_load(archivo.read_text(encoding="utf-8")), ajustes or {})
    datos["ritmo"] = _crear(Ritmo, datos.get("ritmo") or {}, f"{nombre}.ritmo")
    return _crear(Mercado, {**datos, "nombre": nombre}, nombre)


def _franja(v) -> tuple[float, float]:
    """[mínimo, máximo], o un solo número para una espera fija."""
    try:
        minimo, maximo = map(float, v if isinstance(v, list) else [v, v])
    except (TypeError, ValueError):
        minimo = maximo = 0
    if not 1 <= minimo <= maximo:
        raise ErrorConfig("minutos_entre_rondas: pon [mínimo, máximo] en minutos, por ejemplo [30, 135]")
    return minimo, maximo


def leer(ruta: str | Path | None = None) -> Config:
    ruta = Path(ruta or os.getenv("OJEADOR_CONFIG") or RAIZ / "config.yaml")
    if not ruta.exists():
        raise ErrorConfig(f"No existe {ruta}. Copia config.ejemplo.yaml a config.yaml.")
    datos = yaml.safe_load(ruta.read_text(encoding="utf-8")) or {}
    return Config(
        mercados={n: mercado(n, m) for n, m in (datos.get("mercados") or {}).items()},
        extraccion=_crear(Extraccion, datos.get("extraccion") or {}, "extraccion"),
        minutos_entre_rondas=_franja(datos.get("minutos_entre_rondas", [30, 135])),
    )


def ruta_bd() -> Path:
    return Path(os.getenv("OJEADOR_BD") or RAIZ / "datos" / "ojeador.db")

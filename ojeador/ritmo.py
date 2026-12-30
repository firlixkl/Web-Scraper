"""Freno común: espera entre consultas, tope diario y pausa tras un bloqueo."""

import sqlite3
import time
from datetime import datetime, timezone

from .bd import hace, iso
from .config import ConfigMercado


class LimiteAlcanzado(Exception):
    """No se puede consultar más por ahora. El ciclo termina sin insistir."""


class Bloqueado(Exception):
    """El mercado ha rechazado la consulta (401, 403, 429 o un captcha)."""


class Ritmo:
    def __init__(self, conn: sqlite3.Connection, mercado: ConfigMercado, dormir=time.sleep):
        self.conn, self.m, self.dormir = conn, mercado, dormir

    def pedir(self, tipo: str) -> None:
        """Llamar antes de cada consulta: espera su turno y la deja anotada."""
        f = self.conn.execute(
            """SELECT count(*) FILTER (WHERE momento > ?) AS hoy, max(momento) AS ultima,
                      count(*) FILTER (WHERE bloqueada AND momento > ?) AS bloqueos
               FROM consultas WHERE plataforma=?""",
            (hace(hours=24), hace(hours=self.m.horas_pausa_si_bloqueo), self.m.nombre),
        ).fetchone()
        if f["bloqueos"]:
            raise LimiteAlcanzado(f"{self.m.nombre}: en pausa tras un bloqueo del mercado")
        if f["hoy"] >= self.m.max_consultas_dia:
            raise LimiteAlcanzado(f"{self.m.nombre}: tope de {self.m.max_consultas_dia} consultas en 24 h")
        if f["ultima"]:
            pasados = datetime.now(timezone.utc) - datetime.fromisoformat(f["ultima"])
            espera = self.m.segundos_entre_consultas - pasados.total_seconds()
            if espera > 0:
                self.dormir(espera)
        with self.conn:
            self.conn.execute("INSERT INTO consultas (plataforma, momento, tipo) VALUES (?,?,?)",
                              (self.m.nombre, iso(), tipo))

    def anotar_bloqueo(self) -> None:
        with self.conn:
            self.conn.execute(
                """UPDATE consultas SET bloqueada=1
                   WHERE id=(SELECT max(id) FROM consultas WHERE plataforma=?)""", (self.m.nombre,))

"""Freno común: espera entre consultas, tope diario y pausa tras un bloqueo."""

import sqlite3
import time
from datetime import datetime, timezone

from .bd import hace, iso
from .config import Mercado


class LimiteAlcanzado(Exception):
    """No se puede consultar más por ahora. La ronda termina sin insistir."""


class Bloqueado(Exception):
    """El mercado ha rechazado la consulta (401, 403, 429 o un captcha)."""


class Freno:
    def __init__(self, conn: sqlite3.Connection, m: Mercado, dormir=time.sleep):
        self.conn, self.m, self.r, self.dormir = conn, m, m.ritmo, dormir

    def pedir(self, tipo: str) -> None:
        """Llamar antes de cada consulta: espera su turno y la deja anotada."""
        f = self.conn.execute(
            """SELECT count(*) FILTER (WHERE momento > ?) AS hoy, max(momento) AS ultima,
                      count(*) FILTER (WHERE bloqueada AND momento > ?) AS bloqueos
               FROM consultas WHERE plataforma=?""",
            (hace(hours=24), hace(hours=self.r.horas_pausa_si_bloqueo), self.m.nombre),
        ).fetchone()
        if f["bloqueos"]:
            raise LimiteAlcanzado(f"{self.m.nombre}: en pausa tras un bloqueo del mercado")
        if f["hoy"] >= self.r.max_dia:
            raise LimiteAlcanzado(f"{self.m.nombre}: tope de {self.r.max_dia} consultas en 24 h")
        if f["ultima"]:
            pasados = datetime.now(timezone.utc) - datetime.fromisoformat(f["ultima"])
            espera = self.r.segundos - pasados.total_seconds()
            if espera > 0:
                self.dormir(espera)
        with self.conn:
            self.conn.execute("INSERT INTO consultas (plataforma, momento, tipo) VALUES (?,?,?)",
                              (self.m.nombre, iso(), tipo))

    def toca(self, tipo: str) -> bool:
        """Si ya ha pasado el tiempo configurado desde la última vez."""
        minutos = self.m.minutos_entre.get(tipo, 0)
        return not self.conn.execute(
            "SELECT 1 FROM consultas WHERE plataforma=? AND tipo=? AND momento > ? LIMIT 1",
            (self.m.nombre, tipo, hace(minutes=minutos))).fetchone()

    def hoy(self, tipo: str) -> int:
        return self.conn.execute(
            "SELECT count(*) FROM consultas WHERE plataforma=? AND tipo=? AND momento > ?",
            (self.m.nombre, tipo, hace(hours=24))).fetchone()[0]

    def anotar_bloqueo(self) -> None:
        with self.conn:
            self.conn.execute(
                """UPDATE consultas SET bloqueada=1
                   WHERE id=(SELECT max(id) FROM consultas WHERE plataforma=?)""", (self.m.nombre,))

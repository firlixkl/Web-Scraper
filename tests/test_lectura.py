from datetime import datetime, timezone

import pytest

from ojeador import config
from ojeador.lectura import aviso, campo, entero, fecha, precio, quitar_contacto

AHORA = datetime(2026, 12, 30, 12, tzinfo=timezone.utc)


@pytest.mark.parametrize("texto,esperado", [
    ("hace 3 horas", "2026-12-30T09:00"), ("Hace una hora", "2026-12-30T11:00"),
    ("hace unos segundos", "2026-12-30T11:59"), ("ahora mismo", "2026-12-30T12:00"),
    ("ayer", "2026-12-29T12:00"), ("hace 2 días", "2026-12-28T12:00"),
    ("12 dic 2026", "2026-12-12T00:00"), ("3 de enero de 2026", "2026-01-03T00:00"),
    ("05/11/2026", "2026-11-05T00:00"), ("32/13/2026", None), ("Muy bueno", None),
])
def test_fecha(texto, esperado):
    assert fecha(texto, AHORA) == (esperado and esperado + "+00:00")


def test_numeros():
    assert [precio(t) for t in ("85 €", "1.085,50€", "12500 €", "gratis")] == [85, 1085.5, 12500, None]
    assert [entero(t) for t in ("7 personas", "1.204", "ninguna")] == [7, 1204, None]


def test_quitar_contacto():
    assert quitar_contacto("Llama al 612 345 678 o a@b.es") == "Llama al [teléfono] o [correo]"
    for referencia in ("Seiko 6139-6002", "Seiko 7009-876A", "Omega 166.010"):
        assert quitar_contacto(referencia) == referencia


def test_etiquetas():
    c = {"etiqueta": ["Interesados"], "tipo": "entero"}
    assert campo(c, ["Interesados", "7 personas"], []) == 7
    assert campo(c, ["Interesados: 7"], []) == 7
    assert campo(c, ["Otros interesados en esto"], []) is None


@pytest.mark.parametrize("texto,tipo", [
    ("¡El precio ha bajado! Seiko 5 ahora cuesta 20 €", "bajada_precio"),
    ("Un artículo de tus favoritos se ha rebajado", "bajada_precio"),
    ("Ana te ha enviado una oferta: Seiko 5 por 60 €", "oferta_vendedor"),
    ("Seiko 5 se ha vendido", "vendido"), ("Novedades de Vinted", "otro")])
def test_avisos(texto, tipo):
    a = aviso(config.mercado("vinted"), {"lineas": [texto, "hace 2 horas"]}, AHORA)
    assert (a["tipo"], a["texto"], a["fecha"]) == (tipo, texto, "2026-12-30T10:00+00:00")


def test_precio_del_aviso():
    m = config.mercado("vinted")
    assert aviso(m, {"lineas": ["Ha bajado de precio: de 100,00 € a 80,50 €"]})["precio"] == 80.5
    assert aviso(m, {"lineas": ["Seiko 5 se ha vendido"]})["precio"] is None

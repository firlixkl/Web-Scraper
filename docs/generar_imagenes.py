"""
Genera las imágenes del README: python docs/generar_imagenes.py

Usa el programa real con relojes INVENTADOS y una web simulada. No entra en ningún mercado
ni toca tus datos: trabaja en una carpeta temporal.
"""

import base64
import contextlib
import html
import io
import json
import os
import socket
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "docs" / "imagenes"
sys.path[:0] = [str(RAIZ), str(RAIZ / "tests")]
TMP = tempfile.TemporaryDirectory()
os.environ["OJEADOR_BD"] = f"{TMP.name}/ejemplo.db"

import paginas  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

from ojeador import bd, config, navegador, ronda  # noqa: E402
from ojeador.__main__ import estado  # noqa: E402
from ojeador.extraccion import extraer_pendientes  # noqa: E402

AHORA = datetime.now(timezone.utc)
WEB = "https://web-de-ejemplo.invalid"
SELLO = "Datos inventados, solo de ejemplo"

# título, descripción, mercado, ciudad, días publicado, precio, [(día, precio)], día de venta, favoritos
RELOJES = [
    ("Seiko 5 SNK809 automático", "Funciona perfecto, poco uso. Del año 2015.", "vinted", "Madrid", 26, 95, [(9, 79)], 19, 14),
    ("Orient Bambino RA-AA0001B", "Como nuevo, con caja.", "vinted", "Valencia", 40, 130, [(12, 115), (25, 99)], 31, 21),
    ("Casio F-91W", "A estrenar.", "vinted", "Sevilla", 9, 14, [], 2, 3),
    ("Tissot PRX T137.410", "Impecable, con garantía.", "wallapop", "Bilbao", 22, 290, [(6, 265)], 11, 18),
    ("Citizen BM7108 Eco-Drive", "Buen estado, alguna marca en el cierre.", "wallapop", "Zaragoza", 33, 85, [(14, 70)], 24, 7),
    ("Omega Seamaster vintage", "Año de 1968. Funciona bien.", "vinted", "Barcelona", 12, 620, [], None, 45),
    ("Hamilton Khaki H70455", "Usado, correa nueva.", "wallapop", "Madrid", 15, 310, [(8, 285)], None, 16),
    ("Lotus de cuarzo", "Pila recién cambiada.", "vinted", "Murcia", 5, 25, [], None, 2),
    ("Certina DS C032.407", "Como nuevo.", "vinted", "Málaga", 7, 340, [(4, 320)], None, 11),
    ("Festina cronógrafo F16820", "Buen estado.", "wallapop", "Vigo", 3, 60, [], None, 4),
    ("Vostok Amphibia 420.059", "Automático, funciona bien.", "vinted", "Granada", 2, 75, [], None, 9),
    ("Swatch Irony vintage", "Rayado, funciona.", "wallapop", "Alicante", 6, 30, [], None, 1),
]
COLORES = ["#24364f", "#efe9da", "#22252a", "#2d6a6a", "#7b2f35", "#d8c08a",
           "#3c4a32", "#f1f1ee", "#1d3b66", "#4a3b32", "#1f5c46", "#c4503f"]


def foto(i: int) -> str:
    """Un reloj dibujado, para no usar fotos de nadie."""
    c = COLORES[i % len(COLORES)]
    clara = int(c[1:3], 16) > 150
    tinta = "#222" if clara else "#fff"
    marcas = "".join(f'<rect x="198" y="112" width="4" height="13" fill="{tinta}" '
                     f'transform="rotate({a} 200 200)"/>' for a in range(0, 360, 30))
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400"><rect width="400" height="400"
      fill="#cfd3d8"/><rect x="155" width="90" height="400" fill="#5b4636"/><circle cx="200" cy="200" r="112"
      fill="#9aa0a8"/><rect x="311" y="190" width="16" height="20" rx="4" fill="#868c94"/><circle cx="200"
      cy="200" r="97" fill="{c}"/>{marcas}<g stroke="{tinta}" stroke-linecap="round"><path stroke-width="8"
      d="M200 200L160 170"/><path stroke-width="5" d="M200 200L252 150"/><path stroke-width="2"
      d="M200 215L200 122"/></g><circle cx="200" cy="200" r="6" fill="{tinta}"/></svg>"""
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def sembrar(conn, cfg) -> None:
    """Hace pasar cada reloj por el programa: listado, visitas con su cadencia real y avisos."""
    for i, (titulo, texto, plataforma, ciudad, dias, precio, bajadas, venta, favs) in enumerate(RELOJES):
        m, ident = cfg.mercados[plataforma], str(1000000 + i)
        subida = AHORA - timedelta(days=dias, hours=3)
        url = f"{WEB}/items/{ident}"
        base = {"titulo": titulo, "descripcion": texto, "ciudad": ciudad, "fotos": [foto(i)],
                "fecha_subida": bd.iso(subida), "marca_anuncio": titulo.split()[0], "estado_anuncio": "Bueno"}
        encontrado = subida + timedelta(hours=4)
        bd.observar(conn, m, ident, url, "busqueda",
                    {"titulo": titulo, "precio": precio, "estado": "activo"}, encontrado, "reloj")
        avisos = [(subida + timedelta(days=d), "bajada_precio", f"«{titulo}» ha bajado de precio a {p},00 €", p)
                  for d, p in bajadas]
        if venta is not None:
            avisos.append((subida + timedelta(days=venta), "vendido", f"«{titulo}» se ha vendido", None))
        urgentes = [a[0] + timedelta(minutes=30) for a in avisos] if plataforma == "vinted" else []
        t = encontrado + timedelta(minutes=5)
        while t and t <= AHORA:
            dia = (t - subida).total_seconds() / 86400
            vendido = venta is not None and dia >= venta
            actual = next((p for d, p in reversed(bajadas) if dia >= d), precio)
            bd.observar(conn, m, ident, url, "ficha", {
                **base, "precio": actual, "estado": "vendido" if vendido else "activo",
                "favoritos": round(favs * min(1, dia / (venta or dias))), "visitas": 12 + int(dia * favs)}, t)
            sig = conn.execute("SELECT proxima_ficha FROM anuncios WHERE id_externo=?", (ident,)).fetchone()[0]
            sig = datetime.fromisoformat(sig) if sig else None
            t = min([u for u in urgentes if u > t] + [sig]) if sig else None
        if plataforma == "vinted":
            anuncio = conn.execute("SELECT id, proxima_ficha FROM anuncios WHERE id_externo=?", (ident,)).fetchone()
            for fecha, tipo, frase, p in avisos:
                bd.anotar_aviso(conn, m, ident, url, {"fecha": bd.iso(fecha), "tipo": tipo, "texto": frase, "precio": p})
            with conn:  # ya se visitaron después de cada aviso
                conn.execute("UPDATE anuncios SET urgente=0, proxima_ficha=? WHERE id=?",
                             (anuncio["proxima_ficha"], anuncio["id"]))
    with conn:
        conn.execute("""INSERT INTO consultas (plataforma, momento, tipo) SELECT a.plataforma, o.momento, o.fuente
                        FROM observaciones o JOIN anuncios a ON a.id=o.anuncio_id""")
        conn.execute("""UPDATE anuncios SET favorito=1, favorito_precio_inicial=310, favorito_estado_inicial='activo'
                        WHERE titulo LIKE 'Hamilton%'""")
    extraer_pendientes(conn, cfg.extraccion)


def salida_de(f, *args) -> str:
    texto = io.StringIO()
    with contextlib.redirect_stdout(texto):
        f(*args)
    return texto.getvalue().rstrip()


def probar_simulado() -> str:
    """`probar vinted` de verdad, contra las páginas inventadas de las pruebas."""
    rutas = {
        "/": paginas.portada((paginas.URL["vinted"], "Seiko 5 ha bajado de precio a 85,00 €", "hace 2 horas"),
                             (paginas.OTRA["vinted"], "Omega vintage se ha vendido", "hace 1 día")),
        "/buscar": paginas.listado("vinted").replace("1.085,50", "85,00").replace("1.140,00", "89,95"),
        paginas.URL["vinted"]: paginas.ficha("vinted")}

    def responder(r):
        r.fulfill(status=200, content_type="text/html; charset=utf-8",
                  body=rutas.get(r.request.url.removeprefix(WEB).split("?")[0], ""))

    m = config.mercado("vinted", {
        "web": WEB, "sesion": True, "activo": True, "fuentes": ["avisos", "busqueda", "ficha"],
        "busquedas": ["reloj"], "segundos_de_carga": 0.1, "ritmo": {"segundos": 0},
        "busqueda": {"url": WEB + "/buscar?q={texto}"}, "avisos": {"url": WEB + "/"}})
    ruta = navegador.ruta_sesion(m)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps({"cookies": [], "origins": []}))
    real, navegador.Navegador._filtrar = navegador.Navegador._filtrar, staticmethod(responder)
    try:
        with bd.conectar() as conn:
            return salida_de(ronda.probar, conn, m)
    finally:
        navegador.Navegador._filtrar = real


# ── Dibujos ───────────────────────────────────────────────────────────────

CSS = """*{box-sizing:border-box;margin:0}body{font-family:Inter,system-ui,sans-serif;background:#fff;color:#191919;
width:max-content}.pie{color:#666;font-size:13px;margin-top:14px}h1{font-size:20px;margin-bottom:4px}
.sub{color:#666;font-size:14px;margin-bottom:18px}"""


def terminal(orden: str, texto: str) -> str:
    return f"""<style>{CSS}body{{background:#16181d;color:#e6e6e6;padding:22px 26px;width:1000px}}
      pre{{font:14px/1.65 'DejaVu Sans Mono',monospace;white-space:pre-wrap}}b{{color:#7fd1a0;font-weight:400}}
      .pie{{color:#a5a9b3}}</style><pre><b>$ {orden}</b>\n{html.escape(texto)}</pre><p class="pie">{SELLO}</p>"""


def vida(conn) -> str:
    a = conn.execute("SELECT * FROM anuncios WHERE titulo LIKE 'Orient%'").fetchone()
    v = conn.execute("SELECT * FROM ventas WHERE anuncio_id=?", (a["id"],)).fetchone()
    subida = datetime.fromisoformat(a["fecha_subida"])
    dia = lambda t: (datetime.fromisoformat(t) - subida).total_seconds() / 86400  # noqa: E731
    visitas = conn.execute("""SELECT momento, precio FROM observaciones WHERE anuncio_id=? AND fuente='ficha'
                              ORDER BY momento""", (a["id"],)).fetchall()
    bajadas = conn.execute("""SELECT fecha, precio FROM avisos WHERE anuncio_id=? AND tipo='bajada_precio'
                              ORDER BY fecha""", (a["id"],)).fetchall()
    fin, inicial = v["dias_hasta_venta"], visitas[0]["precio"]
    x, y = lambda d: 70 + d * 25, lambda p: 330 - p * 2
    puntos, p = [(0, inicial)], inicial
    for b in bajadas:
        puntos += [(dia(b["fecha"]), p), (dia(b["fecha"]), b["precio"])]
        p = b["precio"]
    puntos.append((fin, p))
    linea = "M" + "L".join(f"{x(d):.1f} {y(q):.1f}" for d, q in puntos)
    s = "".join(f'<line x1="70" x2="{x(32)}" y1="{y(g)}" y2="{y(g)}" stroke="{"#c2c2c2" if not g else "#e7e7e7"}"/>'
                f'<text x="60" y="{y(g) + 5}" text-anchor="end" class="e">{g} €</text>' for g in (0, 50, 100))
    s += "".join(f'<text x="{x(d)}" y="354" text-anchor="middle" class="e">{"día " if not d else ""}{d}</text>'
                 for d in range(0, 31, 5))
    s += "".join(f'<line x1="{x(dia(o["momento"])):.1f}" x2="{x(dia(o["momento"])):.1f}" y1="318" y2="330" '
                 'stroke="#666" stroke-width="2"/>' for o in visitas)
    s += f'<text x="{x(0) + 4}" y="308" class="e">Cada raya es una visita del programa al anuncio</text>'
    s += f'<path d="{linea}" fill="none" stroke="#257de0" stroke-width="2.5" stroke-linejoin="round"/>'
    hitos = [(0, inicial, f"Se publica a {inicial:.0f} €", "y el programa lo encuentra")]
    hitos += [(dia(b["fecha"]), b["precio"], f"Baja a {b['precio']:.0f} €", "lo dice un aviso") for b in bajadas]
    hitos.append((fin, p, f"Vendido en {fin:.0f} días", f"último precio: {v['ultimo_precio_pedido']:.0f} €"))
    for n, (d, q, t1, t2) in enumerate(hitos):
        ultimo = n == len(hitos) - 1  # va debajo y centrado; los demás, en el hueco sobre su tramo
        tx, ty, ancla = (x(d), y(q) + 32, "middle") if ultimo else (x(d) + 8, y(q) - 30, "start")
        s += (f'<circle cx="{x(d)}" cy="{y(q)}" r="6" fill="#257de0" stroke="#fff" stroke-width="2"/>'
              f'<text x="{tx}" y="{ty}" class="h" text-anchor="{ancla}">{t1}</text>'
              f'<text x="{tx}" y="{ty + 17}" class="e" text-anchor="{ancla}">{t2}</text>')
    return f"""<style>{CSS}body{{padding:26px 30px}}.e{{font-size:13px;fill:#666}}.h{{font-size:14px;font-weight:600;
      fill:#191919}}</style><h1>La vida de un anuncio: {html.escape(a['titulo'])}</h1>
      <p class="sub">Precio pedido, desde que se publica hasta que se vende</p>
      <svg width="960" height="362" style="display:block">{s}</svg><p class="pie">{SELLO}</p>"""


def ventas(conn) -> str:
    filas = conn.execute("""SELECT v.*, e.marca, e.referencia, (SELECT precio FROM observaciones o
            WHERE o.anuncio_id=v.anuncio_id AND precio > 0 ORDER BY momento LIMIT 1) inicial
        FROM ventas v JOIN extracciones e ON e.anuncio_id=v.anuncio_id WHERE NOT dudoso
        ORDER BY dias_hasta_venta""").fetchall()
    cuerpo = "".join(f"<tr><td>{f['marca']}<td>{f['referencia']}<td>{f['plataforma'].title()}"
                     f"<td class=n>{f['inicial']:.0f} €<td class=n>{f['ultimo_precio_pedido']:.0f} €"
                     f"<td class=n>{f['dias_hasta_venta']:.0f}</tr>" for f in filas)
    return f"""<style>{CSS}body{{padding:26px 30px}}table{{border-collapse:collapse;font-size:15px;width:900px}}
      th{{text-align:left;color:#666;font-weight:500;font-size:13px}}td,th{{padding:10px 14px;border-bottom:1px solid
      #e7e7e7}}.n{{text-align:right;font-variant-numeric:tabular-nums}}</style><h1>Lo que queda guardado de cada venta</h1>
      <p class="sub">De aquí aprenderá el predictor de precios</p><table><tr><th>Marca<th>Referencia<th>Mercado
      <th class=n>Precio al publicarse<th class=n>Último precio pedido<th class=n>Días hasta venderse</tr>{cuerpo}
      </table><p class="pie">{SELLO}</p>"""


def esquema() -> str:
    def caja(titulo, texto, clase=""):
        return f'<div class="c {clase}"><b>{titulo}</b><span>{texto}</span></div>'
    flecha = '<div class="f">→</div>'
    return f"""<style>{CSS}body{{padding:26px 30px}}.r{{display:flex;align-items:center;gap:12px}}.c{{width:205px;
      min-height:128px;border:1.5px solid #c2c2c2;border-radius:12px;padding:14px;background:#fff}}.c b{{display:block;
      font-size:16px;margin-bottom:6px}}.c span{{font-size:13.5px;line-height:1.45;color:#555}}.f{{font-size:24px;
      color:#666}}.v{{border-color:#257de0;background:#eef5fe}}.p{{border-style:dashed}}.t{{display:flex;gap:26px;
      font-size:13px;color:#666;margin-top:18px}}.t i{{display:inline-block;width:18px;height:12px;border-radius:3px;
      border:1.5px solid #257de0;background:#eef5fe;margin-right:7px;vertical-align:-1px}}.t i.p{{border-color:#999;
      background:#fff}}.col{{display:grid;gap:12px}}.col .c{{min-height:0}}</style>
      <h1>El recorrido de un reloj por el programa</h1><p class="sub">Se repite solo, con descansos al azar de entre media hora y 2 horas y cuarto</p>
      <div class="r"><div class="col">{caja("1. Buscar", "Mira los listados y apunta los relojes nuevos.", "v")}
      {caja("2. Escuchar avisos", "Lee la campana de Vinted: rebajas y ventas.", "v")}</div>{flecha}
      {caja("3. Visitar", "Abre cada anuncio y lee precio, fotos, visitas y favoritos. Le da al corazón en Vinted.", "v")}{flecha}
      {caja("4. Guardar", "Anota lo visto con su fecha. Lo anterior nunca se borra.", "v")}{flecha}
      {caja("5. Entender", "Saca del texto la marca, la referencia, el año y el estado.", "v")}{flecha}
      {caja("6. Predecir", "Estimar el precio y puntuar cada oferta del 1 al 7.", "p")}</div>
      <div class="t"><span><i></i>Ya programado</span><span><i class="p" style="border-style:dashed"></i>Más
      adelante, cuando haya datos suficientes</span></div>"""


def main() -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    textos = {"probar": probar_simulado()}
    Path(os.environ["OJEADOR_BD"]).unlink()
    cfg = config.leer(RAIZ / "config.ejemplo.yaml")
    with bd.conectar() as conn:
        sembrar(conn, cfg)
        textos["estado"] = salida_de(estado, conn, cfg)
        dibujos = {"esquema": esquema(), "vida": vida(conn), "ventas": ventas(conn),
                   "probar": terminal("python -m ojeador probar vinted", textos["probar"]),
                   "estado": terminal("python -m ojeador estado", textos["estado"])}

    import uvicorn

    from api import app
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=puerto, log_level="warning"))
    threading.Thread(target=servidor.run, daemon=True).start()
    while not servidor.started:
        time.sleep(0.1)

    with sync_playwright() as p:
        nav = p.chromium.launch(executable_path=os.getenv("CHROMIUM_RUTA") or None)
        pag = nav.new_page(device_scale_factor=2)
        for nombre, contenido in dibujos.items():
            pag.set_content(f"<!DOCTYPE html><meta charset=utf-8>{contenido}")
            pag.locator("body").screenshot(path=SALIDA / f"{nombre}.png")
        pag.set_viewport_size({"width": 1280, "height": 800})
        pag.goto(f"http://127.0.0.1:{puerto}/")
        pag.wait_for_selector(".card")
        pag.evaluate("""t => { const d = document.createElement('div'); d.textContent = t;
            d.style.cssText = 'position:fixed;left:0;bottom:0;width:240px;padding:12px 16px;z-index:999;'
              + 'background:#f0a500;color:#000;font-size:12px;font-weight:600'; document.body.append(d); }""", SELLO)
        pag.screenshot(path=SALIDA / "panel.png")
        pag.set_viewport_size({"width": 1280, "height": 1050})
        pag.locator(".card", has_text="Hamilton").click()
        pag.wait_for_timeout(500)
        pag.screenshot(path=SALIDA / "panel-detalle.png")
        nav.close()
    servidor.should_exit = True


if __name__ == "__main__":
    main()

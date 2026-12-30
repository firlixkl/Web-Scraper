"""Páginas inventadas con la forma de las de cada mercado."""

URL = {"wallapop": "/item/seiko-5-1234567890", "vinted": "/items/1234567890-seiko-5"}
OTRA = {"wallapop": "/item/omega-9876543210", "vinted": "/items/9876543210-omega"}
MENU = '<a href="/inbox">Mensajes</a><a href="/app/chat">Chat</a>'


def listado(sitio):
    if sitio == "wallapop":  # el enlace envuelve la tarjeta
        return MENU + """<a href="/item/seiko-5-1234567890?x=1" title="Seiko 5"><img src="https://cdn/f.jpg">
            <b>1.085,50 €</b><h3>Seiko 5</h3></a>
            <a href="/item/omega-9876543210"><b>420 €</b><p>Omega vintage</p><span>Reservado</span></a>
            <a href="/item/x-1111111111" style="display:none">9 €</a>"""
    # el enlace es una capa, y los datos están a su lado
    return MENU + """<div><div><a href="/items/1234567890-seiko-5?ref=c" style="display:block;height:9px"
            title="Seiko 5, marca: Seiko, estado: Bueno, 1.085,50 €"></a><img src="https://cdn/f.jpg">
            <p>Seiko</p><p>1.085,50 €</p><p>1.140,00 € incl.</p></div>
        <div><a href="/items/9876543210-omega" style="display:block;height:9px"
            title="Omega vintage, marca: Omega"></a><p>420,00 €</p><p>441,70 €</p><p>Reservado</p></div></div>"""


def ficha(sitio, boton="<button>Comprar</button>", precio="85,00 €"):
    detalles = """<dl><dt>Marca</dt><dd>Seiko</dd><dt>Estado</dt><dd>Muy bueno</dd>
        <dt>Interesados</dt><dd>7 personas</dd><dt>Visualizaciones</dt><dd>1.204</dd>
        <dt>Ubicación</dt><dd>Madrid, España</dd><dt>Subido</dt><dd>hace 3 horas</dd></dl>"""
    if sitio == "wallapop":
        detalles = """<p>12 dic 2026</p><button aria-label="7 favoritos"></button>
            <span aria-label="1204 visitas"></span><div class="item-location">Madrid</div>"""
    return MENU + f"""<main><h1>Seiko 5</h1>
        <button aria-label="Añadir a favoritos" aria-pressed="false" data-n="0"
            onclick="this.setAttribute('aria-pressed', 'true')">♡</button><s>100,00 €</s><p>{precio}</p>{boton}{detalles}
        <div class="item_Description_x">Funciona. Llama al 612345678</div>
        <div class="item-photo carousel"><img src="https://cdn/f.jpg" width=9 height=9></div>
        <img src="https://cdn/cara-del-vendedor.jpg" width=9 height=9>
        <div style="display:none">Vendido</div></main>
        <section><h2>Similares</h2><div><a href="{OTRA[sitio]}" style="display:block;height:9px"></a>
        <b>5 €</b><span>Vendido</span><button aria-label="favorito" aria-pressed="false">♡</button></div></section>"""


def portada(*avisos):
    filas = "".join(f'<li><a href="{url}">{texto}<br><small>{cuando}</small></a></li>'
                    for url, texto, cuando in avisos)
    return MENU + f"""<a href="{OTRA['vinted']}"><p>Portada</p><p>5 €</p></a>
        <button aria-label="Notificaciones" onclick="document.querySelector('ul').hidden=false">🔔</button>
        <ul hidden>{filas}</ul>"""

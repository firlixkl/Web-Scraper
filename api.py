"""
Módulo 4 — Servidor web local (FastAPI).
Ejecuta: python api.py
Luego abre: http://localhost:8000
"""
import json
import sys
from pathlib import Path
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

sys.path.insert(0, str(Path(__file__).parent))
from database import inicializar, obtener_anuncios, estadisticas #, alternar_favorito

# ──────────────────────────────────────────────────────────────────────────
# El HTML va definido aquí, ANTES de arrancar el servidor con uvicorn.run().
# (Ese era el bug original: uvicorn.run() bloquea la ejecución, así que el
# resto del archivo -donde estaba HTML- nunca llegaba a ejecutarse y la
# variable HTML no existía cuando llegaba la primera petición.)
# ──────────────────────────────────────────────────────────────────────────

HTML = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>🕐 Relojes</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

  :root {
    --bg:        #0d0d0f;
    --bg2:       #16161a;
    --bg3:       #1e1e24;
    --border:    #2a2a35;
    --text:      #e8e8f0;
    --muted:     #6b6b80;
    --accent:    #f0a500;
    --accent2:   #c47d00;
    --green:     #22c55e;
    --red:       #ef4444;
    --pink:      #ff4d6d;
    --radius:    12px;
  }

  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

  body {
    font-family: 'Inter', sans-serif;
    background: var(--bg);
    color: var(--text);
    min-height: 100vh;
  }

  /* ── HEADER ── */
  header {
    background: var(--bg2);
    border-bottom: 1px solid var(--border);
    padding: 0 24px;
    height: 60px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    position: sticky;
    top: 0;
    z-index: 100;
  }
  .logo { font-size: 18px; font-weight: 700; letter-spacing: -0.5px; }
  .logo span { color: var(--accent); }
  .stats-bar { display: flex; gap: 20px; }
  .stat { font-size: 12px; color: var(--muted); }
  .stat strong { color: var(--text); font-weight: 600; }
  .stat.fav strong { color: var(--pink); }

  /* ── LAYOUT ── */
  .layout { display: flex; min-height: calc(100vh - 60px); }

  /* ── SIDEBAR ── */
  aside {
    width: 240px;
    min-width: 240px;
    background: var(--bg2);
    border-right: 1px solid var(--border);
    padding: 24px 16px;
    display: flex;
    flex-direction: column;
    gap: 24px;
  }
  .filter-group label {
    display: block;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--muted);
    margin-bottom: 10px;
  }
  .price-row { display: flex; gap: 8px; align-items: center; }
  .price-row span { color: var(--muted); font-size: 12px; }
  input[type="number"] {
    width: 100%;
    background: var(--bg3);
    border: 1px solid var(--border);
    border-radius: 8px;
    color: var(--text);
    padding: 8px 10px;
    font-size: 13px;
    font-family: inherit;
    outline: none;
    transition: border-color .2s;
  }
  input[type="number"]:focus { border-color: var(--accent); }
  select {
    width: 100%;
    background: var(--bg3);
    border: 1px solid var(--border);
    border-radius: 8px;
    color: var(--text);
    padding: 8px 10px;
    font-size: 13px;
    font-family: inherit;
    outline: none;
    cursor: pointer;
  }
  .btn-filter {
    width: 100%;
    background: var(--accent);
    color: #000;
    border: none;
    border-radius: 8px;
    padding: 10px;
    font-size: 13px;
    font-weight: 600;
    font-family: inherit;
    cursor: pointer;
    transition: background .2s;
  }
  .btn-filter:hover { background: var(--accent2); }
  .btn-reset {
    width: 100%;
    background: transparent;
    color: var(--muted);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 8px;
    font-size: 12px;
    font-family: inherit;
    cursor: pointer;
    transition: color .2s;
    margin-top: -12px;
  }
  .btn-reset:hover { color: var(--text); }
  .btn-fav-toggle {
    width: 100%;
    background: var(--bg3);
    border: 1px solid var(--border);
    color: var(--text);
    border-radius: 8px;
    padding: 10px;
    font-size: 12px;
    font-weight: 600;
    font-family: inherit;
    cursor: pointer;
    transition: all .2s;
  }
  .btn-fav-toggle.active {
    background: rgba(255,77,109,.12);
    border-color: var(--pink);
    color: var(--pink);
  }

  /* ── MAIN ── */
  main {
    flex: 1;
    padding: 24px;
    overflow-y: auto;
  }
  .toolbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 20px;
  }
  .results-count { font-size: 13px; color: var(--muted); }
  .results-count strong { color: var(--text); }
  .sort-row { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--muted); }
  .sort-row select { width: auto; padding: 6px 10px; font-size: 12px; }

  /* ── GRID ── */
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
    gap: 16px;
  }

  /* ── CARD ── */
  .card {
    background: var(--bg2);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    overflow: hidden;
    cursor: pointer;
    transition: transform .18s, border-color .18s, box-shadow .18s;
    display: flex;
    flex-direction: column;
  }
  .card:hover {
    transform: translateY(-3px);
    border-color: var(--accent);
    box-shadow: 0 8px 24px rgba(240,165,0,.12);
  }
  .card-img-wrap { position: relative; }
  .card-img {
    width: 100%;
    aspect-ratio: 1;
    object-fit: cover;
    background: var(--bg3);
    display: block;
  }
  .card-img-placeholder {
    width: 100%;
    aspect-ratio: 1;
    background: var(--bg3);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 36px;
    color: var(--muted);
  }
  .card-fav {
    position: absolute;
    top: 8px;
    right: 8px;
    width: 30px;
    height: 30px;
    border-radius: 50%;
    background: rgba(13,13,15,.65);
    backdrop-filter: blur(4px);
    border: 1px solid var(--border);
    color: var(--text);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 14px;
    cursor: pointer;
    z-index: 5;
    transition: transform .15s, border-color .15s;
  }
  .card-fav:hover { transform: scale(1.12); }
  .card-fav.active { border-color: var(--pink); }
  .card-alert {
    position: absolute;
    left: 8px;
    right: 8px;
    bottom: 8px;
    background: rgba(240,165,0,.94);
    color: #000;
    font-size: 10px;
    font-weight: 700;
    line-height: 1.3;
    padding: 4px 8px;
    border-radius: 6px;
    z-index: 5;
  }
  .card-alert.sold { background: rgba(239,68,68,.94); color: #fff; }
  .card-body { padding: 12px; flex: 1; display: flex; flex-direction: column; gap: 6px; }
  .card-price {
    font-size: 20px;
    font-weight: 700;
    color: var(--accent);
    letter-spacing: -0.5px;
  }
  .card-title {
    font-size: 13px;
    font-weight: 500;
    color: var(--text);
    line-height: 1.3;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }
  .card-meta {
    margin-top: auto;
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 11px;
    color: var(--muted);
  }
  .badge {
    display: inline-flex;
    align-items: center;
    gap: 3px;
    padding: 2px 7px;
    border-radius: 20px;
    font-size: 10px;
    font-weight: 600;
    background: var(--bg3);
    border: 1px solid var(--border);
  }
  .badge.envio { color: var(--green); border-color: rgba(34,197,94,.3); }
  .badge.plat { color: var(--muted); }

  /* ── EMPTY ── */
  .empty {
    grid-column: 1/-1;
    text-align: center;
    padding: 80px 20px;
    color: var(--muted);
  }
  .empty .icon { font-size: 48px; margin-bottom: 16px; }
  .empty h3 { font-size: 18px; color: var(--text); margin-bottom: 8px; }

  /* ── MODAL ── */
  .overlay {
    display: none;
    position: fixed;
    inset: 0;
    background: rgba(0,0,0,.75);
    z-index: 200;
    align-items: center;
    justify-content: center;
    padding: 20px;
  }
  .overlay.open { display: flex; }
  .modal {
    background: var(--bg2);
    border: 1px solid var(--border);
    border-radius: 16px;
    width: 100%;
    max-width: 720px;
    max-height: 90vh;
    overflow-y: auto;
    position: relative;
  }
  .modal-close {
    position: absolute;
    top: 16px; right: 16px;
    background: var(--bg3);
    border: 1px solid var(--border);
    color: var(--text);
    width: 32px; height: 32px;
    border-radius: 50%;
    cursor: pointer;
    font-size: 16px;
    display: flex; align-items: center; justify-content: center;
    z-index: 20;
    transition: background .2s;
  }
  .modal-close:hover { background: var(--border); }

  .modal-main {
    position: relative;
    margin: 20px 20px 0;
    border-radius: 10px;
    overflow: hidden;
    background: var(--bg3);
    aspect-ratio: 4/3;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .modal-main img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
  .modal-main-placeholder { font-size: 56px; color: var(--muted); }
  .m-nav {
    position: absolute;
    top: 50%;
    transform: translateY(-50%);
    width: 36px; height: 36px;
    border-radius: 50%;
    background: rgba(13,13,15,.6);
    border: 1px solid rgba(255,255,255,.15);
    color: #fff;
    font-size: 18px;
    display: flex; align-items: center; justify-content: center;
    cursor: pointer;
    z-index: 10;
    transition: background .2s;
  }
  .m-nav:hover { background: rgba(13,13,15,.85); }
  .m-prev { left: 12px; }
  .m-next { right: 12px; }
  .m-counter {
    position: absolute;
    bottom: 10px;
    right: 12px;
    background: rgba(13,13,15,.65);
    color: #fff;
    font-size: 11px;
    font-weight: 600;
    padding: 3px 9px;
    border-radius: 20px;
  }
  .modal-thumbs {
    display: flex;
    gap: 8px;
    overflow-x: auto;
    padding: 10px 20px 0;
    scrollbar-width: thin;
  }
  .modal-thumbs img {
    width: 56px;
    height: 56px;
    object-fit: cover;
    border-radius: 6px;
    cursor: pointer;
    flex-shrink: 0;
    opacity: .5;
    border: 2px solid transparent;
    transition: opacity .15s, border-color .15s;
  }
  .modal-thumbs img.active { opacity: 1; border-color: var(--accent); }

  .modal-body { padding: 20px; }
  .modal-price-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 8px;
  }
  .modal-price {
    font-size: 32px;
    font-weight: 700;
    color: var(--accent);
    letter-spacing: -1px;
  }
  .modal-fav-btn {
    display: flex;
    align-items: center;
    gap: 6px;
    background: var(--bg3);
    border: 1px solid var(--border);
    color: var(--text);
    padding: 9px 16px;
    border-radius: 20px;
    font-size: 13px;
    font-weight: 600;
    font-family: inherit;
    cursor: pointer;
    white-space: nowrap;
    transition: all .2s;
  }
  .modal-fav-btn.active {
    color: var(--pink);
    border-color: var(--pink);
    background: rgba(255,77,109,.1);
  }
  .modal-title {
    font-size: 18px;
    font-weight: 600;
    margin-bottom: 16px;
    line-height: 1.3;
  }
  .modal-tags { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }
  .tag {
    padding: 4px 10px;
    border-radius: 20px;
    font-size: 12px;
    font-weight: 500;
    background: var(--bg3);
    border: 1px solid var(--border);
    color: var(--muted);
  }
  .tag.green { color: var(--green); border-color: rgba(34,197,94,.3); }
  .modal-alert {
    background: rgba(240,165,0,.12);
    border: 1px solid rgba(240,165,0,.4);
    color: var(--accent);
    font-size: 13px;
    font-weight: 600;
    padding: 10px 14px;
    border-radius: 8px;
    margin-bottom: 16px;
  }
  .modal-alert.sold {
    background: rgba(239,68,68,.12);
    border-color: rgba(239,68,68,.4);
    color: var(--red);
  }
  .modal-desc {
    font-size: 14px;
    line-height: 1.6;
    color: var(--muted);
    margin-bottom: 20px;
    white-space: pre-wrap;
  }
  .modal-info {
    background: var(--bg3);
    border-radius: 8px;
    padding: 14px;
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
    margin-bottom: 20px;
  }
  .info-item { font-size: 12px; }
  .info-item .key { color: var(--muted); margin-bottom: 2px; }
  .info-item .val { color: var(--text); font-weight: 500; }
  .btn-ver {
    display: block;
    width: 100%;
    background: var(--accent);
    color: #000;
    border: none;
    border-radius: 10px;
    padding: 14px;
    font-size: 15px;
    font-weight: 700;
    font-family: inherit;
    cursor: pointer;
    text-align: center;
    text-decoration: none;
    transition: background .2s;
  }
  .btn-ver:hover { background: var(--accent2); }

  /* ── LOADER ── */
  .loader {
    grid-column: 1/-1;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 80px;
    color: var(--muted);
    gap: 12px;
    font-size: 14px;
  }
  .spinner {
    width: 24px; height: 24px;
    border: 2px solid var(--border);
    border-top-color: var(--accent);
    border-radius: 50%;
    animation: spin .7s linear infinite;
  }
  @keyframes spin { to { transform: rotate(360deg); } }
</style>
</head>
<body>

<header>
  <div class="logo">⌚ <span>Relojes</span> Scraper</div>
  <div class="stats-bar">
    <div class="stat">Total BD: <strong id="s-total">—</strong></div>
    <div class="stat">Activos: <strong id="s-activos">—</strong></div>
    <div class="stat fav">❤️ Favoritos: <strong id="s-favoritos">—</strong></div>
    <div class="stat">Precio medio: <strong id="s-precio">—</strong></div>
  </div>
</header>

<div class="layout">
  <aside>
    <div class="filter-group">
      <label>Precio (€)</label>
      <div class="price-row">
        <input type="number" id="f-pmin" placeholder="Mín" min="0">
        <span>–</span>
        <input type="number" id="f-pmax" placeholder="Máx" min="0">
      </div>
    </div>

    <div class="filter-group">
      <label>Plataforma</label>
      <select id="f-plat">
        <option value="">Todas</option>
        <option value="wallapop">Wallapop</option>
        <option value="vinted">Vinted</option>
      </select>
    </div>

    <!-- -----------------------------------------------------------------------------------------------------------------------------------------------------
    <div class="filter-group">
      <label>Favoritos</label>
      <button class="btn-fav-toggle" id="f-favtoggle" onclick="toggleFiltroFavoritos()">🤍 Solo mis favoritos</button>
    </div>
    -->

    <div class="filter-group">
      <label>Ordenar por</label>
      <select id="f-orden">
        <option value="precio">Precio (menor a mayor)</option>
        <option value="precio_desc">Precio (mayor a menor)</option>
        <option value="fecha_scrapeado">Más recientes primero</option>
        <option value="titulo">Título A–Z</option>
      </select>
    </div>

    <button class="btn-filter" onclick="cargar()">Aplicar filtros</button>
    <button class="btn-reset" onclick="resetFiltros()">Limpiar filtros</button>
  </aside>

  <main>
    <div class="toolbar">
      <div class="results-count" id="count">Cargando…</div>
    </div>
    <div class="grid" id="grid">
      <div class="loader"><div class="spinner"></div> Cargando anuncios…</div>
    </div>
  </main>
</div>

<!-- MODAL DETALLE -->
<div class="overlay" id="overlay" onclick="cerrarModal(event)">
  <div class="modal" id="modal">
    <button class="modal-close" onclick="cerrarModal()">✕</button>

    <div class="modal-main" id="m-main">
      <button class="m-nav m-prev" onclick="prevFoto(event)">‹</button>
      <img id="m-main-img" src="" alt="" onerror="this.style.display='none'">
      <div class="modal-main-placeholder" id="m-main-placeholder" style="display:none">⌚</div>
      <button class="m-nav m-next" onclick="nextFoto(event)">›</button>
      <div class="m-counter" id="m-counter"></div>
    </div>
    <div class="modal-thumbs" id="m-thumbs"></div>

    <div class="modal-body">
      <div class="modal-price-row">
        <div class="modal-price" id="m-price"></div>
        <button class="modal-fav-btn" id="m-fav-btn"></button>
      </div>
      <div class="modal-title" id="m-title"></div>
      <div class="modal-tags" id="m-tags"></div>
      <div class="modal-alert" id="m-alert" style="display:none"></div>
      <div class="modal-desc" id="m-desc"></div>
      <div class="modal-info" id="m-info"></div>
      <a class="btn-ver" id="m-link" target="_blank" rel="noopener">Ver anuncio original →</a>
    </div>
  </div>
</div>

<script>
let todosLosAnuncios = [];
let filtroFavoritos = false;

let anuncioModalId = null;
let fotosActuales = [];
let fotoIndex = 0;

const ESTADOS_INACTIVOS = ['vendido', 'reservado', 'eliminado'];

async function cargar() {
  const pmin = document.getElementById('f-pmin').value;
  const pmax = document.getElementById('f-pmax').value;
  const plat = document.getElementById('f-plat').value;
  const orden = document.getElementById('f-orden').value;

  const params = new URLSearchParams({ orden, limite: 500 });
  if (pmin) params.append('precio_min', pmin);
  if (pmax) params.append('precio_max', pmax);
  if (plat) params.append('plataforma', plat);
  <!--if (filtroFavoritos) params.append('solo_favoritos', 'true');-->

  document.getElementById('grid').innerHTML = '<div class="loader"><div class="spinner"></div> Cargando anuncios…</div>';

  try {
    const res = await fetch('/api/anuncios?' + params);
    todosLosAnuncios = await res.json();
    renderGrid(todosLosAnuncios);
  } catch(e) {
    document.getElementById('grid').innerHTML = '<div class="empty"><div class="icon">⚠️</div><h3>Error cargando datos</h3><p>Asegúrate de que la base de datos tiene anuncios.</p></div>';
  }
}

async function cargarStats() {
  try {
    const res = await fetch('/api/stats');
    const s = await res.json();
    document.getElementById('s-total').textContent = s.total;
    document.getElementById('s-activos').textContent = s.activos;
    document.getElementById('s-favoritos').textContent = s.favoritos;
    document.getElementById('s-precio').textContent = s.precio_medio + '€';
  } catch(e) {}
}

function toggleFiltroFavoritos() {
  filtroFavoritos = !filtroFavoritos;
  const btn = document.getElementById('f-favtoggle');
  btn.classList.toggle('active', filtroFavoritos);
  btn.textContent = filtroFavoritos ? '❤️ Mostrando solo favoritos' : '🤍 Solo mis favoritos';
  cargar();
}

function esInactivo(estado) {
  return ESTADOS_INACTIVOS.includes((estado || '').toLowerCase());
}

// Si el anuncio es favorito, compara su precio/estado actual con el que
// tenía cuando se marcó, para avisar de bajadas de precio o de que se vendió.
function infoNovedad(a) {
  if (!a.favorito) return null;
  const eraInactivo = esInactivo(a.favorito_estado_inicial);
  const esInactivoAhora = esInactivo(a.estado);
  if (!eraInactivo && esInactivoAhora) {
    return { tipo: 'sold', texto: '❌ Ya no está disponible: el anuncio ha cambiado a "' + (a.estado || 'no disponible') + '" desde que lo marcaste como favorito.' };
  }
  if (a.favorito_precio_inicial != null && a.precio != null && a.precio < a.favorito_precio_inicial) {
    const diff = (a.favorito_precio_inicial - a.precio).toFixed(0);
    return { tipo: 'price', texto: '💰 Ha bajado ' + diff + '€ desde que lo marcaste (antes ' + a.favorito_precio_inicial.toFixed(0) + '€).' };
  }
  return null;
}

async function toggleFavorito(id, ev) {
  if (ev) { ev.stopPropagation(); ev.preventDefault(); }
  try {
    const res = await fetch('/api/favorito/' + id, { method: 'POST' });
    if (!res.ok) return;
    const data = await res.json();

    const anuncio = todosLosAnuncios.find(a => a.id === id);
    if (anuncio) {
      anuncio.favorito = data.favorito ? 1 : 0;
      if (data.favorito) {
        anuncio.favorito_precio_inicial = anuncio.precio;
        anuncio.favorito_estado_inicial = anuncio.estado;
      } else {
        anuncio.favorito_precio_inicial = null;
        anuncio.favorito_estado_inicial = null;
      }
    }

    if (filtroFavoritos && !data.favorito) {
      cargar();
    } else {
      renderGrid(todosLosAnuncios);
    }

    if (anuncioModalId === id && anuncio) {
      actualizarFavBtnModal(anuncio);
      renderAlertaModal(anuncio);
    }

    cargarStats();
  } catch (e) {
    console.error(e);
  }
}

function resetFiltros() {
  document.getElementById('f-pmin').value = '';
  document.getElementById('f-pmax').value = '';
  document.getElementById('f-plat').value = '';
  document.getElementById('f-orden').value = 'precio';
  if (filtroFavoritos) {
    filtroFavoritos = false;
    const btn = document.getElementById('f-favtoggle');
    btn.classList.remove('active');
    btn.textContent = '🤍 Solo mis favoritos';
  }
  cargar();
}

function renderGrid(anuncios) {
  const grid = document.getElementById('grid');
  const count = document.getElementById('count');
  count.innerHTML = `<strong>${anuncios.length}</strong> anuncios encontrados`;

  if (!anuncios.length) {
    grid.innerHTML = '<div class="empty"><div class="icon">🔍</div><h3>Sin resultados</h3><p>Prueba a ajustar los filtros o ejecuta el scraper para obtener más anuncios.</p></div>';
    return;
  }

  grid.innerHTML = anuncios.map((a, i) => {
    const foto = a.fotos && a.fotos.length > 0 ? a.fotos[0] : null;
    const imgHtml = foto
      ? `<img class="card-img" src="${foto}" alt="${esc(a.titulo)}" loading="lazy" onerror="this.style.display='none';this.nextElementSibling.style.display='flex'">`
      : '';
    const placeholderHtml = `<div class="card-img-placeholder" style="${foto ? 'display:none' : ''}">⌚</div>`;
    const esFav = !!a.favorito;
    const novedad = infoNovedad(a);

    return `
      <div class="card" onclick="abrirModal(${i})">
        <div class="card-img-wrap">
          ${imgHtml}${placeholderHtml}
          <button class="card-fav ${esFav ? 'active' : ''}" onclick="toggleFavorito(${a.id}, event)" title="${esFav ? 'Quitar de favoritos' : 'Añadir a favoritos'}">${esFav ? '❤️' : '🤍'}</button>
          ${novedad ? `<div class="card-alert ${novedad.tipo === 'sold' ? 'sold' : ''}">${novedad.tipo === 'sold' ? '❌ Ya no disponible' : '💰 Bajó de precio'}</div>` : ''}
        </div>
        <div class="card-body">
          <div class="card-price">${a.precio > 0 ? a.precio.toFixed(0) + '€' : 'Consultar'}</div>
          <div class="card-title">${esc(a.titulo)}</div>
          <div class="card-meta">
            ${a.envio ? '<span class="badge envio">✈ Envío</span>' : ''}
            <span class="badge plat">${a.plataforma}</span>
            ${a.ciudad ? '<span style="margin-left:auto;font-size:10px">📍 ' + esc(a.ciudad) + '</span>' : ''}
          </div>
        </div>
      </div>`;
  }).join('');
}

function renderFotoActual() {
  const img = document.getElementById('m-main-img');
  const placeholder = document.getElementById('m-main-placeholder');
  const counter = document.getElementById('m-counter');
  const prev = document.querySelector('.m-prev');
  const next = document.querySelector('.m-next');

  if (fotosActuales.length === 0) {
    img.style.display = 'none';
    placeholder.style.display = 'flex';
    counter.textContent = '';
    prev.style.display = 'none';
    next.style.display = 'none';
    return;
  }

  placeholder.style.display = 'none';
  img.style.display = 'block';
  img.src = fotosActuales[fotoIndex];
  counter.textContent = (fotoIndex + 1) + ' / ' + fotosActuales.length;

  const multi = fotosActuales.length > 1;
  prev.style.display = multi ? 'flex' : 'none';
  next.style.display = multi ? 'flex' : 'none';

  document.querySelectorAll('.modal-thumbs img').forEach((t, idx) => {
    t.classList.toggle('active', idx === fotoIndex);
  });
}

function renderThumbs() {
  const cont = document.getElementById('m-thumbs');
  if (fotosActuales.length <= 1) { cont.innerHTML = ''; return; }
  cont.innerHTML = fotosActuales.map((f, idx) =>
    `<img src="${f}" class="${idx === fotoIndex ? 'active' : ''}" onclick="irAFoto(${idx})" onerror="this.style.display='none'">`
  ).join('');
}

function irAFoto(idx) { fotoIndex = idx; renderFotoActual(); renderThumbs(); }
function prevFoto(e) { if (e) e.stopPropagation(); if (!fotosActuales.length) return; fotoIndex = (fotoIndex - 1 + fotosActuales.length) % fotosActuales.length; renderFotoActual(); renderThumbs(); }
function nextFoto(e) { if (e) e.stopPropagation(); if (!fotosActuales.length) return; fotoIndex = (fotoIndex + 1) % fotosActuales.length; renderFotoActual(); renderThumbs(); }

function actualizarFavBtnModal(a) {
  const btn = document.getElementById('m-fav-btn');
  const activo = !!a.favorito;
  btn.classList.toggle('active', activo);
  btn.innerHTML = activo ? '❤️ En favoritos' : '🤍 Añadir a favoritos';
  btn.onclick = (e) => toggleFavorito(a.id, e);
}

function renderAlertaModal(a) {
  const alertEl = document.getElementById('m-alert');
  const novedad = infoNovedad(a);
  if (novedad) {
    alertEl.style.display = 'block';
    alertEl.className = 'modal-alert' + (novedad.tipo === 'sold' ? ' sold' : '');
    alertEl.textContent = novedad.texto;
  } else {
    alertEl.style.display = 'none';
  }
}

function abrirModal(i) {
  const a = todosLosAnuncios[i];
  if (!a) return;

  anuncioModalId = a.id;
  fotosActuales = (a.fotos && a.fotos.length > 0) ? a.fotos : [];
  fotoIndex = 0;
  renderFotoActual();
  renderThumbs();

  document.getElementById('m-price').textContent = a.precio > 0 ? a.precio.toFixed(0) + '€' : 'Precio a consultar';
  document.getElementById('m-title').textContent = a.titulo || '';
  document.getElementById('m-desc').textContent = a.descripcion || 'Sin descripción.';
  actualizarFavBtnModal(a);
  renderAlertaModal(a);

  // Tags
  const tags = [];
  if (a.envio) tags.push('<span class="tag green">✈ Envío disponible</span>');
  if (a.plataforma) tags.push(`<span class="tag">${a.plataforma}</span>`);
  if (a.estado) tags.push(`<span class="tag">${a.estado}</span>`);
  if (a.termino_busqueda) tags.push(`<span class="tag">🔍 ${a.termino_busqueda}</span>`);
  document.getElementById('m-tags').innerHTML = tags.join('');

  // Info grid
  document.getElementById('m-info').innerHTML = `
    <div class="info-item"><div class="key">📍 Ubicación</div><div class="val">${a.ciudad || '—'}</div></div>
    <div class="info-item"><div class="key">📅 Publicado</div><div class="val">${a.fecha_publicacion || '—'}</div></div>
    <div class="info-item"><div class="key">🔄 Scrapeado</div><div class="val">${a.fecha_scrapeado || '—'}</div></div>
    <div class="info-item"><div class="key">🏪 Plataforma</div><div class="val">${a.plataforma || '—'}</div></div>
  `;

  document.getElementById('m-link').href = a.url || '#';

  document.getElementById('overlay').classList.add('open');
  document.body.style.overflow = 'hidden';
}

function cerrarModal(e) {
  if (e && e.target !== document.getElementById('overlay') && e.type !== 'click') return;
  if (e && e.currentTarget === document.getElementById('overlay') && e.target !== e.currentTarget) return;
  document.getElementById('overlay').classList.remove('open');
  document.body.style.overflow = '';
  anuncioModalId = null;
}

document.addEventListener('keydown', e => {
  const abierto = document.getElementById('overlay').classList.contains('open');
  if (e.key === 'Escape') cerrarModal();
  if (abierto && e.key === 'ArrowLeft') prevFoto();
  if (abierto && e.key === 'ArrowRight') nextFoto();
});

function esc(str) {
  if (!str) return '';
  return str.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

cargar();
cargarStats();
</script>
</body>
</html>"""

# ──────────────────────────────────────────────────────────────────────────
# App y rutas
# ──────────────────────────────────────────────────────────────────────────

app = FastAPI(title="Scraper Relojes")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

inicializar()


@app.get("/api/anuncios")
def api_anuncios(
    precio_min: float = Query(None),
    precio_max: float = Query(None),
    plataforma: str = Query(None),
    #solo_favoritos: bool = Query(False),
    orden: str = Query("precio"),
    limite: int = Query(200),
):
    anuncios = obtener_anuncios(
        plataforma=plataforma,
        precio_min=precio_min,
        precio_max=precio_max,
        solo_activos=False,
        #solo_favoritos=solo_favoritos,
        orden=orden,
        limite=limite,
    )
    for a in anuncios:
        try:
            a["fotos"] = json.loads(a["fotos"]) if a["fotos"] else []
        except Exception:
            a["fotos"] = []
    return JSONResponse(content=anuncios)


@app.get("/api/stats")
def api_stats():
    return JSONResponse(content=estadisticas())

'''
@app.post("/api/favorito/{anuncio_id}")
def api_toggle_favorito(anuncio_id: int):
    resultado = alternar_favorito(anuncio_id)
    if resultado is None:
        return JSONResponse(content={"error": "Anuncio no encontrado"}, status_code=404)
    return JSONResponse(content={"id": anuncio_id, "favorito": resultado})
'''



@app.get("/", response_class=HTMLResponse)
def dashboard():
    return HTMLResponse(content=HTML)


if __name__ == "__main__":
    print("\n" + "="*50)
    print("  🕐 Dashboard de Relojes")
    print("  Abre en tu navegador: http://localhost:8000")
    print("="*50 + "\n")
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")

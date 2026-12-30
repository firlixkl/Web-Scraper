-- Se puede ejecutar siempre al arrancar: solo crea lo que falta.
-- Las fechas son texto ISO en UTC, que ordena y compara bien.
-- Los datos de cada anuncio van en JSON: añadir un campo no obliga a cambiar las tablas.

-- Una fila por anuncio, con lo último que se sabe de él.
CREATE TABLE IF NOT EXISTS anuncios (
    id                       INTEGER PRIMARY KEY,
    plataforma               TEXT NOT NULL,
    id_externo               TEXT NOT NULL,
    url                      TEXT NOT NULL,
    busqueda                 TEXT,           -- la que lo encontró
    datos                    TEXT NOT NULL,  -- JSON
    primera_vez              TEXT NOT NULL,
    ultima_vez               TEXT NOT NULL,
    ultima_ficha             TEXT,           -- última visita con datos
    proxima_ficha            TEXT,           -- cuándo toca otra; vacío si ya no se sigue
    urgente                  INTEGER NOT NULL DEFAULT 0,  -- hay un aviso sin comprobar
    -- Uso personal: panel y bot de Telegram.
    favorito                 INTEGER NOT NULL DEFAULT 0,
    favorito_precio_inicial  REAL,
    favorito_estado_inicial  TEXT,
    oculto                   INTEGER NOT NULL DEFAULT 0,
    notificado               INTEGER NOT NULL DEFAULT 0,
    -- Los más usados, como columnas.
    titulo       TEXT GENERATED ALWAYS AS (json_extract(datos, '$.titulo')),
    descripcion  TEXT GENERATED ALWAYS AS (json_extract(datos, '$.descripcion')),
    precio       REAL GENERATED ALWAYS AS (json_extract(datos, '$.precio')),
    estado       TEXT GENERATED ALWAYS AS (json_extract(datos, '$.estado')),
    fecha_subida TEXT GENERATED ALWAYS AS (json_extract(datos, '$.fecha_subida')),
    UNIQUE (plataforma, id_externo)
);
CREATE INDEX IF NOT EXISTS idx_anuncios_cola ON anuncios (plataforma, urgente, proxima_ficha);

-- Lo visto en cada momento. Solo se añaden filas, nunca se cambian ni se borran.
CREATE TABLE IF NOT EXISTS observaciones (
    id          INTEGER PRIMARY KEY,
    anuncio_id  INTEGER NOT NULL REFERENCES anuncios(id),
    momento     TEXT NOT NULL,
    fuente      TEXT NOT NULL,
    datos       TEXT NOT NULL,  -- JSON; los textos y fotos, solo cuando cambian
    precio      REAL GENERATED ALWAYS AS (json_extract(datos, '$.precio')),
    estado      TEXT GENERATED ALWAYS AS (json_extract(datos, '$.estado')),
    -- Sin contar nuestro corazón.
    favoritos   INTEGER GENERATED ALWAYS AS (max(0, json_extract(datos, '$.favoritos')
                    - COALESCE(json_extract(datos, '$.favorito_mio'), 0)))
);
CREATE INDEX IF NOT EXISTS idx_observaciones ON observaciones (anuncio_id, momento);

CREATE TRIGGER IF NOT EXISTS observaciones_no_cambiar BEFORE UPDATE ON observaciones
BEGIN SELECT RAISE(ABORT, 'El histórico no se modifica'); END;
CREATE TRIGGER IF NOT EXISTS observaciones_no_borrar BEFORE DELETE ON observaciones
BEGIN SELECT RAISE(ABORT, 'El histórico no se borra'); END;

-- Avisos del mercado, con su texto por si luego se quieren clasificar de otra forma.
CREATE TABLE IF NOT EXISTS avisos (
    id          INTEGER PRIMARY KEY,
    anuncio_id  INTEGER NOT NULL REFERENCES anuncios(id),
    visto       TEXT NOT NULL,
    fecha       TEXT NOT NULL,  -- cuándo ocurrió, según el aviso
    tipo        TEXT NOT NULL,
    texto       TEXT NOT NULL,
    precio      REAL            -- el que cite el aviso: rebaja u oferta del vendedor
);
CREATE INDEX IF NOT EXISTS idx_avisos ON avisos (anuncio_id, fecha);

-- Corazones que ha dado el programa. Cada anuncio se intenta una sola vez.
CREATE TABLE IF NOT EXISTS corazones (
    anuncio_id  INTEGER PRIMARY KEY REFERENCES anuncios(id),
    momento     TEXT NOT NULL,
    confirmado  INTEGER NOT NULL  -- si la página mostró después el corazón marcado
);

-- Lo que la extracción leyó en cada versión del texto.
CREATE TABLE IF NOT EXISTS extracciones (
    id              INTEGER PRIMARY KEY,
    anuncio_id      INTEGER NOT NULL REFERENCES anuncios(id),
    momento         TEXT NOT NULL,
    hash_texto      TEXT NOT NULL,
    metodo          TEXT NOT NULL,   -- 'reglas' o el modelo de IA
    version         INTEGER NOT NULL,
    tipo            TEXT NOT NULL,
    marca           TEXT,
    modelo          TEXT,
    referencia      TEXT,
    anio            INTEGER,
    estado_articulo TEXT,
    confianza       REAL NOT NULL,
    dudoso          INTEGER NOT NULL,
    UNIQUE (anuncio_id, hash_texto, metodo, version)
);

-- Consultas hechas a cada mercado, para respetar los límites entre reinicios.
CREATE TABLE IF NOT EXISTS consultas (
    id         INTEGER PRIMARY KEY,
    plataforma TEXT NOT NULL,
    momento    TEXT NOT NULL,
    tipo       TEXT NOT NULL,
    bloqueada  INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_consultas ON consultas (plataforma, momento);

-- Lo vendido, con su último precio pedido (lo que se pagó no es público) y la fecha de
-- venta más temprana que consta: la del aviso, si lo hubo, o la primera vez que se vio.
CREATE VIEW IF NOT EXISTS ventas AS
SELECT v.*, julianday(vendido) - julianday(fecha_subida) AS dias_hasta_venta
FROM (
    SELECT a.id AS anuncio_id, a.plataforma, a.titulo, a.fecha_subida, a.primera_vez,
           (SELECT min(t) FROM (
                SELECT min(momento) AS t FROM observaciones
                 WHERE anuncio_id = a.id AND estado = 'vendido'
                UNION ALL
                SELECT max(fecha) FROM avisos WHERE anuncio_id = a.id AND tipo = 'vendido')
             WHERE t IS NOT NULL) AS vendido,
           (SELECT precio FROM observaciones WHERE anuncio_id = a.id AND precio > 0
             ORDER BY momento DESC, id DESC LIMIT 1) AS ultimo_precio_pedido,
           -- Oferta privada tras nuestro corazón: pista de lo que aceptaba el vendedor.
           (SELECT min(precio) FROM avisos WHERE anuncio_id = a.id AND tipo = 'oferta_vendedor')
               AS mejor_oferta_vendedor
    FROM anuncios a WHERE a.estado = 'vendido') v;

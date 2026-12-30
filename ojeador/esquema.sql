-- Se puede ejecutar siempre al arrancar: solo crea lo que falta.
-- Las fechas son texto ISO en UTC, que ordena y compara bien.

-- Una fila por anuncio, con su último estado conocido.
CREATE TABLE IF NOT EXISTS anuncios (
    id                       INTEGER PRIMARY KEY,
    plataforma               TEXT NOT NULL,
    id_externo               TEXT NOT NULL,
    url                      TEXT NOT NULL,
    titulo                   TEXT NOT NULL,
    descripcion              TEXT,
    precio                   REAL,
    moneda                   TEXT NOT NULL,
    estado                   TEXT NOT NULL
        CHECK (estado IN ('activo','reservado','vendido','retirado')),
    fotos                    TEXT NOT NULL DEFAULT '[]',  -- lista JSON de direcciones
    ciudad                   TEXT,
    envio                    INTEGER,
    termino_busqueda         TEXT,
    fecha_publicacion        TEXT,
    primera_vez              TEXT NOT NULL,
    ultima_vez               TEXT NOT NULL,  -- última captura con datos
    ultima_revision          TEXT NOT NULL,  -- última visita a la ficha, con o sin datos
    -- Uso personal: panel y bot de Telegram.
    favorito                 INTEGER NOT NULL DEFAULT 0,
    favorito_precio_inicial  REAL,
    favorito_estado_inicial  TEXT,
    oculto                   INTEGER NOT NULL DEFAULT 0,
    notificado               INTEGER NOT NULL DEFAULT 0,
    UNIQUE (plataforma, id_externo)
);
CREATE INDEX IF NOT EXISTS idx_anuncios_revision
    ON anuncios (plataforma, ultima_revision) WHERE estado IN ('activo','reservado');

-- Una "foto" por revisión. Solo se añaden filas, nunca se cambian ni se borran.
CREATE TABLE IF NOT EXISTS capturas (
    id          INTEGER PRIMARY KEY,
    anuncio_id  INTEGER NOT NULL REFERENCES anuncios(id),
    momento     TEXT NOT NULL,
    origen      TEXT NOT NULL CHECK (origen IN ('busqueda','seguimiento','importacion')),
    precio      REAL,
    moneda      TEXT NOT NULL,
    estado      TEXT NOT NULL,
    favoritos   INTEGER,
    visitas     INTEGER,
    titulo      TEXT,   -- título y descripción: solo si cambiaron
    descripcion TEXT
);
CREATE INDEX IF NOT EXISTS idx_capturas_anuncio ON capturas (anuncio_id, momento);

CREATE TRIGGER IF NOT EXISTS capturas_no_cambiar BEFORE UPDATE ON capturas
BEGIN SELECT RAISE(ABORT, 'El histórico de capturas no se modifica'); END;
CREATE TRIGGER IF NOT EXISTS capturas_no_borrar BEFORE DELETE ON capturas
BEGIN SELECT RAISE(ABORT, 'El histórico de capturas no se borra'); END;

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

-- Último precio pedido de lo vendido. No es necesariamente lo que se pagó.
CREATE VIEW IF NOT EXISTS ventas AS
SELECT a.id AS anuncio_id, a.plataforma, a.primera_vez, a.fecha_publicacion, v.vista_vendido,
       (SELECT c.precio FROM capturas c
         WHERE c.anuncio_id = a.id AND c.precio > 0 AND c.momento <= v.vista_vendido
         ORDER BY c.momento DESC, c.id DESC LIMIT 1) AS ultimo_precio_pedido,
       a.moneda
FROM anuncios a
JOIN (SELECT anuncio_id, min(momento) AS vista_vendido FROM capturas
       WHERE estado = 'vendido' GROUP BY anuncio_id) v ON v.anuncio_id = a.id
WHERE a.estado = 'vendido';

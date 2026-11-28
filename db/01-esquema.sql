-- =============================================================
--  Seguimiento de Transporte · Grupo F
--  Esquema y datos iniciales de PostgreSQL.
--  Se ejecuta solo la primera vez que arranca el contenedor
--  (montado en /docker-entrypoint-initdb.d/).
-- =============================================================

CREATE SEQUENCE envios_codigo_seq START 1;

-- Rutas: cada una es una lista de puntos [lat, lng] en orden.
CREATE TABLE rutas (
    id       SERIAL PRIMARY KEY,
    nombre   TEXT  NOT NULL,
    origen   TEXT  NOT NULL,
    destino  TEXT  NOT NULL,
    puntos   JSONB NOT NULL
);

-- Unidades de transporte (camiones, motos, vans).
CREATE TABLE unidades (
    id         SERIAL PRIMARY KEY,
    placa      TEXT NOT NULL UNIQUE,
    conductor  TEXT NOT NULL,
    tipo       TEXT NOT NULL DEFAULT 'camion'
               CHECK (tipo IN ('camion', 'van', 'moto')),
    ruta_id    INT  NOT NULL REFERENCES rutas(id),
    estado     TEXT NOT NULL DEFAULT 'activa'
               CHECK (estado IN ('activa', 'mantenimiento'))
);

-- Envíos asignados a una unidad.
CREATE TABLE envios (
    id                 SERIAL PRIMARY KEY,
    codigo             TEXT NOT NULL UNIQUE
                       DEFAULT ('ENV-' || LPAD(nextval('envios_codigo_seq')::text, 5, '0')),
    descripcion        TEXT NOT NULL,
    destinatario       TEXT NOT NULL,
    direccion_destino  TEXT,
    unidad_id          INT  REFERENCES unidades(id),
    estado             TEXT NOT NULL DEFAULT 'pendiente'
                       CHECK (estado IN ('pendiente', 'en_transito', 'entregado')),
    creado             TIMESTAMPTZ NOT NULL DEFAULT now(),
    actualizado        TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Historial de posiciones (lo escribe el simulador GPS).
CREATE TABLE posiciones (
    id          BIGSERIAL PRIMARY KEY,
    unidad_id   INT NOT NULL REFERENCES unidades(id),
    lat         DOUBLE PRECISION NOT NULL,
    lng         DOUBLE PRECISION NOT NULL,
    velocidad   REAL NOT NULL,
    registrado  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_posiciones_unidad_fecha ON posiciones (unidad_id, registrado DESC);
CREATE INDEX idx_envios_unidad_estado   ON envios (unidad_id, estado);

-- ------------------------------ Datos de ejemplo (Panamá)
INSERT INTO rutas (nombre, origen, destino, puntos) VALUES
('R1 · UTP – Casco Viejo', 'Campus Víctor Levi Sasso', 'Casco Viejo',
 '[[9.0234,-79.5320],[9.0160,-79.5300],[9.0050,-79.5345],[8.9930,-79.5420],[8.9830,-79.5480],
   [8.9740,-79.5510],[8.9650,-79.5450],[8.9580,-79.5390],[8.9520,-79.5350]]'),
('R2 · Tocumen – Obarrio', 'Aeropuerto de Tocumen', 'Obarrio',
 '[[9.0714,-79.3835],[9.0620,-79.4030],[9.0480,-79.4280],[9.0300,-79.4500],[9.0105,-79.4710],
   [9.0020,-79.4900],[8.9950,-79.5050],[8.9890,-79.5180]]'),
('R3 · Panamá Pacífico – Av. Balboa', 'Panamá Pacífico', 'Avenida Balboa',
 '[[8.9150,-79.5990],[8.9230,-79.5880],[8.9300,-79.5760],[8.9390,-79.5630],[8.9480,-79.5520],
   [8.9580,-79.5400],[8.9700,-79.5250]]');

INSERT INTO unidades (placa, conductor, tipo, ruta_id) VALUES
('PA-1001', 'Carlos Méndez',  'camion', 1),
('PA-1002', 'Ana Rodríguez',  'van',    2),
('PA-1003', 'Luis Batista',   'camion', 3),
('PA-1004', 'María González', 'moto',   1);

INSERT INTO envios (descripcion, destinatario, direccion_destino, unidad_id, estado) VALUES
('Caja de laptops (5 u.)',       'Ferretería El Puente',  'Casco Viejo, Calle 5ta',     1, 'en_transito'),
('Medicamentos refrigerados',    'Farmacia Central',      'Obarrio, Calle 50',          2, 'en_transito'),
('Repuestos de motor',           'Taller Hermanos Ruiz',  'Av. Balboa, Edif. Bay Mall', 3, 'en_transito'),
('Documentos legales',           'Bufete Arosemena',      'Casco Viejo, Plaza Bolívar', 4, 'en_transito'),
('Material de oficina',          'UTP · Rectoría',        'Casco Viejo, Calle 3ra',     1, 'pendiente'),
('Equipos de red (switches)',    'Datacenter Obarrio',    'Obarrio, Torre Global',      2, 'pendiente'),
('Electrodomésticos',            'Hogar Plus',            'Av. Balboa, Local 12',       3, 'pendiente'),
('Paquete de libros',            'Biblioteca Municipal',  'Casco Viejo, Av. Central',   4, 'entregado');

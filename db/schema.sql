-- =====================================================================
-- Sistema de triage y turnos para urgencia APS
-- Esquema de base de datos para PostgreSQL
-- =====================================================================
--
-- PASO 1 (conectado a la base "postgres", ejecuta UNA línea a la vez):
--
--   CREATE USER triage_app WITH PASSWORD 'cambia_esta_clave_larga';
--   CREATE DATABASE triage OWNER triage_app;
--
-- PASO 2: abre una consola de consultas (Query Tool) sobre la base
-- "triage" y ejecuta todo este archivo, conectado como el usuario
-- "postgres" (es el que tiene permisos para crear tablas y dar permisos).
--
-- Los usuarios (con su contraseña hasheada) los crea el backend, porque
-- el hash Argon2 no se puede generar desde SQL.
-- =====================================================================

BEGIN;

-- ---------------------------------------------------------------------
-- Números de turno: A-001, A-002, ...
-- Para reiniciar la numeración cada día, el backend puede ejecutar
-- ALTER SEQUENCE turno_seq RESTART WITH 1;
-- ---------------------------------------------------------------------
CREATE SEQUENCE turno_seq START 1;

-- ---------------------------------------------------------------------
-- Usuarios del sistema (personal del centro)
-- ---------------------------------------------------------------------
CREATE TABLE usuarios (
    id             SERIAL PRIMARY KEY,
    username       VARCHAR(50)  NOT NULL UNIQUE,
    nombre         VARCHAR(100) NOT NULL,
    password_hash  TEXT         NOT NULL,          -- Argon2, nunca texto plano
    rol            VARCHAR(20)  NOT NULL
                   CHECK (rol IN ('recepcion', 'triage', 'medico', 'admin')),
    activo         BOOLEAN      NOT NULL DEFAULT TRUE,
    creado_en      TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- Pacientes
-- ---------------------------------------------------------------------
CREATE TABLE pacientes (
    id         SERIAL PRIMARY KEY,
    rut        VARCHAR(12)  NOT NULL UNIQUE,       -- formato 12345678-5
    nombre     VARCHAR(80)  NOT NULL,
    creado_en  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- Atenciones: cada llegada a urgencia es un turno
-- ---------------------------------------------------------------------
CREATE TABLE atenciones (
    id               SERIAL PRIMARY KEY,
    codigo_turno     VARCHAR(10) NOT NULL UNIQUE
                     DEFAULT ('A-' || lpad(nextval('turno_seq')::text, 3, '0')),
    paciente_id      INTEGER     NOT NULL REFERENCES pacientes(id),
    motivo           VARCHAR(200) NOT NULL,
    estado           VARCHAR(20) NOT NULL DEFAULT 'esperando_triage'
                     CHECK (estado IN ('esperando_triage', 'en_cola',
                                       'llamado', 'en_box', 'atendido')),
    categoria        SMALLINT    CHECK (categoria BETWEEN 1 AND 5),
    llegada_en       TIMESTAMPTZ NOT NULL DEFAULT now(),
    llamado_en       TIMESTAMPTZ,
    ingreso_box_en   TIMESTAMPTZ,
    fin_en           TIMESTAMPTZ,
    creado_por       INTEGER     NOT NULL REFERENCES usuarios(id),
    -- Si ya pasó por triage, debe tener categoría
    CONSTRAINT categoria_tras_triage
        CHECK (estado = 'esperando_triage' OR categoria IS NOT NULL)
);

-- Acelera el armado de la cola priorizada (categoría, luego llegada)
CREATE INDEX idx_atenciones_cola ON atenciones (estado, categoria, llegada_en);
CREATE INDEX idx_atenciones_paciente ON atenciones (paciente_id);

-- ---------------------------------------------------------------------
-- Evaluación de triage (signos vitales y categoría)
-- Una por atención
-- ---------------------------------------------------------------------
CREATE TABLE evaluaciones_triage (
    id                   SERIAL PRIMARY KEY,
    atencion_id          INTEGER      NOT NULL UNIQUE REFERENCES atenciones(id),
    fc                   SMALLINT     NOT NULL CHECK (fc   BETWEEN 20 AND 250),   -- lpm
    pas                  SMALLINT     NOT NULL CHECK (pas  BETWEEN 40 AND 260),   -- mmHg
    spo2                 SMALLINT     NOT NULL CHECK (spo2 BETWEEN 50 AND 100),   -- %
    temperatura          NUMERIC(3,1) NOT NULL CHECK (temperatura BETWEEN 30 AND 43), -- °C
    categoria_sugerida   SMALLINT     NOT NULL CHECK (categoria_sugerida BETWEEN 1 AND 5),
    categoria_final      SMALLINT     NOT NULL CHECK (categoria_final    BETWEEN 1 AND 5),
    enfermero_id         INTEGER      NOT NULL REFERENCES usuarios(id),
    evaluado_en          TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------
-- Auditoría: registro de quién hizo qué y cuándo
-- Solo se agregan filas (ver permisos más abajo)
-- ---------------------------------------------------------------------
CREATE TABLE auditoria (
    id           BIGSERIAL PRIMARY KEY,
    fecha        TIMESTAMPTZ NOT NULL DEFAULT now(),
    usuario_id   INTEGER     REFERENCES usuarios(id),  -- NULL si el login falló
    username     VARCHAR(50),
    rol          VARCHAR(20),
    accion       VARCHAR(100) NOT NULL,
    codigo_turno VARCHAR(10),
    ip           VARCHAR(45)
);

CREATE INDEX idx_auditoria_fecha ON auditoria (fecha DESC);

-- ---------------------------------------------------------------------
-- Permisos del usuario de la aplicación (mínimo privilegio)
-- ---------------------------------------------------------------------
GRANT SELECT, INSERT, UPDATE, DELETE ON usuarios, pacientes, atenciones,
      evaluaciones_triage TO triage_app;

-- La auditoría es de solo lectura e inserción: nadie la edita ni la borra
GRANT SELECT, INSERT ON auditoria TO triage_app;

GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO triage_app;
ALTER SEQUENCE turno_seq OWNER TO triage_app;

COMMIT;

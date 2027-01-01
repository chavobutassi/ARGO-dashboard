"""
Base central (PostgreSQL) para los datos de operaciones cargados por el usuario.

Se activa solo con DATABASE_URL y ARGO_PASSWORD definidas en el servidor: sin
clave la aplicación es pública y no debe guardar nada. Las cargas no se borran
ni se modifican (lo impide un disparador); vale la más reciente. Cada carga y
cada rechazo quedan en el registro de auditoría.
"""
import json
import logging
import os
import threading

log = logging.getLogger("argo.base")

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS argo_cargas (
    id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    creado   TIMESTAMPTZ NOT NULL DEFAULT now(),
    usuario  TEXT NOT NULL,
    datos    JSONB NOT NULL
);
CREATE TABLE IF NOT EXISTS argo_auditoria (
    id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    creado   TIMESTAMPTZ NOT NULL DEFAULT now(),
    usuario  TEXT NOT NULL,
    accion   TEXT NOT NULL,
    detalle  TEXT NOT NULL
);
CREATE OR REPLACE FUNCTION argo_solo_agregar() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'El historial no se modifica ni se borra';
END $$;
CREATE OR REPLACE TRIGGER argo_cargas_fijas BEFORE UPDATE OR DELETE OR TRUNCATE
    ON argo_cargas FOR EACH STATEMENT EXECUTE FUNCTION argo_solo_agregar();
CREATE OR REPLACE TRIGGER argo_auditoria_fija BEFORE UPDATE OR DELETE OR TRUNCATE
    ON argo_auditoria FOR EACH STATEMENT EXECUTE FUNCTION argo_solo_agregar();
"""
_lista = False
_candado = threading.Lock()


def activa() -> bool:
    return bool(os.environ.get("DATABASE_URL") and os.environ.get("ARGO_PASSWORD"))


def _conectar():
    import psycopg
    global _lista
    con = psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=10)
    if not _lista:
        with _candado:
            if not _lista:
                with con.transaction():
                    con.execute(_ESQUEMA)
                con.commit()
                _lista = True
    return con


def _anotar(con, usuario, accion, detalle):
    con.execute("INSERT INTO argo_auditoria (usuario, accion, detalle) VALUES (%s, %s, %s)",
                (usuario, accion, detalle[:500]))


def guardar(d: dict, usuario: str) -> bool:
    """Guarda una carga validada. False si la base no respondió."""
    try:
        with _conectar() as con:
            con.execute("INSERT INTO argo_cargas (usuario, datos) VALUES (%s, %s)",
                        (usuario, json.dumps(d, ensure_ascii=False)))
            _anotar(con, usuario, "carga", f"{len(d['frentes'])} frentes, "
                    f"{len(d['v_consumo_diario'])} días de consumo, "
                    f"último {d['ultimo_consumo']}")
        return True
    except Exception as e:  # la URL no se registra
        log.warning("No se pudo guardar en la base: %s", type(e).__name__)
        return False


def rechazo(usuario: str, errores: list) -> None:
    try:
        with _conectar() as con:
            _anotar(con, usuario, "carga rechazada", "; ".join(errores))
    except Exception as e:
        log.warning("No se pudo auditar: %s", type(e).__name__)


def ultima():
    """(datos o None, respondió)."""
    try:
        with _conectar() as con:
            fila = con.execute("SELECT datos FROM argo_cargas ORDER BY id DESC LIMIT 1").fetchone()
        return (fila[0] if fila else None), True
    except Exception as e:
        log.warning("No se pudo leer la base: %s", type(e).__name__)
        return None, False

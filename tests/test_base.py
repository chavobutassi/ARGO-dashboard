"""Base central. Corre contra PostgreSQL si está definida TEST_DATABASE_URL."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from operaciones import base, datos

os.environ.pop("DATABASE_URL", None)
os.environ.pop("ARGO_PASSWORD", None)
assert not base.activa()
os.environ["DATABASE_URL"] = "postgresql://x:y@127.0.0.1:1/nada"
assert not base.activa(), "sin clave no se guarda nada"
os.environ["ARGO_PASSWORD"] = "x"
assert base.activa()
assert base.ultima() == (None, False) and base.guardar({}, "u") is False

url = os.environ.get("TEST_DATABASE_URL")
if not url:
    print("Base central: sin TEST_DATABASE_URL, solo casos sin base. OK")
    sys.exit(0)

os.environ["DATABASE_URL"] = url
import psycopg

d = {"frentes": [1], "v_consumo_diario": [1, 2], "ultimo_consumo": "2027-01-01", "v": "ñ'--"}
assert base.guardar(d, "argo")
assert base.guardar({**d, "v": 2}, "argo")
assert base.ultima() == ({**d, "v": 2}, True)
base.rechazo("argo", ["fila 2: mal"])
with psycopg.connect(url, autocommit=True) as con:
    acciones = [f[0] for f in con.execute("SELECT accion FROM argo_auditoria ORDER BY id")]
    assert acciones[-3:] == ["carga", "carga", "carga rechazada"], acciones
    for sql in ("DELETE FROM argo_cargas", "UPDATE argo_cargas SET usuario='x'",
                "TRUNCATE argo_cargas", "DELETE FROM argo_auditoria"):
        try:
            con.execute(sql)
        except psycopg.errors.RaiseException:
            pass
        else:
            raise AssertionError("se pudo: " + sql)
print("Base central: OK")

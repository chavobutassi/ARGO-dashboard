"""
Agrega cada recolección a historial/AAAA-MM.csv (solo se suman filas).
Uso: python scripts/historial.py <carpeta_destino> clima.json mercado.json
"""
import csv
import json
import os
import sys

COLUMNAS = ["obtenido", "fuente", "clave", "indicador", "valor", "fecha_dato"]


def filas(datos: dict):
    base = [datos["obtenido"], datos["fuente"]]
    for zona, cuerpo in datos.get("zonas", {}).items():
        actual = cuerpo["current"]
        for k, v in actual.items():
            if k not in ("time", "interval") and v is not None:
                yield base + [zona, k, v, actual["time"]]
    for simbolo, cuerpo in datos.get("simbolos", {}).items():
        meta = cuerpo["chart"]["result"][0]["meta"]
        yield base + [simbolo, "precio_centavos_bushel",
                      meta["regularMarketPrice"], meta.get("regularMarketTime", "")]


def main(carpeta: str, archivos: list[str]) -> None:
    nuevas = []
    for ruta in archivos:
        if os.path.exists(ruta):
            with open(ruta, encoding="utf-8") as f:
                nuevas += list(filas(json.load(f)))
    if not nuevas:
        return
    os.makedirs(os.path.join(carpeta, "historial"), exist_ok=True)
    destino = os.path.join(carpeta, "historial", f"{nuevas[0][0][:7]}.csv")
    es_nuevo = not os.path.exists(destino)
    with open(destino, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if es_nuevo:
            w.writerow(COLUMNAS)
        w.writerows(nuevas)
    print(f"Historial: {len(nuevas)} filas en {destino}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])

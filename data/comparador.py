"""
Comparador de cultivos: ordena por margen por hectárea los cultivos que el
usuario completó, con un escenario de precio y rinde. Usa solo sus números
(los mismos del margen por hectárea). No interviene en el score de venta ni en
los riesgos, y no reemplaza criterios agronómicos (rotación, suelo, agua).
"""
from data.calendario import CALENDARIO, MESES
from data.margen import calcular

# Orden de los valores que recibe cada cultivo, igual que en margen.calcular
_RINDE, _PRECIO = 0, 1


def comparar(valores_por_cultivo, var_precio_pct=0, var_rinde_pct=0):
    """
    valores_por_cultivo: {cultivo: (rinde, precio, directos, alquiler, flete, comercial)}
    Devuelve (ranking de mayor a menor margen, cultivos sin datos suficientes).
    """
    ranking, faltan = [], []
    for cultivo, valores in valores_por_cultivo.items():
        v = list(valores)
        if "error" in calcular(*v):
            faltan.append(cultivo)
            continue
        v[_PRECIO] *= 1 + var_precio_pct / 100
        v[_RINDE] *= 1 + var_rinde_pct / 100
        ranking.append({"cultivo": cultivo, **calcular(*v)})
    ranking.sort(key=lambda r: r["margen_ha"], reverse=True)
    return ranking, faltan


def proxima_siembra(cultivo, mes):
    """'se siembra ahora' o el próximo mes de siembra según el calendario."""
    meses = CALENDARIO[cultivo]["siembra"]
    if mes in meses:
        return "se siembra ahora"
    for salto in range(1, 13):
        m = (mes - 1 + salto) % 12 + 1
        if m in meses:
            return f"se siembra desde {MESES[m - 1]}"
    return ""

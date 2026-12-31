"""
Margen por hectárea y puntos de indiferencia, calculados solo con lo que carga
el usuario. El precio debe ser el NETO que cobra (la pizarra local ya descuenta
los derechos de exportación). Resultado antes de impuestos y de gastos
financieros. No interviene en el score de venta ni en los riesgos.
"""


def calcular(rinde_qq, precio_usd_tn, directos_usd_ha,
             alquiler_usd_ha=None, flete_usd_tn=None, comercial_pct=None):
    """
    Devuelve un dict con el resultado, o {"error": mensaje}. Los tres primeros
    datos son obligatorios; los vacíos restantes se informan en 'no_incluido'.
    """
    valores = (rinde_qq, precio_usd_tn, directos_usd_ha,
               alquiler_usd_ha, flete_usd_tn, comercial_pct)
    if any(v is not None and v < 0 for v in valores):
        return {"error": "Los valores no pueden ser negativos."}
    if rinde_qq is None or precio_usd_tn is None or directos_usd_ha is None:
        return {"error": "Completá rinde, precio y costos directos."}
    if rinde_qq == 0 or precio_usd_tn == 0:
        return {"error": "El rinde y el precio deben ser mayores que cero."}
    if comercial_pct is not None and comercial_pct >= 100:
        return {"error": "La comercialización debe ser menor que 100 %."}

    alquiler = alquiler_usd_ha or 0
    flete = flete_usd_tn or 0
    queda = 1 - (comercial_pct or 0) / 100       # proporción del ingreso que queda
    rinde_tn = rinde_qq / 10
    fijos = directos_usd_ha + alquiler

    ingreso = rinde_tn * precio_usd_tn
    costo = fijos + flete * rinde_tn + ingreso * (1 - queda)
    neto_por_tn = precio_usd_tn * queda - flete

    return {
        "ingreso_ha": round(ingreso, 2),
        "costo_ha": round(costo, 2),
        "margen_ha": round(ingreso - costo, 2),
        "retorno_pct": round((ingreso - costo) / costo * 100, 1) if costo else None,
        "precio_indiferencia": round((fijos / rinde_tn + flete) / queda, 2),
        # Si cada tonelada no cubre ni flete y comisión, ningún rinde alcanza
        "rinde_indiferencia_qq": round(fijos / neto_por_tn * 10, 1) if neto_por_tn > 0 else None,
        "no_incluido": [n for n, v in (("alquiler", alquiler_usd_ha),
                                       ("flete", flete_usd_tn),
                                       ("comercialización", comercial_pct)) if v is None],
    }

"""
Acceso con clave, opcional. Se activa definiendo ARGO_PASSWORD (y si se quiere
ARGO_USER, por defecto "argo") en el entorno del servidor. Sin esa variable la
aplicación queda pública, como hasta ahora.
"""
import hmac
import os
import time

from flask import Response, request

MAX_FALLOS, VENTANA = 10, 600  # intentos errados por dirección en 10 minutos


def _direccion() -> str:
    # Cabeceras que pone el borde de Render (Cloudflare) y el cliente no puede fijar
    return (request.headers.get("True-Client-IP") or request.headers.get("CF-Connecting-IP")
            or request.remote_addr or "?")


def proteger(server) -> bool:
    clave = os.environ.get("ARGO_PASSWORD")
    if not clave:
        return False
    usuario = os.environ.get("ARGO_USER", "argo")

    fallos: dict = {}

    @server.before_request
    def _verificar():
        ahora, quien = time.monotonic(), _direccion()
        recientes = [t for t in fallos.get(quien, []) if ahora - t < VENTANA]
        if len(recientes) >= MAX_FALLOS:
            return Response("Demasiados intentos. Esperá 10 minutos.", 429,
                            {"Retry-After": str(VENTANA)})
        a = request.authorization
        if a and hmac.compare_digest((a.username or "").encode(), usuario.encode()) \
                and hmac.compare_digest((a.password or "").encode(), clave.encode()):
            return None
        cabeceras = {"WWW-Authenticate": 'Basic realm="ARGO"'}
        if a:  # solo cuenta cuando se envió una clave equivocada
            if len(fallos) > 5000:
                fallos.clear()
            fallos[quien] = recientes + [ahora]
            cabeceras["X-RateLimit-Remaining"] = str(MAX_FALLOS - len(recientes) - 1)
        return Response("Acceso restringido", 401, cabeceras)

    return True

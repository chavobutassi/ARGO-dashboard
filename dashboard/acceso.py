"""
Acceso con clave, opcional. Se activa definiendo ARGO_PASSWORD (y si se quiere
ARGO_USER, por defecto "argo") en el entorno del servidor. Sin esa variable la
aplicación queda pública, como hasta ahora.
"""
import hmac
import os

from flask import Response, request


def proteger(server) -> bool:
    clave = os.environ.get("ARGO_PASSWORD")
    if not clave:
        return False
    usuario = os.environ.get("ARGO_USER", "argo")

    @server.before_request
    def _verificar():
        a = request.authorization
        if a and hmac.compare_digest((a.username or "").encode(), usuario.encode()) \
                and hmac.compare_digest((a.password or "").encode(), clave.encode()):
            return None
        return Response("Acceso restringido", 401, {"WWW-Authenticate": 'Basic realm="ARGO"'})

    return True

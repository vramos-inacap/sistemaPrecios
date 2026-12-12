class CabecerasSeguridadMiddleware:
    """Agrega cabeceras HTTP de defensa en profundidad.

    - Content-Security-Policy: solo se cargan scripts/estilos del propio sitio,
      lo que mitiga XSS (OWASP A03 - Injection).
    - Permissions-Policy: desactiva APIs del navegador que el sistema no usa.
    - Cache-Control: no-store en páginas con sesión (hallazgo de OWASP ZAP, Etapa 3):
      precios, alertas y auditoría no deben quedar guardados en el navegador ni en
      proxies intermedios, por ejemplo en un computador compartido.
    """

    # Solo se permiten archivos del propio sitio y de Bootstrap (cdn.jsdelivr.net).
    CSP = (
        "default-src 'self'; img-src 'self' data:; "
        "style-src 'self' https://cdn.jsdelivr.net; script-src 'self' https://cdn.jsdelivr.net; "
        "font-src 'self' https://cdn.jsdelivr.net; "
        "frame-ancestors 'none'; form-action 'self'; base-uri 'self'"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not request.path.startswith("/admin/"):
            response.setdefault("Content-Security-Policy", self.CSP)
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if getattr(request, "user", None) is not None and request.user.is_authenticated:
            response["Cache-Control"] = "no-cache, no-store, must-revalidate, private"
        return response

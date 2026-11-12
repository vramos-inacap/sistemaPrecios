from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_not_required
from django.core.cache import cache
from django.shortcuts import render
from django.utils.decorators import method_decorator

from auditoria.models import RegistroAuditoria
from auditoria.servicio import obtener_ip, registrar


def _clave_intentos(request):
    usuario = (request.POST.get("username") or "").strip().lower()[:150]
    return f"login-intentos:{obtener_ip(request)}:{usuario}"


@method_decorator(login_not_required, name="dispatch")
class LoginConBloqueoView(auth_views.LoginView):
    """Login que bloquea temporalmente tras N intentos fallidos (anti fuerza bruta).

    El mensaje de error es siempre genérico: no revela si el usuario existe.
    """

    template_name = "cuentas/login.html"
    redirect_authenticated_user = True

    def post(self, request, *args, **kwargs):
        clave = _clave_intentos(request)
        if cache.get(clave, 0) >= settings.LOGIN_MAX_INTENTOS:
            registrar(
                RegistroAuditoria.Accion.LOGIN_BLOQUEADO,
                request=request,
                objeto=request.POST.get("username", "")[:150],
            )
            messages.error(
                request,
                f"Demasiados intentos fallidos. Intenta nuevamente en {settings.LOGIN_BLOQUEO_MINUTOS} minutos.",
            )
            return self.render_to_response(self.get_context_data(form=self.get_form()), status=429)
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        clave = _clave_intentos(self.request)
        intentos = cache.get(clave, 0) + 1
        cache.set(clave, intentos, settings.LOGIN_BLOQUEO_MINUTOS * 60)
        return super().form_invalid(form)

    def form_valid(self, form):
        cache.delete(_clave_intentos(self.request))
        return super().form_valid(form)


def acceso_denegado(request, exception=None):
    return render(request, "403.html", status=403)

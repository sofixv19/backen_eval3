"""
Manejo centralizado de errores de la API (Evaluación 4, punto 4).

Todas las respuestas de error tienen el mismo formato JSON, para que un
sistema externo pueda procesarlas sin adivinar:

    {
        "error": true,
        "codigo": 403,
        "mensaje": "Tu perfil no tiene permiso para realizar esta acción.",
        "detalles": {...}            # solo cuando aporta (ej. errores de validación)
    }

Recomendación de seguridad aplicada (obtenida con IA): los errores
inesperados (500) NUNCA devuelven el detalle técnico (traza, consultas
SQL, rutas del servidor); eso se registra en el log del servidor y al
cliente solo se le entrega un mensaje genérico.
"""
import logging

from django.db import IntegrityError
from django.db.models import ProtectedError
from django.http import Http404, JsonResponse
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError

logger = logging.getLogger('api')

MENSAJES = {
    400: 'Los datos enviados no son válidos. Revisa el campo "detalles".',
    401: 'Debes autenticarte: envía un token de acceso válido en el encabezado '
         '"Authorization: Bearer <token>".',
    403: 'Tu perfil no tiene permiso para realizar esta acción.',
    404: 'El recurso solicitado no existe.',
    405: 'Método HTTP no permitido en este endpoint.',
    409: 'La operación no se puede realizar porque entra en conflicto con otros datos.',
    415: 'Formato no soportado: envía los datos como JSON (Content-Type: application/json).',
    429: 'Demasiadas solicitudes. Espera un momento antes de volver a intentar.',
    500: 'Ocurrió un error interno en el servidor. Intenta nuevamente más tarde.',
}


class Conflicto(exceptions.APIException):
    """409 Conflict: la operación choca con el estado actual de los datos."""
    status_code = status.HTTP_409_CONFLICT
    default_detail = MENSAJES[409]
    default_code = 'conflicto'


def cuerpo_error(codigo, mensaje=None, detalles=None):
    cuerpo = {'error': True, 'codigo': codigo, 'mensaje': mensaje or MENSAJES.get(codigo, 'Error.')}
    if detalles:
        cuerpo['detalles'] = detalles
    return cuerpo


def manejador_errores(exc, context):
    # Errores de integridad de la base de datos -> 409 con mensaje claro.
    if isinstance(exc, ProtectedError):
        relacionados = {type(obj)._meta.verbose_name_plural for obj in exc.protected_objects}
        mensaje = ('No se puede eliminar este registro porque tiene '
                   f'{", ".join(sorted(str(r) for r in relacionados))} asociados.')
        return Response(cuerpo_error(409, mensaje), status=409)
    if isinstance(exc, IntegrityError):
        logger.warning('IntegrityError en la API: %s', exc)
        return Response(cuerpo_error(409), status=409)

    respuesta = exception_handler(exc, context)

    if respuesta is None:
        # Error no controlado: se registra completo en el servidor, pero al
        # cliente solo se le entrega un mensaje genérico.
        logger.exception('Error no controlado en %s', context.get('view').__class__.__name__)
        return Response(cuerpo_error(500), status=500)

    codigo = respuesta.status_code
    detalles = None
    mensaje = MENSAJES.get(codigo)

    if isinstance(exc, exceptions.ValidationError):
        detalles = respuesta.data
    elif isinstance(exc, (InvalidToken, TokenError)):
        mensaje = 'El token no es válido o ya expiró. Obtén uno nuevo en /api/token/ o renuévalo en /api/token/refresh/.'
    elif isinstance(exc, exceptions.NotAuthenticated):
        mensaje = MENSAJES[401]
    elif isinstance(exc, exceptions.AuthenticationFailed):
        if exc.get_codes() == 'no_active_account':
            mensaje = 'Usuario o contraseña incorrectos.'
        else:
            mensaje = 'No se pudo autenticar con el token enviado. Inicia sesión nuevamente.'
    elif isinstance(exc, exceptions.Throttled):
        mensaje = f'Demasiadas solicitudes. Intenta nuevamente en {exc.wait or 60:.0f} segundos.'
    elif isinstance(exc, (Conflicto, exceptions.PermissionDenied)) and isinstance(respuesta.data, dict):
        mensaje = str(respuesta.data.get('detail', mensaje))
    elif isinstance(exc, (exceptions.NotFound, Http404)):
        mensaje = MENSAJES[404]

    respuesta.data = cuerpo_error(codigo, mensaje, detalles)
    return respuesta


# --- Rutas que no existen o fallan fuera de las vistas de la API ---------
# Si alguien pide /api/algo-que-no-existe, se responde JSON (no la página
# HTML del sitio web), para que el consumidor externo pueda procesarlo.

def es_ruta_api(request):
    return request.path.startswith('/api/')


def json_404(request):
    return JsonResponse(cuerpo_error(404, 'El endpoint solicitado no existe. Revisa la documentación en /api/docs/.'),
                        status=404)


def json_500(request):
    return JsonResponse(cuerpo_error(500), status=500)

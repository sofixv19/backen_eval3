"""
Ejemplos JSON y respuestas documentadas en Swagger/OpenAPI.

Se definen aquí para no ensuciar las vistas: cada endpoint indica sus
posibles códigos HTTP y un ejemplo de lo que recibe y devuelve.
"""
from drf_spectacular.utils import OpenApiExample, OpenApiResponse

from .errores import MENSAJES


def ejemplo_error(codigo, mensaje=None, detalles=None):
    cuerpo = {'error': True, 'codigo': codigo, 'mensaje': mensaje or MENSAJES[codigo]}
    if detalles:
        cuerpo['detalles'] = detalles
    return OpenApiExample(f'Error {codigo}', value=cuerpo, response_only=True, status_codes=[str(codigo)])


def respuesta_error(codigo, descripcion, mensaje=None, detalles=None):
    return OpenApiResponse(description=descripcion, examples=[ejemplo_error(codigo, mensaje, detalles)])


E400 = respuesta_error(400, 'Datos inválidos: el campo "detalles" indica qué corregir.',
                       detalles={'rut': ['El dígito verificador del RUT no es correcto.']})
E401 = respuesta_error(401, 'Falta el token o no es válido / expiró.')
E403 = respuesta_error(403, 'El perfil del usuario no tiene permiso para esta acción.')
E404 = respuesta_error(404, 'No existe un registro con ese ID.')
E409 = respuesta_error(409, 'Conflicto con otros datos (registro protegido o estado no válido).',
                       mensaje='No se puede eliminar este registro porque tiene Solicitudes vecinales asociados.')


def errores(*codigos):
    tabla = {400: E400, 401: E401, 403: E403, 404: E404, 409: E409}
    return {codigo: tabla[codigo] for codigo in codigos}


# --- Ejemplos de cuerpos de petición / respuesta ---------------------------
FUNCIONARIO_ENTRADA = OpenApiExample(
    'Registrar funcionario',
    request_only=True,
    value={'nombre': 'Andrea Morales Vega', 'rut': '15.234.567-4', 'email': 'andrea.morales@laserena.example',
           'telefono': '+56 9 8765 4321', 'delegacion': 1, 'cargo': 1, 'activo': True},
)
FUNCIONARIO_ADMIN = OpenApiExample(
    'Respuesta para Administrador (todos los campos)',
    response_only=True,
    value={'id': 7, 'nombre': 'Andrea Morales Vega', 'rut': '15.234.567-4',
           'email': 'andrea.morales@laserena.example', 'telefono': '+56 9 8765 4321', 'delegacion': 1,
           'delegacion_nombre': 'Centro', 'cargo': 1, 'cargo_nombre': 'Encargado de Delegación',
           'activo': True, 'creado': '2026-11-23T10:15:00-03:00'},
)
FUNCIONARIO_USUARIO = OpenApiExample(
    'Respuesta para perfil Usuario (sin datos sensibles)',
    response_only=True,
    value={'id': 7, 'nombre': 'Andrea Morales Vega', 'delegacion': 1, 'delegacion_nombre': 'Centro',
           'cargo': 1, 'cargo_nombre': 'Encargado de Delegación', 'activo': True,
           'creado': '2026-11-23T10:15:00-03:00'},
)

VECINO_ENTRADA = OpenApiExample(
    'Registrar vecino',
    request_only=True,
    value={'nombre': 'Juan Pérez Rojas', 'rut': '11.111.111-1', 'telefono': '+56 9 1234 5678',
           'email': 'juan.perez@correo.example', 'direccion': 'Av. Francisco de Aguirre 123', 'delegacion': 1},
)
VECINO_ADMIN = OpenApiExample(
    'Respuesta para Administrador (todos los campos)',
    response_only=True,
    value={'id': 3, 'nombre': 'Juan Pérez Rojas', 'rut': '11.111.111-1', 'telefono': '+56 9 1234 5678',
           'email': 'juan.perez@correo.example', 'direccion': 'Av. Francisco de Aguirre 123', 'delegacion': 1,
           'delegacion_nombre': 'Centro', 'creado': '2026-11-23T10:20:00-03:00'},
)
VECINO_USUARIO = OpenApiExample(
    'Respuesta para perfil Usuario (sin datos sensibles)',
    response_only=True,
    value={'id': 3, 'nombre': 'Juan Pérez Rojas', 'delegacion': 1, 'delegacion_nombre': 'Centro',
           'creado': '2026-11-23T10:20:00-03:00', 'rut_parcial': '**.***.111-1'},
)

SOLICITUD_ENTRADA = OpenApiExample(
    'Registrar solicitud vecinal',
    request_only=True,
    value={'vecino': 3, 'delegacion': 1, 'funcionario': 1, 'tipo': 'Reclamo', 'prioridad': 'Alta',
           'descripcion': 'Luminaria apagada hace dos semanas en la esquina del pasaje Los Aromos.'},
)
SOLICITUD_ADMIN = OpenApiExample(
    'Respuesta para Administrador',
    response_only=True,
    value={'id': 4, 'codigo': 'SOL-00004',
           'vecino_detalle': {'id': 3, 'nombre': 'Juan Pérez Rojas', 'rut': '11.111.111-1',
                              'telefono': '+56 9 1234 5678', 'email': 'juan.perez@correo.example'},
           'delegacion': 1, 'delegacion_nombre': 'Centro',
           'funcionario_detalle': {'id': 1, 'nombre': 'Carlos Ruiz Araya',
                                   'email': 'carlos.ruiz@laserena.example', 'telefono': '+56 9 5555 0001'},
           'tipo': 'Reclamo', 'prioridad': 'Alta',
           'descripcion': 'Luminaria apagada hace dos semanas en la esquina del pasaje Los Aromos.',
           'estado': 'Abierta', 'respuesta': '', 'foto_url': None, 'registrada_por': 'sofia',
           'fecha': '2026-11-23T10:30:00-03:00', 'fecha_cierre': None},
)
SOLICITUD_USUARIO = OpenApiExample(
    'Respuesta para perfil Usuario',
    response_only=True,
    value={'id': 4, 'codigo': 'SOL-00004', 'vecino_detalle': {'id': 3, 'nombre': 'Juan Pérez Rojas'},
           'delegacion': 1, 'delegacion_nombre': 'Centro',
           'funcionario_detalle': {'id': 1, 'nombre': 'Carlos Ruiz Araya'},
           'tipo': 'Reclamo', 'prioridad': 'Alta',
           'descripcion': 'Luminaria apagada hace dos semanas en la esquina del pasaje Los Aromos.',
           'estado': 'Abierta', 'respuesta': '', 'foto_url': None, 'registrada_por': 'administrativo',
           'fecha': '2026-11-23T10:30:00-03:00', 'fecha_cierre': None},
)
CERRAR_ENTRADA = OpenApiExample(
    'Cerrar solicitud',
    request_only=True,
    value={'respuesta': 'Se reparó la luminaria el 24/11 con la cuadrilla de alumbrado público.'},
)

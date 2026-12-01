"""
Permisos de la API.

PermisosPorPerfil extiende DjangoModelPermissions de DRF: cada método HTTP
exige el permiso de Django correspondiente al modelo. Así la API respeta
exactamente los mismos permisos que los grupos tienen en la aplicación web:

    GET    -> view_<modelo>     (DRF por defecto no lo exige; aquí sí)
    POST   -> add_<modelo>
    PUT    -> change_<modelo>
    PATCH  -> change_<modelo>
    DELETE -> delete_<modelo>

Si el usuario no tiene el permiso, la API responde 403 Forbidden.
"""
from rest_framework.permissions import DjangoModelPermissions


class PermisosPorPerfil(DjangoModelPermissions):
    perms_map = {
        'GET': ['%(app_label)s.view_%(model_name)s'],
        'OPTIONS': [],
        'HEAD': ['%(app_label)s.view_%(model_name)s'],
        'POST': ['%(app_label)s.add_%(model_name)s'],
        'PUT': ['%(app_label)s.change_%(model_name)s'],
        'PATCH': ['%(app_label)s.change_%(model_name)s'],
        'DELETE': ['%(app_label)s.delete_%(model_name)s'],
    }
    message = 'Tu perfil no tiene permiso para realizar esta acción.'

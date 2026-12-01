"""
Roles de la API (Evaluación 4, punto 5 "Protección de datos sensibles").

La pauta define dos niveles de información:

- Perfil Administrador -> ve todos los campos, incluida la información
  sensible. En el SGR corresponde al grupo "Administrador" (y al
  superusuario).
- Perfil Usuario -> ve solo los campos públicos y operacionales. En el SGR
  corresponde a los grupos "Supervisor" y "Administrativo".

Se reutilizan los mismos grupos de Django creados en la Evaluación 3
(comando crear_grupos), así la web y la API aplican las mismas reglas.
"""

GRUPO_ADMINISTRADOR = 'Administrador'
PERFILES = ('Administrador', 'Supervisor', 'Administrativo')


def es_administrador(usuario):
    if not usuario or not usuario.is_authenticated:
        return False
    return usuario.is_superuser or usuario.groups.filter(name=GRUPO_ADMINISTRADOR).exists()


def nombre_perfil(usuario):
    """Nombre del perfil del usuario ("Administrador", "Supervisor"...)."""
    if usuario.is_superuser:
        return 'Administrador'
    grupo = usuario.groups.filter(name__in=PERFILES).values_list('name', flat=True).first()
    return grupo or 'Sin perfil'


def nivel_acceso(usuario):
    return 'completo' if es_administrador(usuario) else 'público'

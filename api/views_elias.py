"""Endpoints de Elías para Delegaciones, Categorías y Registrar actividad."""
from django.db.models.deletion import ProtectedError
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from delegaciones.models import Delegacion
from gestion.models import Actividad, Categoria

from . import esquema as ej
from .errores import Conflicto
from .permisos import PermisosPorPerfil
from .serializers import (ActividadSerializer, CategoriaSerializer, DelegacionResumenSerializer,
                          DelegacionSerializer)
from .views import MixinSerializerPorPerfil, PARAM_BUSQUEDA, PARAM_DELEGACION

DELEGACION_ENTRADA = OpenApiExample(
    'Registrar delegación',
    request_only=True,
    value={'nombre': 'Norte', 'encargado': 'Andrea Morales', 'direccion': 'Avenida Norte 456',
           'telefono': '+56 9 8765 4321', 'email': 'norte@laserena.example',
           'territorio': 'Sector Norte', 'enfoque': 'Atención territorial.'},
)
DELEGACION_ADMIN = OpenApiExample(
    'Respuesta para Administrador',
    response_only=True,
    value={'id': 2, 'nombre': 'Norte', 'slug': 'norte', 'encargado': 'Andrea Morales',
           'direccion': 'Avenida Norte 456', 'telefono': '+56 9 8765 4321',
           'email': 'norte@laserena.example', 'territorio': 'Sector Norte',
           'enfoque': 'Atención territorial.'},
)
DELEGACION_PUBLICA = OpenApiExample(
    'Respuesta para otros perfiles (sin datos de contacto)',
    response_only=True,
    value={'id': 2, 'nombre': 'Norte', 'territorio': 'Sector Norte'},
)
DELEGACION_LISTA_ADMIN = OpenApiExample(
    'Lista para Administrador',
    response_only=True,
    value=[DELEGACION_ADMIN.value],
)
DELEGACION_LISTA_PUBLICA = OpenApiExample(
    'Lista para otros perfiles',
    response_only=True,
    value=[DELEGACION_PUBLICA.value],
)
CATEGORIA_ENTRADA = OpenApiExample(
    'Registrar categoría', request_only=True,
    value={'nombre': 'Social', 'descripcion': 'Actividades comunitarias.'},
)
CATEGORIA_LISTA = OpenApiExample(
    'Lista de categorías', response_only=True,
    value={'count': 1, 'next': None, 'previous': None,
           'results': [{'id': 1, 'nombre': 'Social', 'descripcion': 'Actividades comunitarias.'}]},
)
ACTIVIDAD_ENTRADA = OpenApiExample(
    'Registrar actividad', request_only=True,
    value={'codigo': 'ACT-001', 'fecha': '2026-12-01', 'delegacion': 1, 'categoria': 1,
           'descripcion': 'Jornada comunitaria de limpieza del sector.',
           'funcionario': 'Equipo municipal'},
)
ACTIVIDAD_RESPUESTA = OpenApiExample(
    'Actividad registrada', response_only=True,
    value={'id': 1, 'codigo': 'ACT-001', 'fecha': '2026-12-01',
           'delegacion': 1, 'delegacion_nombre': 'Centro', 'categoria': 1,
           'categoria_nombre': 'Social',
           'descripcion': 'Jornada comunitaria de limpieza del sector.',
           'funcionario': 'Equipo municipal', 'estado': 'Pendiente', 'foto_evidencia': None},
)
ACTIVIDAD_LISTA = OpenApiExample(
    'Lista de actividades', response_only=True,
    value={'count': 1, 'next': None, 'previous': None, 'results': [ACTIVIDAD_RESPUESTA.value]},
)


@extend_schema_view(
    list=extend_schema(summary='Listar delegaciones', parameters=[PARAM_BUSQUEDA],
                       examples=[DELEGACION_LISTA_ADMIN, DELEGACION_LISTA_PUBLICA],
                       responses={200: DelegacionSerializer(many=True), **ej.errores(401, 403)}),
    retrieve=extend_schema(summary='Ver una delegación',
                           examples=[DELEGACION_ADMIN, DELEGACION_PUBLICA],
                           responses={200: DelegacionSerializer, **ej.errores(401, 403, 404)}),
    create=extend_schema(summary='Registrar delegación', examples=[DELEGACION_ENTRADA],
                         responses={201: DelegacionSerializer, **ej.errores(400, 401, 403)}),
    update=extend_schema(summary='Modificar delegación', examples=[DELEGACION_ENTRADA],
                         responses={200: DelegacionSerializer, **ej.errores(400, 401, 403, 404)}),
    partial_update=extend_schema(summary='Modificar algunos campos de una delegación',
                                 examples=[DELEGACION_ENTRADA],
                                 responses={200: DelegacionSerializer, **ej.errores(400, 401, 403, 404)}),
    destroy=extend_schema(summary='Eliminar delegación',
                          description='No se puede eliminar si tiene funcionarios, vecinos u otros registros asociados.',
                          responses={204: OpenApiResponse(description='Eliminada.'),
                                     **ej.errores(401, 403, 404, 409)}),
)
class DelegacionViewSet(MixinSerializerPorPerfil, viewsets.ModelViewSet):
    """Mantenedor; otros perfiles solo ven los campos del catálogo."""
    queryset = Delegacion.objects.order_by('nombre')
    permission_classes = [IsAuthenticated, PermisosPorPerfil]
    serializer_admin = DelegacionSerializer
    serializer_publico = DelegacionResumenSerializer
    busqueda_admin = ('nombre', 'encargado', 'direccion', 'email', 'territorio')
    busqueda_publica = ('nombre', 'territorio')
    pagination_class = None

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError:
            raise Conflicto('No se puede eliminar una delegación que tiene registros asociados.')


@extend_schema_view(
    list=extend_schema(summary='Listar categorías', parameters=[PARAM_BUSQUEDA],
                       examples=[CATEGORIA_LISTA],
                       responses={200: CategoriaSerializer(many=True), **ej.errores(401, 403)}),
    retrieve=extend_schema(summary='Ver una categoría',
                           examples=[OpenApiExample('Categoría', response_only=True,
                                                    value={'id': 1, 'nombre': 'Social',
                                                           'descripcion': 'Actividades comunitarias.'})],
                           responses={200: CategoriaSerializer, **ej.errores(401, 403, 404)}),
    create=extend_schema(summary='Registrar categoría', examples=[CATEGORIA_ENTRADA],
                         responses={201: CategoriaSerializer, **ej.errores(400, 401, 403)}),
    update=extend_schema(summary='Modificar categoría', examples=[CATEGORIA_ENTRADA],
                         responses={200: CategoriaSerializer, **ej.errores(400, 401, 403, 404)}),
    partial_update=extend_schema(summary='Modificar algunos campos de una categoría',
                                 examples=[CATEGORIA_ENTRADA],
                                 responses={200: CategoriaSerializer, **ej.errores(400, 401, 403, 404)}),
    destroy=extend_schema(summary='Eliminar categoría',
                          description='No se puede eliminar una categoría que ya está asignada a actividades.',
                          responses={204: OpenApiResponse(description='Eliminada.'),
                                     **ej.errores(401, 403, 404, 409)}),
)
class CategoriaViewSet(viewsets.ModelViewSet):
    """Mantenedor de categorías de actividades."""
    queryset = Categoria.objects.order_by('nombre')
    serializer_class = CategoriaSerializer
    permission_classes = [IsAuthenticated, PermisosPorPerfil]
    search_fields = ('nombre', 'descripcion')
    ordering_fields = ('nombre',)

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError:
            raise Conflicto('No se puede eliminar una categoría asignada a actividades.')


@extend_schema_view(
    list=extend_schema(summary='Listar actividades', parameters=[
        PARAM_BUSQUEDA, PARAM_DELEGACION,
        OpenApiParameter('categoria', int, description='Filtra por ID de categoría.'),
        OpenApiParameter('estado', str, enum=Actividad.Estado.values)],
        examples=[ACTIVIDAD_LISTA],
        responses={200: ActividadSerializer(many=True), **ej.errores(401, 403)}),
    retrieve=extend_schema(summary='Ver una actividad',
                           examples=[ACTIVIDAD_RESPUESTA],
                           responses={200: ActividadSerializer, **ej.errores(401, 403, 404)}),
    create=extend_schema(
        summary='Registrar actividad',
        description='Relaciona una delegación y una categoría. El código se normaliza a mayúsculas.',
        examples=[ACTIVIDAD_ENTRADA, ACTIVIDAD_RESPUESTA],
        responses={201: ActividadSerializer, **ej.errores(400, 401, 403)}),
    update=extend_schema(summary='Modificar actividad', examples=[ACTIVIDAD_ENTRADA],
                         responses={200: ActividadSerializer, **ej.errores(400, 401, 403, 404)}),
    partial_update=extend_schema(summary='Modificar algunos campos de una actividad',
                                 examples=[ACTIVIDAD_ENTRADA],
                                 responses={200: ActividadSerializer, **ej.errores(400, 401, 403, 404)}),
    destroy=extend_schema(summary='Eliminar actividad',
                          responses={204: OpenApiResponse(description='Eliminada.'),
                                     **ej.errores(401, 403, 404)}),
)
class ActividadViewSet(viewsets.ModelViewSet):
    """Transacción Registrar actividad: relaciona delegación y categoría."""
    queryset = Actividad.objects.select_related('delegacion', 'categoria').order_by('-fecha', 'codigo')
    serializer_class = ActividadSerializer
    permission_classes = [IsAuthenticated, PermisosPorPerfil]
    search_fields = ('codigo', 'descripcion', 'delegacion__nombre', 'categoria__nombre')
    ordering_fields = ('fecha', 'codigo', 'estado')

    def get_queryset(self):
        queryset = super().get_queryset()
        parametros = self.request.query_params
        if parametros.get('estado') in Actividad.Estado.values:
            queryset = queryset.filter(estado=parametros['estado'])
        delegacion = parametros.get('delegacion')
        if delegacion and delegacion.isdigit():
            queryset = queryset.filter(delegacion_id=delegacion)
        categoria = parametros.get('categoria')
        if categoria and categoria.isdigit():
            queryset = queryset.filter(categoria_id=categoria)
        return queryset

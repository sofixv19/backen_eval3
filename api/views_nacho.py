"""Vistas de la API de Ignacio."""
from django.db import transaction
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, viewsets
from rest_framework.permissions import IsAuthenticated

from cargos.models import CargoFuncion, MetaProyecto
from gestion.models import Actividad, SeguimientoActividad

from .permisos import PermisosPorPerfil
from .serializers_nacho import (CargoPublicoSerializer, CargoSerializer, MetaPublicaSerializer, 
                                MetaSerializer, SeguimientoPublicoSerializer, SeguimientoSerializer)
from .views import MixinSerializerPorPerfil

@extend_schema_view(
    list=extend_schema(summary='Listar cargos', tags=['cargos']),
    retrieve=extend_schema(summary='Ver un cargo', tags=['cargos']),
    create=extend_schema(summary='Registrar cargo', tags=['cargos']),
    update=extend_schema(summary='Modificar cargo', tags=['cargos']),
    partial_update=extend_schema(summary='Modificar algunos campos del cargo', tags=['cargos']),
    destroy=extend_schema(summary='Eliminar cargo (409 si tiene funcionarios)', tags=['cargos']),
)
class CargoViewSet(MixinSerializerPorPerfil, viewsets.ModelViewSet):
    """Mantenedor - Cargos municipales."""
    queryset = CargoFuncion.objects.order_by('nombre_cargo')
    permission_classes = [IsAuthenticated, PermisosPorPerfil]
    serializer_admin = CargoSerializer
    serializer_publico = CargoPublicoSerializer
    busqueda_admin = ('nombre_cargo', 'descripcion')
    busqueda_publica = ('nombre_cargo',)

@extend_schema_view(
    list=extend_schema(summary='Listar metas', tags=['metas'],
                       parameters=[OpenApiParameter('cargo', int, description='Filtra por ID de cargo.')]),
    retrieve=extend_schema(summary='Ver una meta', tags=['metas']),
    create=extend_schema(summary='Registrar meta', tags=['metas']),
    update=extend_schema(summary='Modificar meta', tags=['metas']),
    partial_update=extend_schema(summary='Modificar algunos campos de la meta', tags=['metas']),
    destroy=extend_schema(summary='Eliminar meta', tags=['metas']),
)
class MetaViewSet(MixinSerializerPorPerfil, viewsets.ModelViewSet):
    """Mantenedor - Metas institucionales por cargo (suma máxima 100% por cargo)."""
    queryset = MetaProyecto.objects.select_related('cargo').order_by('cargo__nombre_cargo', 'item_medible')
    permission_classes = [IsAuthenticated, PermisosPorPerfil]
    serializer_admin = MetaSerializer
    serializer_publico = MetaPublicaSerializer
    busqueda_admin = ('item_medible', 'cargo__nombre_cargo')
    busqueda_publica = ('item_medible', 'cargo__nombre_cargo')

    def get_queryset(self):
        qs = super().get_queryset()
        cargo = self.request.query_params.get('cargo')
        return qs.filter(cargo_id=cargo) if cargo and cargo.isdigit() else qs

@extend_schema_view(
    list=extend_schema(summary='Listar seguimientos', tags=['seguimientos'],
                       parameters=[OpenApiParameter('actividad', int, description='Filtra por ID de actividad.')]),
    retrieve=extend_schema(summary='Ver un seguimiento', tags=['seguimientos']),
    create=extend_schema(summary='Registrar seguimiento (cambia el estado de la actividad)', tags=['seguimientos']),
)
class SeguimientoViewSet(MixinSerializerPorPerfil, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                         mixins.CreateModelMixin, viewsets.GenericViewSet):
    """Transacción - Seguimiento de actividad: registra un cambio de estado con observación.
    Es historial, por eso no se modifica ni se elimina."""
    queryset = SeguimientoActividad.objects.select_related('actividad', 'responsable').order_by('-fecha')
    permission_classes = [IsAuthenticated, PermisosPorPerfil]
    serializer_admin = SeguimientoSerializer
    serializer_publico = SeguimientoPublicoSerializer
    busqueda_admin = ('actividad__codigo', 'observacion')
    busqueda_publica = ('actividad__codigo', 'observacion')

    def get_queryset(self):
        qs = super().get_queryset()
        actividad = self.request.query_params.get('actividad')
        return qs.filter(actividad_id=actividad) if actividad and actividad.isdigit() else qs

    def perform_create(self, serializer):
        # Se guardan juntos el seguimiento y el nuevo estado de la actividad:
        # si algo falla, no se guarda ninguno de los dos.
        with transaction.atomic():
            actividad = Actividad.objects.select_for_update().get(pk=serializer.validated_data['actividad'].pk)
            serializer.save(actividad=actividad, responsable=self.request.user, estado_anterior=actividad.estado)
            actividad.estado = serializer.validated_data['estado_nuevo']
            actividad.save(update_fields=['estado'])
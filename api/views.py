"""
Vistas (endpoints) de la API RESTful — Evaluación Sumativa 4.

Recursos expuestos (todos bajo /api/v1/ y protegidos con JWT):

- funcionarios/   Mantenedor 1  -> GET, POST, PUT, PATCH, DELETE
- vecinos/        Mantenedor 2  -> GET, POST, PUT, PATCH, DELETE
- solicitudes/    Transacción   -> GET, POST, PUT, PATCH, DELETE + POST cerrar/
                  (relaciona Vecino + Delegación + Funcionario)
- delegaciones/                  -> mantenedor (otros perfiles ven solo el catálogo)
- categorias/                    -> mantenedor de categorías
- actividades/                   -> transacción Registrar actividad
- cargos/                        -> catálogo de solo lectura
- perfil/                       -> datos y permisos del usuario del token

Control de acceso en tres capas:
1. Autenticación: sin token JWT válido -> 401.
2. Autorización: cada método exige el permiso Django del perfil -> 403.
3. Datos sensibles: el serializer depende del perfil (Administrador ve
   todo; Supervisor/Administrativo no ven RUT, correo, teléfono ni
   dirección).
"""
import uuid

from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import (OpenApiExample, OpenApiParameter, OpenApiResponse, extend_schema,
                                   extend_schema_view, inline_serializer)
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.reverse import reverse
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import (TokenBlacklistView, TokenObtainPairView, TokenRefreshView,
                                            TokenVerifyView)

from atencion.models import SolicitudVecinal, Vecino
from cargos.models import CargoFuncion
from delegaciones.models import Delegacion
from funcionarios.models import Funcionario

from . import esquema as ej
from .errores import Conflicto
from .permisos import PermisosPorPerfil
from .roles import es_administrador, nivel_acceso, nombre_perfil
from .serializers import (CargoResumenSerializer, CerrarSolicitudSerializer, DelegacionResumenSerializer,
                          FuncionarioPublicoSerializer, FuncionarioSerializer, PerfilSerializer,
                          SolicitudPublicaSerializer, SolicitudSerializer, VecinoPublicoSerializer,
                          VecinoSerializer)


# ---------------------------------------------------------------------------
# Autenticación JWT
# ---------------------------------------------------------------------------
class TokenConPerfilSerializer(TokenObtainPairSerializer):
    """Agrega al token (y a la respuesta) el usuario y su perfil, para que la
    aplicación cliente sepa qué mostrar sin hacer otra consulta. No se
    incluyen datos sensibles dentro del token (un JWT se puede decodificar)."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['username'] = user.username
        token['perfil'] = nombre_perfil(user)
        return token

    def validate(self, attrs):
        datos = super().validate(attrs)
        datos['usuario'] = self.user.username
        datos['perfil'] = nombre_perfil(self.user)
        return datos


E429 = OpenApiResponse(description='Demasiados intentos seguidos (máximo 5 por minuto).',
                      examples=[ej.ejemplo_error(429, 'Demasiadas solicitudes. Intenta nuevamente en 42 segundos.')])
TOKEN_INVALIDO = OpenApiResponse(
    description='Token inválido, expirado o ya invalidado.',
    examples=[ej.ejemplo_error(401, 'El token no es válido o ya expiró. Obtén uno nuevo en /api/token/ '
                                    'o renuévalo en /api/token/refresh/.')])


@extend_schema_view(post=extend_schema(
    summary='Obtener tokens (login)',
    examples=[
        OpenApiExample('Credenciales', request_only=True,
                       value={'username': 'sofia', 'password': 'tu-contraseña'}),
        OpenApiExample('Tokens entregados', response_only=True, status_codes=['200'],
                       value={'refresh': 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...',
                              'access': 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...',
                              'usuario': 'sofia', 'perfil': 'Administrador'}),
    ],
    responses={200: TokenConPerfilSerializer,
               401: OpenApiResponse(description='Usuario o contraseña incorrectos.',
                                    examples=[ej.ejemplo_error(401, 'Usuario o contraseña incorrectos.')]),
               400: ej.E400, 429: E429}))
class ObtenerTokenView(TokenObtainPairView):
    """Inicia sesión en la API: recibe usuario y contraseña y entrega un
    **access token** (dura 15 minutos y se envía en cada petición) y un
    **refresh token** (dura 24 horas y sirve para pedir un nuevo access sin
    volver a escribir la contraseña).

    Protección contra fuerza bruta: máximo 5 intentos por minuto."""
    serializer_class = TokenConPerfilSerializer
    throttle_scope = 'login'


@extend_schema_view(post=extend_schema(
    summary='Renovar el access token',
    description='Recibe el refresh token y entrega un access nuevo. Por seguridad también entrega un refresh '
                'nuevo: el anterior queda invalidado (rotación + lista negra).',
    examples=[OpenApiExample('Refresh', request_only=True, value={'refresh': 'eyJhbGciOiJIUzI1NiIs...'})],
    responses={200: OpenApiResponse(description='Tokens renovados.'), 401: TOKEN_INVALIDO, 429: E429}))
class RenovarTokenView(TokenRefreshView):
    throttle_scope = 'login'


@extend_schema_view(post=extend_schema(
    summary='Verificar un token',
    description='Responde 200 si el token es válido y no ha expirado; 401 en caso contrario.',
    responses={200: OpenApiResponse(description='Token válido.'), 401: TOKEN_INVALIDO}))
class VerificarTokenView(TokenVerifyView):
    pass


@extend_schema_view(post=extend_schema(
    summary='Cerrar sesión (invalidar refresh token)',
    description='Agrega el refresh token a la lista negra: ya no podrá usarse para renovar el acceso.',
    examples=[OpenApiExample('Refresh', request_only=True, value={'refresh': 'eyJhbGciOiJIUzI1NiIs...'})],
    responses={200: OpenApiResponse(description='Sesión cerrada.'), 401: TOKEN_INVALIDO}))
class CerrarSesionView(TokenBlacklistView):
    pass


# ---------------------------------------------------------------------------
# Base común de los recursos protegidos
# ---------------------------------------------------------------------------
class MixinSerializerPorPerfil:
    """Elige el serializer según el perfil del usuario autenticado."""
    serializer_admin = None
    serializer_publico = None
    busqueda_admin = ()
    busqueda_publica = ()

    def get_serializer_class(self):
        if es_administrador(getattr(self.request, 'user', None)):
            return self.serializer_admin
        return self.serializer_publico

    @property
    def search_fields(self):
        # El perfil Usuario no puede buscar por campos sensibles (si pudiera
        # buscar por RUT, adivinaría datos que no se le muestran).
        return self.busqueda_admin if es_administrador(getattr(self.request, 'user', None)) else self.busqueda_publica


PARAM_BUSQUEDA = OpenApiParameter('search', str, description='Texto a buscar (por nombre, etc.).')
PARAM_DELEGACION = OpenApiParameter('delegacion', int, description='Filtra por ID de delegación.')


@extend_schema_view(
    list=extend_schema(summary='Listar funcionarios', parameters=[
        PARAM_BUSQUEDA, PARAM_DELEGACION,
        OpenApiParameter('activo', bool, description='true = solo activos, false = solo inactivos.')],
        examples=[ej.FUNCIONARIO_ADMIN, ej.FUNCIONARIO_USUARIO], responses={200: FuncionarioSerializer(many=True),
                                                                            **ej.errores(401, 403)}),
    retrieve=extend_schema(summary='Ver un funcionario', examples=[ej.FUNCIONARIO_ADMIN, ej.FUNCIONARIO_USUARIO],
                           responses={200: FuncionarioSerializer, **ej.errores(401, 403, 404)}),
    create=extend_schema(summary='Registrar funcionario', examples=[ej.FUNCIONARIO_ENTRADA, ej.FUNCIONARIO_ADMIN],
                         responses={201: FuncionarioSerializer, **ej.errores(400, 401, 403)}),
    update=extend_schema(summary='Modificar funcionario (todos los campos)', examples=[ej.FUNCIONARIO_ENTRADA],
                         responses={200: FuncionarioSerializer, **ej.errores(400, 401, 403, 404)}),
    partial_update=extend_schema(summary='Modificar algunos campos de un funcionario',
                                 responses={200: FuncionarioSerializer, **ej.errores(400, 401, 403, 404)}),
    destroy=extend_schema(summary='Eliminar funcionario',
                          description='No se puede eliminar si tiene solicitudes vecinales asignadas (409). '
                                      'En ese caso se recomienda marcarlo como inactivo con PATCH.',
                          responses={204: OpenApiResponse(description='Eliminado.'), **ej.errores(401, 403, 404, 409)}),
)
class FuncionarioViewSet(MixinSerializerPorPerfil, viewsets.ModelViewSet):
    """Mantenedor 1 — Funcionarios municipales.

    El perfil Administrador ve RUT, correo y teléfono; los perfiles
    Supervisor y Administrativo solo ven los datos operacionales."""
    queryset = Funcionario.objects.select_related('delegacion', 'cargo').order_by('nombre')
    permission_classes = [IsAuthenticated, PermisosPorPerfil]
    serializer_admin = FuncionarioSerializer
    serializer_publico = FuncionarioPublicoSerializer
    busqueda_admin = ('nombre', 'rut', 'email', 'cargo__nombre_cargo')
    busqueda_publica = ('nombre', 'cargo__nombre_cargo')
    ordering_fields = ('nombre', 'creado')

    def get_queryset(self):
        qs = super().get_queryset()
        delegacion = self.request.query_params.get('delegacion')
        if delegacion and delegacion.isdigit():
            qs = qs.filter(delegacion_id=delegacion)
        activo = self.request.query_params.get('activo')
        if activo in ('true', 'false'):
            qs = qs.filter(activo=(activo == 'true'))
        return qs


@extend_schema_view(
    list=extend_schema(summary='Listar vecinos', parameters=[PARAM_BUSQUEDA, PARAM_DELEGACION],
                       examples=[ej.VECINO_ADMIN, ej.VECINO_USUARIO],
                       responses={200: VecinoSerializer(many=True), **ej.errores(401, 403)}),
    retrieve=extend_schema(summary='Ver un vecino', examples=[ej.VECINO_ADMIN, ej.VECINO_USUARIO],
                           responses={200: VecinoSerializer, **ej.errores(401, 403, 404)}),
    create=extend_schema(summary='Registrar vecino', examples=[ej.VECINO_ENTRADA, ej.VECINO_ADMIN],
                         responses={201: VecinoSerializer, **ej.errores(400, 401, 403)}),
    update=extend_schema(summary='Modificar vecino (todos los campos)', examples=[ej.VECINO_ENTRADA],
                         responses={200: VecinoSerializer, **ej.errores(400, 401, 403, 404)}),
    partial_update=extend_schema(summary='Modificar algunos campos de un vecino',
                                 responses={200: VecinoSerializer, **ej.errores(400, 401, 403, 404)}),
    destroy=extend_schema(summary='Eliminar vecino',
                          description='No se puede eliminar si tiene solicitudes registradas (409).',
                          responses={204: OpenApiResponse(description='Eliminado.'), **ej.errores(401, 403, 404, 409)}),
)
class VecinoViewSet(MixinSerializerPorPerfil, viewsets.ModelViewSet):
    """Mantenedor 2 — Vecinos atendidos en las delegaciones.

    El perfil Administrador ve RUT, teléfono, correo y dirección; los demás
    perfiles solo ven el nombre, la delegación y un RUT parcial."""
    queryset = Vecino.objects.select_related('delegacion').order_by('nombre')
    permission_classes = [IsAuthenticated, PermisosPorPerfil]
    serializer_admin = VecinoSerializer
    serializer_publico = VecinoPublicoSerializer
    busqueda_admin = ('nombre', 'rut', 'email', 'direccion')
    busqueda_publica = ('nombre',)
    ordering_fields = ('nombre', 'creado')

    def get_queryset(self):
        qs = super().get_queryset()
        delegacion = self.request.query_params.get('delegacion')
        if delegacion and delegacion.isdigit():
            qs = qs.filter(delegacion_id=delegacion)
        return qs


@extend_schema_view(
    list=extend_schema(summary='Listar solicitudes vecinales', parameters=[
        PARAM_BUSQUEDA, PARAM_DELEGACION,
        OpenApiParameter('estado', str, enum=['Abierta', 'Cerrada']),
        OpenApiParameter('prioridad', str, enum=['Baja', 'Media', 'Alta'])],
        examples=[ej.SOLICITUD_ADMIN, ej.SOLICITUD_USUARIO],
        responses={200: SolicitudSerializer(many=True), **ej.errores(401, 403)}),
    retrieve=extend_schema(summary='Ver una solicitud', examples=[ej.SOLICITUD_ADMIN, ej.SOLICITUD_USUARIO],
                           responses={200: SolicitudSerializer, **ej.errores(401, 403, 404)}),
    create=extend_schema(summary='Registrar solicitud vecinal',
                         description='Genera automáticamente el código (SOL-00001) y guarda qué usuario la registró. '
                                     'El funcionario debe estar activo y pertenecer a la delegación indicada.',
                         examples=[ej.SOLICITUD_ENTRADA, ej.SOLICITUD_ADMIN],
                         responses={201: SolicitudSerializer, **ej.errores(400, 401, 403)}),
    update=extend_schema(summary='Modificar solicitud (todos los campos)', examples=[ej.SOLICITUD_ENTRADA],
                         description='Solo se pueden modificar solicitudes abiertas (409 si está cerrada).',
                         responses={200: SolicitudSerializer, **ej.errores(400, 401, 403, 404, 409)}),
    partial_update=extend_schema(summary='Modificar algunos campos de una solicitud',
                                 description='Solo se pueden modificar solicitudes abiertas (409 si está cerrada).',
                                 responses={200: SolicitudSerializer, **ej.errores(400, 401, 403, 404, 409)}),
    destroy=extend_schema(summary='Eliminar solicitud',
                          description='Solo el perfil Administrador, y solo solicitudes abiertas: las cerradas '
                                      'quedan como historial de atención y no se borran (409).',
                          responses={204: OpenApiResponse(description='Eliminada.'),
                                     **ej.errores(401, 403, 404, 409)}),
)
class SolicitudViewSet(MixinSerializerPorPerfil, viewsets.ModelViewSet):
    """Transacción del negocio — Solicitudes vecinales.

    Relaciona un Vecino (mantenedor 2), una Delegación y el Funcionario
    asignado (mantenedor 1), y registra qué usuario la ingresó."""
    queryset = (SolicitudVecinal.objects
                .select_related('vecino', 'delegacion', 'funcionario', 'registrada_por')
                .order_by('-fecha'))
    permission_classes = [IsAuthenticated, PermisosPorPerfil]
    serializer_admin = SolicitudSerializer
    serializer_publico = SolicitudPublicaSerializer
    busqueda_admin = ('codigo', 'vecino__nombre', 'vecino__rut', 'descripcion')
    busqueda_publica = ('codigo', 'vecino__nombre', 'descripcion')
    ordering_fields = ('fecha', 'prioridad', 'estado')

    def get_queryset(self):
        qs = super().get_queryset()
        parametros = self.request.query_params
        if parametros.get('estado') in SolicitudVecinal.Estado.values:
            qs = qs.filter(estado=parametros['estado'])
        if parametros.get('prioridad') in SolicitudVecinal.Prioridad.values:
            qs = qs.filter(prioridad=parametros['prioridad'])
        delegacion = parametros.get('delegacion')
        if delegacion and delegacion.isdigit():
            qs = qs.filter(delegacion_id=delegacion)
        return qs

    def perform_create(self, serializer):
        # Mismo procedimiento que la web: el código definitivo depende del ID,
        # por eso se guarda con un código temporal y se actualiza dentro de la
        # misma transacción (si algo falla, no queda nada a medias).
        with transaction.atomic():
            solicitud = serializer.save(registrada_por=self.request.user,
                                        codigo=f'TMP-{uuid.uuid4().hex[:12]}')
            solicitud.codigo = f'SOL-{solicitud.pk:05d}'
            solicitud.save(update_fields=['codigo'])

    def _exigir_abierta(self, solicitud, accion):
        if solicitud.estado == SolicitudVecinal.Estado.CERRADA:
            raise Conflicto(f'La solicitud {solicitud.codigo} está cerrada y no se puede {accion}.')

    def perform_update(self, serializer):
        self._exigir_abierta(serializer.instance, 'modificar')
        serializer.save()

    def perform_destroy(self, instance):
        self._exigir_abierta(instance, 'eliminar')
        instance.delete()

    @extend_schema(summary='Cerrar solicitud', request=CerrarSolicitudSerializer, examples=[ej.CERRAR_ENTRADA],
                   description='Registra la respuesta entregada al vecino y cambia el estado a "Cerrada". '
                               'Requiere permiso para modificar solicitudes (Administrador o Supervisor).',
                   responses={200: SolicitudSerializer, **ej.errores(400, 401, 403, 404, 409)})
    @action(detail=True, methods=['post'])
    def cerrar(self, request, pk=None):
        if not request.user.has_perm('atencion.change_solicitudvecinal'):
            raise PermissionDenied('Tu perfil no puede cerrar solicitudes.')
        with transaction.atomic():
            solicitud = SolicitudVecinal.objects.select_for_update().get(pk=self.get_object().pk)
            if solicitud.estado == SolicitudVecinal.Estado.CERRADA:
                raise Conflicto(f'La solicitud {solicitud.codigo} ya estaba cerrada.')
            datos = CerrarSolicitudSerializer(data=request.data)
            datos.is_valid(raise_exception=True)
            solicitud.respuesta = datos.validated_data['respuesta']
            solicitud.estado = SolicitudVecinal.Estado.CERRADA
            solicitud.fecha_cierre = timezone.now()
            solicitud.save(update_fields=['respuesta', 'estado', 'fecha_cierre'])
        return Response(self.get_serializer(solicitud).data, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# Catálogos de solo lectura
# ---------------------------------------------------------------------------
@extend_schema_view(list=extend_schema(summary='Listar delegaciones (catálogo)'),
                    retrieve=extend_schema(summary='Ver una delegación'))
class DelegacionViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Catálogo de delegaciones: sirve para saber qué ID usar en los campos
    "delegacion" de funcionarios, vecinos y solicitudes."""
    queryset = Delegacion.objects.order_by('nombre')
    serializer_class = DelegacionResumenSerializer
    permission_classes = [IsAuthenticated, PermisosPorPerfil]
    pagination_class = None


@extend_schema_view(list=extend_schema(summary='Listar cargos (catálogo)'),
                    retrieve=extend_schema(summary='Ver un cargo'))
class CargoViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Catálogo de cargos municipales (para el campo "cargo" del funcionario)."""
    queryset = CargoFuncion.objects.order_by('nombre_cargo')
    serializer_class = CargoResumenSerializer
    permission_classes = [IsAuthenticated, PermisosPorPerfil]
    pagination_class = None


# ---------------------------------------------------------------------------
# Perfil del usuario autenticado e índice de la API
# ---------------------------------------------------------------------------
@extend_schema(summary='Mi perfil', responses={200: PerfilSerializer, **ej.errores(401)},
               description='Devuelve quién es el dueño del token, su perfil y el nivel de acceso a los datos.')
@api_view(['GET'])
@permission_classes([IsAuthenticated])
def mi_perfil(request):
    usuario = request.user
    datos = {
        'id': usuario.id,
        'username': usuario.username,
        'nombre': usuario.get_full_name() or usuario.username,
        'perfil': nombre_perfil(usuario),
        'nivel_acceso': nivel_acceso(usuario),
        'permisos': sorted(p for p in usuario.get_all_permissions()
                           if p.split('.')[0] in ('funcionarios', 'atencion', 'delegaciones', 'gestion')),
    }
    return Response(PerfilSerializer(datos).data)


@extend_schema(summary='Índice de la API', auth=[], tags=['indice'], responses={200: inline_serializer(
    'IndiceApi', {'nombre': serializers.CharField(), 'version': serializers.CharField(),
                  'documentacion': serializers.URLField(), 'endpoints': serializers.DictField()})})
@api_view(['GET'])
@permission_classes([AllowAny])
def indice(request):
    """Punto de entrada público: indica dónde está la documentación y cómo autenticarse."""
    url = lambda nombre: reverse(nombre, request=request)  # noqa: E731
    return Response({
        'nombre': 'API SGR La Serena',
        'version': '1.0.0',
        'documentacion': url('api:swagger'),
        'autenticacion': 'JWT: POST a "token" con username y password; luego enviar '
                         '"Authorization: Bearer <access>" en cada petición.',
        'endpoints': {
            'token': url('api:token'),
            'token_refresh': url('api:token_refresh'),
            'token_verify': url('api:token_verify'),
            'token_logout': url('api:token_logout'),
            'perfil': url('api:perfil'),
            'funcionarios': url('api:funcionario-list'),
            'vecinos': url('api:vecino-list'),
            'solicitudes': url('api:solicitud-list'),
            'delegaciones': url('api:delegacion-list'),
            'cargos': url('api:cargo-list'),
            'categorias': url('api:categoria-list'),
            'actividades': url('api:actividad-list'),
        },
    })

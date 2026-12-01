"""
Rutas de la API (todas comienzan con /api/).

    /api/                      índice público
    /api/docs/                 Swagger UI (documentación interactiva)
    /api/schema/               esquema OpenAPI 3 (YAML/JSON)
    /api/token/                obtener access + refresh (login)
    /api/token/refresh/        renovar el access token
    /api/token/verify/         verificar si un token es válido
    /api/token/logout/         invalidar (blacklist) un refresh token
    /api/v1/...                recursos protegidos
"""
from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter

from . import views
from .errores import json_404

app_name = 'api'

router = DefaultRouter()
router.include_root_view = False
router.register('funcionarios', views.FuncionarioViewSet, basename='funcionario')
router.register('vecinos', views.VecinoViewSet, basename='vecino')
router.register('solicitudes', views.SolicitudViewSet, basename='solicitud')
router.register('delegaciones', views.DelegacionViewSet, basename='delegacion')
router.register('cargos', views.CargoViewSet, basename='cargo')

urlpatterns = [
    path('', views.indice, name='indice'),
    path('schema/', SpectacularAPIView.as_view(), name='schema'),
    path('docs/', SpectacularSwaggerView.as_view(url_name='api:schema'), name='swagger'),
    path('token/', views.ObtenerTokenView.as_view(), name='token'),
    path('token/refresh/', views.RenovarTokenView.as_view(), name='token_refresh'),
    path('token/verify/', views.VerificarTokenView.as_view(), name='token_verify'),
    path('token/logout/', views.CerrarSesionView.as_view(), name='token_logout'),
    path('v1/perfil/', views.mi_perfil, name='perfil'),
    path('v1/', include(router.urls)),
    # Cualquier otra ruta bajo /api/ responde 404 en JSON (no la página HTML).
    re_path(r'^.*$', json_404),
]

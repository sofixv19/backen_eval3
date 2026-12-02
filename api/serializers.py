"""
Serializers de la API (Evaluación 4).

Estrategia de protección de datos sensibles: "serializers diferenciados".
Cada recurso tiene dos versiones:

- <Recurso>Serializer         -> Perfil Administrador: todos los campos.
- <Recurso>PublicoSerializer  -> Perfil Usuario (Supervisor/Administrativo):
  los campos sensibles (RUT, correo, teléfono, dirección) quedan como
  write_only: el usuario PUEDE enviarlos al registrar (si su perfil tiene
  permiso de crear), pero la API NUNCA se los devuelve en las respuestas.

La vista elige cuál usar según el perfil del usuario autenticado
(ver api/views.py -> MixinSerializerPorPerfil).

Las validaciones reutilizan las mismas reglas de los formularios web de la
Evaluación 3 (RUT chileno con dígito verificador, largos mínimos, que el
funcionario pertenezca a la delegación de la solicitud, etc.).
"""
import re
from typing import Optional

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from atencion.models import SolicitudVecinal, Vecino
from cargos.models import CargoFuncion
from delegaciones.models import Delegacion
from funcionarios.models import Funcionario
from funcionarios.rut import validar_rut
from gestion.models import Actividad, Categoria

CAMPOS_SENSIBLES_FUNCIONARIO = ('rut', 'email', 'telefono')
CAMPOS_SENSIBLES_VECINO = ('rut', 'email', 'telefono', 'direccion')


def solo_escritura(campos):
    return {campo: {'write_only': True} for campo in campos}


def limpiar_texto(valor):
    return ' '.join((valor or '').split())


def rut_valido(valor, modelo, instancia):
    """Valida y normaliza el RUT, y revisa que no esté repetido (comparando
    ya normalizado, para que "12345678-5" y "12.345.678-5" choquen)."""
    try:
        rut = validar_rut(valor)
    except DjangoValidationError as error:
        raise serializers.ValidationError(error.messages[0])
    repetido = modelo.objects.filter(rut=rut)
    if instancia is not None:
        repetido = repetido.exclude(pk=instancia.pk)
    if repetido.exists():
        raise serializers.ValidationError(f'Ya existe un registro con el RUT {rut}.')
    return rut


def rut_parcial(rut):
    """'12.345.678-5' -> '**.***.678-5' (sirve para identificar sin exponer)."""
    if not rut or len(rut) < 5:
        return None
    return '**.***.' + rut[-5:]


# ---------------------------------------------------------------------------
# Catálogos de solo lectura (para saber qué ID usar en los formularios)
# ---------------------------------------------------------------------------
class DelegacionResumenSerializer(serializers.ModelSerializer):
    class Meta:
        model = Delegacion
        fields = ['id', 'nombre', 'territorio']


class DelegacionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Delegacion
        fields = ['id', 'nombre', 'slug', 'encargado', 'direccion', 'telefono',
                  'email', 'territorio', 'enfoque']
        read_only_fields = ['slug']

    def validate_nombre(self, valor):
        nombre = limpiar_texto(valor)
        if len(nombre) < 3:
            raise serializers.ValidationError('El nombre debe tener al menos 3 caracteres.')
        return nombre

    def validate_telefono(self, valor):
        telefono = limpiar_texto(valor)
        digitos = telefono.replace(' ', '').lstrip('+')
        if not re.fullmatch(r'\+?[0-9][0-9 ]*', telefono) or not 7 <= len(digitos) <= 15:
            raise serializers.ValidationError('Ingresa un teléfono válido con números, espacios y "+" opcional.')
        return telefono

    def validate_email(self, valor):
        return valor.strip().lower()


class CargoResumenSerializer(serializers.ModelSerializer):
    class Meta:
        model = CargoFuncion
        fields = ['id', 'nombre_cargo', 'vigente']


class CategoriaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Categoria
        fields = ['id', 'nombre', 'descripcion']

    def validate_nombre(self, valor):
        nombre = limpiar_texto(valor)
        if len(nombre) < 3:
            raise serializers.ValidationError('El nombre debe tener al menos 3 caracteres.')
        return nombre


class ActividadSerializer(serializers.ModelSerializer):
    delegacion_nombre = serializers.CharField(source='delegacion.nombre', read_only=True)
    categoria_nombre = serializers.CharField(source='categoria.nombre', read_only=True)
    foto_evidencia = serializers.SerializerMethodField()

    class Meta:
        model = Actividad
        fields = ['id', 'codigo', 'fecha', 'delegacion', 'delegacion_nombre',
                  'categoria', 'categoria_nombre', 'descripcion', 'funcionario',
                  'estado', 'foto_evidencia']
        extra_kwargs = {'codigo': {'validators': []}}

    def validate_codigo(self, valor):
        codigo = valor.strip().upper()
        repetido = Actividad.objects.filter(codigo__iexact=codigo)
        if self.instance is not None:
            repetido = repetido.exclude(pk=self.instance.pk)
        if repetido.exists():
            raise serializers.ValidationError('Ya existe una actividad con ese código.')
        return codigo

    def validate_descripcion(self, valor):
        descripcion = limpiar_texto(valor)
        if len(descripcion) < 10:
            raise serializers.ValidationError('La descripción debe tener al menos 10 caracteres.')
        return descripcion

    def get_foto_evidencia(self, actividad) -> Optional[str]:
        if not actividad.foto_evidencia:
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(actividad.foto_evidencia.url) if request else actividad.foto_evidencia.url


class ActividadPublicaSerializer(ActividadSerializer):
    class Meta(ActividadSerializer.Meta):
        extra_kwargs = {**ActividadSerializer.Meta.extra_kwargs, 'funcionario': {'write_only': True}}


# ---------------------------------------------------------------------------
# Mantenedor 1: Funcionarios
# ---------------------------------------------------------------------------
class FuncionarioSerializer(serializers.ModelSerializer):
    delegacion_nombre = serializers.CharField(source='delegacion.nombre', read_only=True)
    cargo_nombre = serializers.CharField(source='cargo.nombre_cargo', read_only=True)

    class Meta:
        model = Funcionario
        fields = ['id', 'nombre', 'rut', 'email', 'telefono', 'delegacion', 'delegacion_nombre',
                  'cargo', 'cargo_nombre', 'activo', 'creado']
        read_only_fields = ['creado']
        extra_kwargs = {'rut': {'validators': []}}  # la unicidad se revisa ya normalizada

    def validate_nombre(self, valor):
        nombre = limpiar_texto(valor)
        if len(nombre) < 3:
            raise serializers.ValidationError('Escribe el nombre completo (mínimo 3 caracteres).')
        return nombre

    def validate_rut(self, valor):
        return rut_valido(valor, Funcionario, self.instance)

    def validate_email(self, valor):
        return valor.strip().lower()

    def validate_telefono(self, valor):
        telefono = limpiar_texto(valor)
        if telefono and not telefono.replace('+', '').replace(' ', '').isdigit():
            raise serializers.ValidationError('El teléfono solo puede contener números, espacios y "+".')
        return telefono

    def validate_cargo(self, cargo):
        if not cargo.vigente:
            raise serializers.ValidationError(f'El cargo "{cargo}" no está vigente.')
        return cargo


class FuncionarioPublicoSerializer(FuncionarioSerializer):
    class Meta(FuncionarioSerializer.Meta):
        extra_kwargs = {**solo_escritura(CAMPOS_SENSIBLES_FUNCIONARIO), 'rut': {'validators': [], 'write_only': True}}


# ---------------------------------------------------------------------------
# Mantenedor 2: Vecinos
# ---------------------------------------------------------------------------
class VecinoSerializer(serializers.ModelSerializer):
    delegacion_nombre = serializers.CharField(source='delegacion.nombre', read_only=True)

    class Meta:
        model = Vecino
        fields = ['id', 'nombre', 'rut', 'telefono', 'email', 'direccion', 'delegacion',
                  'delegacion_nombre', 'creado']
        read_only_fields = ['creado']
        extra_kwargs = {'rut': {'validators': []}}

    def validate_nombre(self, valor):
        nombre = limpiar_texto(valor)
        if len(nombre) < 3:
            raise serializers.ValidationError('Escribe el nombre completo (mínimo 3 caracteres).')
        return nombre

    def validate_rut(self, valor):
        return rut_valido(valor, Vecino, self.instance)

    def validate_telefono(self, valor):
        telefono = limpiar_texto(valor)
        if not telefono.replace('+', '').replace(' ', '').isdigit():
            raise serializers.ValidationError('El teléfono solo puede contener números, espacios y "+".')
        return telefono

    def validate_direccion(self, valor):
        direccion = limpiar_texto(valor)
        if len(direccion) < 5:
            raise serializers.ValidationError('Escribe una dirección válida.')
        return direccion


class VecinoPublicoSerializer(VecinoSerializer):
    """El perfil Usuario solo ve un RUT parcial ("**.***.678-5") para poder
    distinguir a dos vecinos con el mismo nombre, sin exponer el dato."""
    rut_parcial = serializers.SerializerMethodField()

    class Meta(VecinoSerializer.Meta):
        fields = VecinoSerializer.Meta.fields + ['rut_parcial']
        extra_kwargs = {**solo_escritura(CAMPOS_SENSIBLES_VECINO), 'rut': {'validators': [], 'write_only': True}}

    def get_rut_parcial(self, vecino) -> str:
        return rut_parcial(vecino.rut)


# ---------------------------------------------------------------------------
# Transacción: Solicitud vecinal (relaciona Vecino + Delegación + Funcionario)
# ---------------------------------------------------------------------------
class VecinoContactoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vecino
        fields = ['id', 'nombre', 'rut', 'telefono', 'email']


class VecinoNombreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vecino
        fields = ['id', 'nombre']


class FuncionarioContactoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Funcionario
        fields = ['id', 'nombre', 'email', 'telefono']


class FuncionarioNombreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Funcionario
        fields = ['id', 'nombre']


class SolicitudSerializer(serializers.ModelSerializer):
    MIN_DESCRIPCION = 15

    vecino_detalle = VecinoContactoSerializer(source='vecino', read_only=True)
    funcionario_detalle = FuncionarioContactoSerializer(source='funcionario', read_only=True)
    delegacion_nombre = serializers.CharField(source='delegacion.nombre', read_only=True)
    registrada_por = serializers.SerializerMethodField()
    foto_url = serializers.SerializerMethodField()

    class Meta:
        model = SolicitudVecinal
        fields = ['id', 'codigo', 'vecino', 'vecino_detalle', 'delegacion', 'delegacion_nombre',
                  'funcionario', 'funcionario_detalle', 'tipo', 'prioridad', 'descripcion', 'estado',
                  'respuesta', 'foto_url', 'registrada_por', 'fecha', 'fecha_cierre']
        read_only_fields = ['codigo', 'estado', 'respuesta', 'fecha', 'fecha_cierre']
        extra_kwargs = {
            'vecino': {'write_only': True},
            'funcionario': {'write_only': True},
        }

    def get_registrada_por(self, solicitud) -> str:
        return solicitud.registrada_por.username if solicitud.registrada_por else None

    def get_foto_url(self, solicitud) -> str:
        if not solicitud.foto:
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(solicitud.foto.url) if request else solicitud.foto.url

    def validate_descripcion(self, valor):
        descripcion = limpiar_texto(valor)
        if len(descripcion) < self.MIN_DESCRIPCION:
            raise serializers.ValidationError(
                f'Describe la solicitud con al menos {self.MIN_DESCRIPCION} caracteres.')
        return descripcion

    def validate_funcionario(self, funcionario):
        if not funcionario.activo:
            raise serializers.ValidationError(f'{funcionario.nombre} no está activo y no puede recibir solicitudes.')
        return funcionario

    def validate(self, datos):
        # En PATCH puede venir solo uno de los dos campos: se completa con el actual.
        delegacion = datos.get('delegacion', getattr(self.instance, 'delegacion', None))
        funcionario = datos.get('funcionario', getattr(self.instance, 'funcionario', None))
        if delegacion and funcionario and funcionario.delegacion_id != delegacion.id:
            raise serializers.ValidationError({
                'funcionario': [f'{funcionario.nombre} pertenece a la delegación "{funcionario.delegacion}". '
                                f'Elige un funcionario de "{delegacion}".'],
            })
        return datos


class SolicitudPublicaSerializer(SolicitudSerializer):
    """Perfil Usuario: del vecino y del funcionario solo se ve el nombre."""
    vecino_detalle = VecinoNombreSerializer(source='vecino', read_only=True)
    funcionario_detalle = FuncionarioNombreSerializer(source='funcionario', read_only=True)


class CerrarSolicitudSerializer(serializers.Serializer):
    respuesta = serializers.CharField(help_text='Respuesta o solución entregada al vecino (mínimo 10 caracteres).')

    def validate_respuesta(self, valor):
        respuesta = limpiar_texto(valor)
        if len(respuesta) < 10:
            raise serializers.ValidationError('Describe la respuesta con al menos 10 caracteres.')
        return respuesta


# ---------------------------------------------------------------------------
# Perfil del usuario autenticado
# ---------------------------------------------------------------------------
class PerfilSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    nombre = serializers.CharField()
    perfil = serializers.CharField()
    nivel_acceso = serializers.CharField()
    permisos = serializers.ListField(child=serializers.CharField())

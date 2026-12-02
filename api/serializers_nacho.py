"""API de Ignacio: mantenedores Cargos y Metas, transacción Seguimiento de actividad."""
from rest_framework import serializers

from cargos.models import CargoFuncion, MetaProyecto
from gestion.models import SeguimientoActividad

def limpiar(valor):
    return ' '.join((valor or '').split())

# --------------- Mantenedor 1: Cargos ---------------
class CargoSerializer(serializers.ModelSerializer):
    total_metas = serializers.IntegerField(source='metas.count', read_only=True)

    class Meta:
        model = CargoFuncion
        fields = ['id', 'nombre_cargo', 'descripcion', 'vigente', 'total_metas', 'creado']
        read_only_fields = ['creado']

    def validate_nombre_cargo(self, valor):
        valor = limpiar(valor)
        if len(valor) < 3:
            raise serializers.ValidationError('Escribe el nombre del cargo (mínimo 3 caracteres).')
        return valor

class CargoPublicoSerializer(CargoSerializer):
    """Perfil Usuario: no ve la descripción interna de funciones del cargo."""
    class Meta(CargoSerializer.Meta):
        extra_kwargs = {'descripcion': {'write_only': True}}


# --------------- Mantenedor 2: Metas ---------------
class MetaSerializer(serializers.ModelSerializer):
    cargo_nombre = serializers.CharField(source='cargo.nombre_cargo', read_only=True)

    class Meta:
        model = MetaProyecto
        fields = ['id', 'cargo', 'cargo_nombre', 'item_medible', 'valor_objetivo', 'unidad', 'ponderador', 'creado']
        read_only_fields = ['creado']

    def validate_item_medible(self, valor):
        valor = limpiar(valor)
        if len(valor) < 5:
            raise serializers.ValidationError('Describe la meta (mínimo 5 caracteres).')
        return valor

    def validate_ponderador(self, valor):
        if not 1 <= valor <= 100:
            raise serializers.ValidationError('La ponderación debe estar entre 1 y 100%.')
        return valor

    def validate(self, datos):
        cargo = datos.get('cargo', getattr(self.instance, 'cargo', None))
        ponderador = datos.get('ponderador', getattr(self.instance, 'ponderador', 0))
        if cargo and not cargo.vigente:
            raise serializers.ValidationError({'cargo': [f'El cargo "{cargo}" no está vigente.']})
        
        # Regla del negocio: las metas de un cargo no pueden sumar más de 100%.
        otras = cargo.metas.exclude(pk=getattr(self.instance, 'pk', None)) if cargo else []
        suma = sum(m.ponderador for m in otras) + ponderador
        if suma > 100:
            raise serializers.ValidationError({'ponderador': [
                f'Las metas de "{cargo}" sumarían {suma}%. El máximo es 100%.']})
        return datos

class MetaPublicaSerializer(MetaSerializer):
    """Perfil Usuario: no ve la ponderación ni el valor objetivo (dato interno de evaluación)."""
    class Meta(MetaSerializer.Meta):
        extra_kwargs = {'ponderador': {'write_only': True}, 'valor_objetivo': {'write_only': True}}


# --------------- Transacción: Seguimiento de actividad ---------------
class SeguimientoSerializer(serializers.ModelSerializer):
    actividad_codigo = serializers.CharField(source='actividad.codigo', read_only=True)
    responsable = serializers.SerializerMethodField()

    class Meta:
        model = SeguimientoActividad
        fields = ['id', 'actividad', 'actividad_codigo', 'estado_anterior', 'estado_nuevo', 
                  'observacion', 'responsable', 'fecha']
        read_only_fields = ['estado_anterior', 'fecha']

    def get_responsable(self, seguimiento) -> str:
        return seguimiento.responsable.username if seguimiento.responsable else None

    def validate_observacion(self, valor):
        valor = limpiar(valor)
        if len(valor) < 10:
            raise serializers.ValidationError('Describe el seguimiento con al menos 10 caracteres.')
        return valor

    def validate(self, datos):
        actividad = datos['actividad']
        if datos['estado_nuevo'] == actividad.estado:
            raise serializers.ValidationError({'estado_nuevo': [
                f'La actividad ya está en estado "{actividad.estado}". Elige un estado distinto.']})
        return datos

class SeguimientoPublicoSerializer(SeguimientoSerializer):
    """Perfil Usuario: no ve qué usuario registró el seguimiento."""
    responsable = None

    class Meta(SeguimientoSerializer.Meta):
        fields = [c for c in SeguimientoSerializer.Meta.fields if c != 'responsable']
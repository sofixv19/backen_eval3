from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.test import TestCase
from rest_framework.test import APIClient

from delegaciones.models import Delegacion
from gestion.models import Actividad, Categoria


class APIEliasTests(TestCase):
    def setUp(self):
        usuario = get_user_model()
        self.admin = usuario.objects.create_superuser('admin-api', 'admin@example.com', 'test-password')
        self.lectora = usuario.objects.create_user('lectora-api', password='test-password')
        grupo = Group.objects.create(name='API lector')
        permiso = Permission.objects.get(
            content_type__app_label='delegaciones',
            codename='view_delegacion',
        )
        permiso_actividad = Permission.objects.get(
            content_type__app_label='gestion',
            codename='view_actividad',
        )
        grupo.permissions.add(permiso, permiso_actividad)
        self.lectora.groups.add(grupo)
        self.delegacion = Delegacion.objects.create(
            nombre='Centro',
            encargado='Encargado Centro',
            direccion='Calle Principal 123',
            telefono='+56 9 1234 5678',
            email='centro@example.com',
            territorio='Sector Centro',
            enfoque='Atención comunitaria.',
        )
        self.categoria = Categoria.objects.create(nombre='Social')
        self.client = APIClient()

    def autenticar(self, usuario):
        self.client.force_authenticate(user=usuario)

    def test_delegaciones_crud_y_campos_sensibles_solo_admin(self):
        self.autenticar(self.lectora)
        respuesta = self.client.get('/api/v1/delegaciones/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(set(respuesta.data[0]), {'id', 'nombre', 'territorio'})
        self.assertEqual(self.client.post('/api/v1/delegaciones/', {}).status_code, 403)

        self.autenticar(self.admin)
        respuesta = self.client.post('/api/v1/delegaciones/', {
            'nombre': 'Norte',
            'encargado': 'Encargado Norte',
            'direccion': 'Avenida Norte 456',
            'telefono': '+56 9 8765 4321',
            'email': 'norte@example.com',
            'territorio': 'Sector Norte',
            'enfoque': 'Atención territorial.',
        }, format='json')
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(respuesta.data['email'], 'norte@example.com')

        pk = respuesta.data['id']
        respuesta = self.client.get(f'/api/v1/delegaciones/{pk}/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data['email'], 'norte@example.com')
        respuesta = self.client.patch(f'/api/v1/delegaciones/{pk}/', {'territorio': 'Norte ampliado'}, format='json')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data['territorio'], 'Norte ampliado')
        self.assertEqual(self.client.delete(f'/api/v1/delegaciones/{pk}/').status_code, 204)

    def test_categorias_crud_y_no_elimina_categoria_en_uso(self):
        self.autenticar(self.admin)
        respuesta = self.client.post('/api/v1/categorias/', {'nombre': 'Seguridad', 'descripcion': 'Prevención.'},
                                     format='json')
        self.assertEqual(respuesta.status_code, 201)
        categoria_id = respuesta.data['id']

        respuesta = self.client.get(f'/api/v1/categorias/{categoria_id}/')
        self.assertEqual(respuesta.status_code, 200)
        respuesta = self.client.put(
            f'/api/v1/categorias/{categoria_id}/',
            {'nombre': 'Seguridad ciudadana', 'descripcion': 'Prevención.'},
            format='json',
        )
        self.assertEqual(respuesta.status_code, 200)

        respuesta = self.client.patch(
            f'/api/v1/categorias/{categoria_id}/',
            {'descripcion': 'Prevención comunitaria.'},
            format='json',
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data['descripcion'], 'Prevención comunitaria.')
        self.assertEqual(self.client.delete(f'/api/v1/categorias/{categoria_id}/').status_code, 204)

        self.crear_actividad('CAT-001', self.categoria)
        respuesta = self.client.delete(f'/api/v1/categorias/{self.categoria.pk}/')
        self.assertEqual(respuesta.status_code, 409)

    def test_registrar_actividad_normaliza_codigo_y_rechaza_duplicado(self):
        self.autenticar(self.admin)
        datos = {
            'codigo': '  act-001 ',
            'fecha': '2026-12-01',
            'delegacion': self.delegacion.pk,
            'categoria': self.categoria.pk,
            'descripcion': 'Jornada comunitaria de limpieza del sector.',
            'funcionario': 'Equipo municipal',
        }
        respuesta = self.client.post('/api/v1/actividades/', datos, format='json')
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(respuesta.data['codigo'], 'ACT-001')
        self.assertEqual(respuesta.data['delegacion_nombre'], self.delegacion.nombre)
        self.assertEqual(respuesta.data['categoria_nombre'], self.categoria.nombre)

        respuesta = self.client.get('/api/v1/actividades/?estado=Pendiente')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data['count'], 1)
        respuesta = self.client.get(f"/api/v1/actividades/{respuesta.data['results'][0]['id']}/")
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.data['codigo'], 'ACT-001')

        datos['codigo'] = 'act-001'
        respuesta = self.client.post('/api/v1/actividades/', datos, format='json')
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('codigo', respuesta.data['detalles'])

    def test_validaciones_de_delegacion_categoria_y_actividad(self):
        self.autenticar(self.admin)
        delegacion = {
            'nombre': 'N',
            'encargado': 'Encargado Norte',
            'direccion': 'Avenida Norte 456',
            'telefono': '+56 9 8765 4321',
            'email': 'norte@example.com',
            'territorio': 'Sector Norte',
            'enfoque': 'Atención territorial.',
        }
        respuesta = self.client.post('/api/v1/delegaciones/', delegacion, format='json')
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('nombre', respuesta.data['detalles'])

        delegacion['nombre'] = 'Norte'
        delegacion['telefono'] = 'teléfono inválido'
        respuesta = self.client.post('/api/v1/delegaciones/', delegacion, format='json')
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('telefono', respuesta.data['detalles'])

        delegacion['telefono'] = '+56 9 8765 4321'
        delegacion['email'] = 'NORTE@EXAMPLE.COM'
        respuesta = self.client.post('/api/v1/delegaciones/', delegacion, format='json')
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(respuesta.data['email'], 'norte@example.com')

        respuesta = self.client.post('/api/v1/categorias/', {'nombre': 'A'}, format='json')
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('nombre', respuesta.data['detalles'])

        respuesta = self.client.post('/api/v1/actividades/', {
            'codigo': 'ACT-CORTA',
            'fecha': '2026-12-01',
            'delegacion': self.delegacion.pk,
            'categoria': self.categoria.pk,
            'descripcion': 'x',
            'funcionario': 'Equipo municipal',
        }, format='json')
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('descripcion', respuesta.data['detalles'])

    def test_actividad_realizada_no_se_puede_modificar_ni_eliminar(self):
        self.autenticar(self.admin)
        actividad = self.crear_actividad('REALIZADA-001', self.categoria)
        actividad.estado = Actividad.Estado.REALIZADO
        actividad.save(update_fields=['estado'])

        respuesta = self.client.patch(
            f'/api/v1/actividades/{actividad.pk}/',
            {'descripcion': 'Intento cambiar la descripción.'},
            format='json',
        )
        self.assertEqual(respuesta.status_code, 409)
        respuesta = self.client.delete(f'/api/v1/actividades/{actividad.pk}/')
        self.assertEqual(respuesta.status_code, 409)
        self.assertTrue(Actividad.objects.filter(pk=actividad.pk).exists())

    def test_funcionario_de_actividad_no_se_expone_a_otros_perfiles(self):
        actividad = self.crear_actividad('PRIVADA-001', self.categoria)
        self.autenticar(self.lectora)

        respuesta = self.client.get(f'/api/v1/actividades/{actividad.pk}/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotIn('funcionario', respuesta.data)

    def crear_actividad(self, codigo, categoria):
        return Actividad.objects.create(
            codigo=codigo,
            fecha='2026-12-01',
            delegacion=self.delegacion,
            categoria=categoria,
            descripcion='Actividad de prueba.',
            funcionario='Equipo municipal',
        )

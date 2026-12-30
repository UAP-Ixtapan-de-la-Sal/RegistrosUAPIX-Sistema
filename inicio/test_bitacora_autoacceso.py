from io import BytesIO

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from .models import BitacoraFalla, Equipo


class BitacoraAutoaccesoTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create(username='operador', mod_auto_acceso=True)
        self.client.force_login(self.usuario)
        self.pc = Equipo.objects.create(no_equipo='PC 01', lugar='Auto Acceso')
        self.sala = Equipo.objects.create(no_equipo='PC 02', lugar='Sala')
        self.historial = reverse('historial_incidencias_autoacceso')

    def registrar(self, equipo):
        return self.client.post(reverse('registrar_incidencia_autoacceso'), {
            'equipo_id': equipo.pk, 'descripcion': 'Monitor', 'impide_uso': 'no',
        })

    def test_captura_historial_y_edicion(self):
        self.assertEqual(self.registrar(self.pc).status_code, 200)
        datos = self.client.get(self.historial).json()
        self.assertEqual(datos['incidencias'][0][1:3], ['PC 01', 'Monitor'])
        url = datos['edicion'][0]['url']
        respuesta = self.client.post(url, {'descripcion': 'Pantalla'}, content_type='application/json')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(BitacoraFalla.objects.get().descripcion_falla, 'Pantalla')

    def test_aislamiento_de_sala(self):
        self.assertEqual(self.registrar(self.sala).status_code, 404)
        falla = BitacoraFalla.objects.create(equipo=self.sala, descripcion_falla='Teclado')
        self.assertEqual(self.client.get(self.historial).json()['incidencias'], [])
        url = reverse('editar_incidencia_autoacceso', args=[falla.pk])
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_permisos(self):
        self.usuario.mod_auto_acceso = False
        self.usuario.save()
        self.assertEqual(self.client.get(self.historial).status_code, 403)
        self.assertEqual(self.registrar(self.pc).status_code, 403)

    def test_excel_bilingue(self):
        for idioma, titulo in [('es', 'Historial de fallas'), ('en', 'Fault history')]:
            respuesta = self.client.post(self.historial, {
                'filas': [['10/12/2026', 'PC 01', '123', 'Pantalla']], 'idioma': idioma,
            }, content_type='application/json')
            libro = load_workbook(BytesIO(respuesta.content))
            self.assertEqual(libro.active['B3'].value, titulo)
            self.assertEqual(libro.active['D5'].value, 'Pantalla')
            libro.close()

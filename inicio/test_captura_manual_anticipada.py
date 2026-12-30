import json
from datetime import datetime, time
from unittest.mock import patch
from uuid import uuid4

from django.db import IntegrityError, models, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    Asistencia, Carrera, Clase, Equipo, Grupo, Materia, Persona, Registro,
)


class CapturaManualAnticipadaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.carrera = Carrera.objects.create(nombre_carrera='Sistemas')
        cls.grupo = Grupo.objects.create(nombre_grupo='301', carrera=cls.carrera)
        cls.materia = Materia.objects.create(nombre_materia='Programación', carrera=cls.carrera)
        cls.docente = Persona.objects.create(
            perfil='Docente', matricula='12345', nombre='Eva', apellidos='Ramos', carrera=cls.carrera,
        )
        cls.alumno = Persona.objects.create(
            perfil='Alumno', matricula='1234567', nombre='Ana', apellidos='Pérez',
            carrera=cls.carrera, grupo=cls.grupo,
        )

    def ahora(self, hora):
        return timezone.make_aware(datetime.combine(timezone.localdate(), hora))

    def preparar(self, hora, *, operacion=None, inicio='14:00', fin='14:59'):
        return self.client.post(reverse('registrar_clase_manual_sala'), {
            'operacion': str(operacion or uuid4()),
            'numero_cuenta_docente': self.docente.matricula,
            'carrera': str(self.carrera.pk),
            'grupo': str(self.grupo.pk),
            'materia': str(self.materia.pk),
            'fecha': timezone.localdate().isoformat(),
            'hora_inicio': inicio,
            'hora_fin': fin,
            'alumnos': json.dumps([self.alumno.pk]),
        })

    def test_crea_clase_proxima_sin_entrada_asistencia_ni_equipo(self):
        with patch('django.utils.timezone.now', return_value=self.ahora(time(13, 53))):
            response = self.preparar(time(13, 53))

        self.assertEqual(response.status_code, 200, response.json())
        self.assertTrue(response.json()['clase']['proxima'])
        self.assertFalse(response.json()['clase']['en_horario'])
        clase = Clase.objects.get(pk=response.json()['clase_id'])
        self.assertTrue(clase.origen_manual)
        self.assertEqual(list(clase.lista_personalizada.alumnos.values_list('pk', flat=True)), [self.alumno.pk])
        self.assertFalse(Registro.objects.filter(clase=clase).exists())
        self.assertFalse(Asistencia.objects.filter(clase=clase).exists())
        self.assertFalse(Equipo.objects.filter(estado='Ocupado').exists())

        with patch('django.utils.timezone.now', return_value=self.ahora(time(13, 53))):
            entrada = self.client.post(reverse('registrar_asistencia_sala'), {
                'clase_id': clase.pk,
                'alumno_id': self.alumno.pk,
                'cuenta': self.alumno.matricula,
            })

        self.assertEqual(entrada.status_code, 409)
        self.assertFalse(Registro.objects.filter(clase=clase).exists())
        self.assertFalse(Asistencia.objects.filter(clase=clase).exists())

    def test_reintento_con_otra_operacion_reutiliza_la_clase_existente(self):
        with patch('django.utils.timezone.now', return_value=self.ahora(time(13, 53))):
            primera = self.preparar(time(13, 53), operacion=uuid4())
            segunda = self.preparar(time(13, 54), operacion=uuid4())

        self.assertEqual(primera.status_code, 200, primera.json())
        self.assertEqual(segunda.status_code, 200, segunda.json())
        self.assertFalse(primera.json()['reutilizada'])
        self.assertTrue(segunda.json()['reutilizada'])
        self.assertEqual(segunda.json()['clase_id'], primera.json()['clase_id'])
        self.assertEqual(Clase.objects.count(), 1)

    def test_rechaza_clase_que_ya_termino(self):
        with patch('django.utils.timezone.now', return_value=self.ahora(time(15))):
            response = self.preparar(time(15))

        self.assertEqual(response.status_code, 400)
        self.assertIn('ya finalizó', response.json()['error'])
        self.assertFalse(Clase.objects.exists())

    def test_clase_en_curso_conserva_el_flujo_de_inicio_de_registro(self):
        with patch('django.utils.timezone.now', return_value=self.ahora(time(14, 10))):
            response = self.preparar(time(14, 10))

        self.assertEqual(response.status_code, 200, response.json())
        self.assertTrue(response.json()['clase']['en_horario'])
        self.assertFalse(response.json()['clase']['proxima'])
        self.assertFalse(Registro.objects.filter(clase_id=response.json()['clase_id']).exists())

    def test_conflicto_con_evento_impide_crear_clase_proxima(self):
        from .models import EventoTallerConferencia

        with patch('django.utils.timezone.now', return_value=self.ahora(time(13))):
            evento = EventoTallerConferencia.objects.create(
                tipo_evento='Taller', nombre_evento='Taller ocupado',
                tipo_ponente='Interno', ponente_interno=self.docente,
                fecha=timezone.localdate(), hora_inicio=time(14, 30), hora_fin=time(15, 30),
            )
        self.assertIsNotNone(evento.pk)

        with patch('django.utils.timezone.now', return_value=self.ahora(time(13))):
            response = self.preparar(time(13), inicio='14:00', fin='15:00')

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Clase.objects.exists())

    def test_integridad_de_base_rechaza_duplicado_exactamente_igual(self):
        with patch('django.utils.timezone.now', return_value=self.ahora(time(13))):
            Clase.objects.create(
                docente=self.docente, materia=self.materia, grupo=self.grupo,
                fecha=timezone.localdate(), hora_inicio=time(14), hora_fin=time(14, 59),
            )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                models.QuerySet.bulk_create(Clase.objects.all(), [Clase(
                    docente=self.docente, materia=self.materia, grupo=self.grupo,
                    fecha=timezone.localdate(), hora_inicio=time(14), hora_fin=time(14, 59),
                )])

        self.assertEqual(Clase.objects.count(), 1)

    def test_si_la_base_detecta_carrera_concurrente_la_vista_reutiliza_la_clase(self):
        with patch('django.utils.timezone.now', return_value=self.ahora(time(13))):
            existente = Clase.objects.create(
                docente=self.docente, materia=self.materia, grupo=self.grupo,
                fecha=timezone.localdate(), hora_inicio=time(14), hora_fin=time(14, 59),
            )

        with (
            patch('inicio.views._clase_manual_coincidente', side_effect=[None, existente]),
            patch.object(Clase, 'save', side_effect=IntegrityError('duplicate session')),
            patch('django.utils.timezone.now', return_value=self.ahora(time(13, 10))),
        ):
            response = self.preparar(time(13, 10), operacion=uuid4())

        self.assertEqual(response.status_code, 200, response.json())
        self.assertTrue(response.json()['reutilizada'])
        self.assertEqual(response.json()['clase_id'], existente.pk)
        self.assertEqual(Clase.objects.count(), 1)

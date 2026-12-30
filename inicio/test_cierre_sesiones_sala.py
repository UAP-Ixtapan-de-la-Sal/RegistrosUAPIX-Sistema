import json
from datetime import date, datetime, time, timedelta
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    Carrera, Clase, Equipo, EventoTallerConferencia, Externo, Grupo, Materia, Persona, Registro,
)


class CierreSesionesSalaTests(TestCase):
    fecha = date(2026, 12, 1)

    @classmethod
    def setUpTestData(cls):
        carrera = Carrera.objects.create(nombre_carrera='Sistemas')
        materia = Materia.objects.create(nombre_materia='Programación', carrera=carrera)
        grupo = Grupo.objects.create(nombre_grupo='101', carrera=carrera)
        docente = Persona.objects.create(perfil='Docente', nombre='Elena', apellidos='Ramos')
        cls.alumno = Persona.objects.create(
            perfil='Alumno', matricula='1234567', nombre='Ana', apellidos='García', carrera=carrera, grupo=grupo,
        )
        cls.asistente = Externo.objects.create(nombre='Luis', apellidos='Pérez')
        with patch('django.utils.timezone.now', return_value=cls.momento(time(8))):
            cls.clase = Clase.objects.create(
                materia=materia, grupo=grupo, docente=docente, fecha=cls.fecha,
                hora_inicio=time(9), hora_fin=time(11),
            )
            cls.evento = EventoTallerConferencia.objects.create(
                nombre_evento='Taller', ponente_interno=docente, fecha=cls.fecha,
                hora_inicio=time(11, 30), hora_fin=time(12),
            )

    @classmethod
    def momento(cls, hora, fecha=None):
        return datetime.combine(fecha or cls.fecha, hora, timezone.get_default_timezone())

    def ejecutar_cierre(self, hora, fecha=None):
        with patch('django.utils.timezone.now', return_value=self.momento(hora, fecha)):
            call_command('cerrar_sesiones_sala', stdout=StringIO())

    def test_cierra_al_vencimiento_con_hora_programada_y_conserva_historial(self):
        equipo = Equipo.objects.create(no_equipo='PC-1', lugar='Sala')
        registro_clase = Registro.objects.create(
            tipo_registro='Clase', clase=self.clase, persona=self.alumno,
            fecha=self.fecha, hora_entrada=time(9), equipo=equipo,
        )
        registro_evento = Registro.objects.create(
            tipo_registro='Evento', evento=self.evento, externo=self.asistente,
            fecha=self.fecha, hora_entrada=time(9),
        )

        self.ejecutar_cierre(time(10, 59))
        registro_clase.refresh_from_db()
        equipo.refresh_from_db()
        self.assertIsNone(registro_clase.hora_salida)
        self.assertEqual(equipo.estado, 'Ocupado')

        self.ejecutar_cierre(time(11))
        registro_clase.refresh_from_db()
        registro_evento.refresh_from_db()
        equipo.refresh_from_db()
        self.assertEqual(registro_clase.hora_salida, time(11))
        self.assertEqual(equipo.estado, 'Disponible')
        self.assertIsNone(registro_evento.hora_salida)

        self.ejecutar_cierre(time(12, 30))
        self.ejecutar_cierre(time(13))
        registro_evento.refresh_from_db()
        self.assertEqual(registro_evento.hora_salida, time(12))
        for registro, salida in [(registro_clase, time(11)), (registro_evento, time(12))]:
            with self.subTest(tipo=registro.tipo_registro):
                self.assertEqual(registro.history.count(), 2)
                self.assertTrue(registro.history.filter(hora_salida=salida, history_type='~').exists())

    def test_respeta_otras_sesiones_y_salidas_manuales(self):
        visita = Registro.objects.create(
            tipo_registro='Visita', persona=self.alumno, fecha=self.fecha, hora_entrada=time(9),
        )
        otro_modulo = Registro.objects.create(
            modulo='Auto_Acceso', tipo_registro='Clase', clase=self.clase, persona=self.alumno,
            fecha=self.fecha, hora_entrada=time(9),
        )
        sin_actividad = Registro.objects.create(
            tipo_registro='Evento', externo=self.asistente, fecha=self.fecha, hora_entrada=time(9),
        )
        salida_manual = Registro.objects.create(
            tipo_registro='Evento', evento=self.evento, externo=self.asistente,
            fecha=self.fecha, hora_entrada=time(9), hora_salida=time(10),
        )

        self.ejecutar_cierre(time(13))

        for registro in (visita, otro_modulo, sin_actividad):
            with self.subTest(registro=registro.pk):
                registro.refresh_from_db()
                self.assertIsNone(registro.hora_salida)
                self.assertEqual(registro.history.count(), 1)
        salida_manual.refresh_from_db()
        self.assertEqual(salida_manual.hora_salida, time(10))
        self.assertEqual(salida_manual.history.count(), 1)

    def test_cierra_visita_anterior_al_ultimo_instante_del_dia_y_conserva_salida_manual(self):
        fecha_siguiente = self.fecha + timedelta(days=1)
        visita_abierta = Registro.objects.create(
            tipo_registro='Visita', persona=self.alumno, fecha=self.fecha,
            hora_entrada=time(9, 15),
        )
        visita_cerrada = Registro.objects.create(
            tipo_registro='Visita', externo=self.asistente, fecha=self.fecha,
            hora_entrada=time(9), hora_salida=time(15, 30),
        )
        visita_actual = Registro.objects.create(
            tipo_registro='Visita', persona=self.alumno, fecha=fecha_siguiente,
            hora_entrada=time(8),
        )

        self.ejecutar_cierre(time(8, 30), fecha_siguiente)

        visita_abierta.refresh_from_db()
        visita_cerrada.refresh_from_db()
        visita_actual.refresh_from_db()
        self.assertEqual(visita_abierta.hora_salida, time.max)
        self.assertTrue(visita_abierta.history.filter(
            hora_salida=time.max, history_type='~',
            history_change_reason='Cierre automático de visita al terminar el día',
        ).exists())
        self.assertEqual(visita_cerrada.hora_salida, time(15, 30))
        self.assertIsNone(visita_actual.hora_salida)

    def test_visita_vencida_actualiza_equipo_solo_si_no_quedan_entradas_activas(self):
        fecha_siguiente = self.fecha + timedelta(days=1)
        equipo_libre = Equipo.objects.create(no_equipo='PC-V1', lugar='Sala', estado='Ocupado')
        equipo_en_uso = Equipo.objects.create(no_equipo='PC-V2', lugar='Sala', estado='Ocupado')
        equipo_mantenimiento = Equipo.objects.create(no_equipo='PC-V3', lugar='Sala', estado='Ocupado')
        visita_liberable = Registro.objects.create(
            tipo_registro='Visita', persona=self.alumno, fecha=self.fecha,
            hora_entrada=time(9), equipo=equipo_libre,
        )
        visita_en_uso = Registro.objects.create(
            tipo_registro='Visita', persona=self.alumno, fecha=self.fecha,
            hora_entrada=time(9), equipo=equipo_en_uso,
        )
        Registro.objects.create(
            tipo_registro='Visita', externo=self.asistente, fecha=fecha_siguiente,
            hora_entrada=time(8), equipo=equipo_en_uso,
        )
        visita_mantenimiento = Registro.objects.create(
            tipo_registro='Visita', externo=self.asistente, fecha=self.fecha,
            hora_entrada=time(9), equipo=equipo_mantenimiento,
        )
        equipo_mantenimiento.estado = 'Mantenimiento'
        equipo_mantenimiento.save(update_fields=['estado'])

        self.ejecutar_cierre(time(8, 30), fecha_siguiente)

        visita_liberable.refresh_from_db()
        visita_en_uso.refresh_from_db()
        visita_mantenimiento.refresh_from_db()
        equipo_libre.refresh_from_db()
        equipo_en_uso.refresh_from_db()
        equipo_mantenimiento.refresh_from_db()
        self.assertEqual(visita_liberable.hora_salida, time.max)
        self.assertEqual(visita_en_uso.hora_salida, time.max)
        self.assertEqual(visita_mantenimiento.hora_salida, time.max)
        self.assertEqual(equipo_libre.estado, 'Disponible')
        self.assertEqual(equipo_en_uso.estado, 'Ocupado')
        self.assertEqual(equipo_mantenimiento.estado, 'Mantenimiento')

    def test_cierra_sesiones_anteriores_sin_liberar_equipos_reasignados_o_en_mantenimiento(self):
        reasignado = Equipo.objects.create(no_equipo='PC-2', lugar='Sala')
        en_mantenimiento = Equipo.objects.create(no_equipo='PC-3', lugar='Sala')
        registro_clase = Registro.objects.create(
            tipo_registro='Clase', clase=self.clase, persona=self.alumno,
            fecha=self.fecha, hora_entrada=time(9), equipo=reasignado,
        )
        registro_evento = Registro.objects.create(
            tipo_registro='Evento', evento=self.evento, externo=self.asistente,
            fecha=self.fecha, hora_entrada=time(9), equipo=en_mantenimiento,
        )
        fecha_siguiente = self.fecha + timedelta(days=1)
        registro_actual = Registro.objects.create(
            tipo_registro='Visita', persona=self.alumno, fecha=fecha_siguiente,
            hora_entrada=time(8), equipo=reasignado,
        )
        en_mantenimiento.estado = 'Mantenimiento'
        en_mantenimiento.save(update_fields=['estado'])

        self.ejecutar_cierre(time(9), fecha_siguiente)

        registro_clase.refresh_from_db()
        registro_evento.refresh_from_db()
        registro_actual.refresh_from_db()
        reasignado.refresh_from_db()
        en_mantenimiento.refresh_from_db()
        self.assertEqual(registro_clase.hora_salida, time(11))
        self.assertEqual(registro_evento.hora_salida, time(12))
        self.assertIsNone(registro_actual.hora_salida)
        self.assertEqual(reasignado.estado, 'Ocupado')
        self.assertEqual(en_mantenimiento.estado, 'Mantenimiento')

    def test_la_clase_deja_de_admitir_entradas_en_el_instante_de_fin(self):
        datos = {
            'clase_id': self.clase.pk,
            'alumno_id': self.alumno.pk, 'cuenta': self.alumno.matricula,
        }
        fin = self.momento(self.clase.hora_fin)
        with patch('django.utils.timezone.now', return_value=fin):
            clases = self.client.get(reverse('clases_registro')).json()['clases']
            respuesta = self.client.post(reverse('registrar_asistencia_sala'), datos)
        self.assertFalse(clases[0]['en_horario'])
        self.assertEqual(respuesta.status_code, 409)
        self.assertFalse(Registro.objects.filter(clase=self.clase).exists())

        antes = fin - timedelta(seconds=1)
        with patch('django.utils.timezone.now', return_value=antes):
            clases = self.client.get(reverse('clases_registro')).json()['clases']
            respuesta = self.client.post(reverse('registrar_asistencia_sala'), datos)
        self.assertTrue(clases[0]['en_horario'])
        self.assertEqual(respuesta.status_code, 200, respuesta.json())
        self.assertEqual(Registro.objects.get(clase=self.clase).hora_entrada, antes.time())

    def test_el_evento_deja_de_admitir_entradas_en_el_instante_de_fin(self):
        datos = {'tipo': 'evento', 'evento_id': self.evento.pk, 'nombre': 'María', 'apellidos': 'Pérez'}
        fin = self.momento(self.evento.hora_fin)
        with patch('django.utils.timezone.now', return_value=fin):
            eventos = self.client.get(reverse('eventos_registro')).json()['eventos']
            respuesta = self.client.post(reverse('registrar_entrada_sala'), datos)
        self.assertEqual([evento['id'] for evento in eventos], [self.evento.pk])
        self.assertEqual(eventos[0]['estado'], 'finalizado')
        self.assertEqual(respuesta.status_code, 409)
        self.assertFalse(Registro.objects.filter(evento=self.evento).exists())

        antes = fin - timedelta(seconds=1)
        with patch('django.utils.timezone.now', return_value=antes):
            eventos = self.client.get(reverse('eventos_registro')).json()['eventos']
            respuesta = self.client.post(reverse('registrar_entrada_sala'), datos)
        self.assertEqual([evento['id'] for evento in eventos], [self.evento.pk])
        self.assertEqual(eventos[0]['estado'], 'en_curso')
        self.assertEqual(respuesta.status_code, 200, respuesta.json())
        self.assertEqual(Registro.objects.get(evento=self.evento).hora_entrada, antes.time())

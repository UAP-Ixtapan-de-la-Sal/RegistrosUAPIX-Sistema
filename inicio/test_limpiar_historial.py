from datetime import date, datetime, time, timedelta
from io import StringIO
from unittest.mock import patch

from django.apps import apps
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import TestCase
from django.utils import timezone

from inicio.management.commands.limpiar_historial import (
    construir_plan,
    eliminar_plan,
    fecha_referencia,
)
from inicio.models import (
    Asistencia,
    Carrera,
    Clase,
    EventoTallerConferencia,
    Grupo,
    Materia,
    Persona,
    Registro,
    UsuarioSistema,
)


class LimpiarHistorialTests(TestCase):
    databases = {"default"}

    def setUp(self):
        self.hoy = timezone.localdate()
        self.ayer = self.hoy - timedelta(days=1)
        self.manana = self.hoy + timedelta(days=1)
        self.carrera = Carrera.objects.create(nombre_carrera="Prueba")
        self.grupo = Grupo.objects.create(nombre_grupo="A", carrera=self.carrera)
        self.materia = Materia.objects.create(nombre_materia="Prueba", carrera=self.carrera)
        self.docente = self.persona("Docente", "D")
        self.alumno = self.persona("Alumno", "A", grupo=self.grupo)

    def persona(self, perfil, sufijo, grupo=None):
        return Persona.objects.create(
            perfil=perfil,
            nombre="Persona",
            apellidos=sufijo,
            matricula=f"{perfil}-{sufijo}",
            grupo=grupo,
            carrera=self.carrera if hasattr(self, "carrera") else None,
        )

    def clase(self, fecha=None):
        fecha = fecha or self.manana
        fecha_guardado = fecha if fecha > self.hoy else self.manana
        clase = Clase.objects.create(
            materia=self.materia,
            grupo=self.grupo,
            docente=self.docente,
            fecha=fecha_guardado,
            hora_inicio=time(10),
            hora_fin=time(11),
        )
        if fecha_guardado != fecha:
            Clase._base_manager.filter(pk=clase.pk).update(fecha=fecha)
            clase.refresh_from_db()
        return clase

    def antigua(self, clase):
        Clase._base_manager.filter(pk=clase.pk).update(fecha=self.ayer)
        clase.refresh_from_db()
        return clase

    def evento(self, fecha=None, clase=None):
        fecha = fecha or self.manana
        evento = EventoTallerConferencia.objects.create(
            nombre_evento=f"Evento {EventoTallerConferencia.objects.count()}",
            fecha=fecha,
            hora_inicio=time(12),
            hora_fin=time(13),
            tipo_ponente="Interno",
            ponente_interno=self.docente,
            clase=clase,
        )
        return evento

    def registro(self, clase=None, evento=None, usuario=None):
        registro = Registro.objects.create(
            persona=self.alumno,
            clase=clase,
            evento=evento,
            registrado_por=usuario,
            fecha=self.ayer,
            hora_entrada=time(8),
        )
        return registro

    def asistencia(self, clase, estado):
        asistencia = Asistencia(clase=clase, alumno=self.alumno, estado=estado)
        Asistencia.objects.bulk_create([asistencia])
        return asistencia

    def estado(self, nombre):
        return next(valor for valor, etiqueta in Asistencia.ESTADOS if etiqueta == nombre)

    def plan(self, ahora=None):
        return construir_plan(ahora=ahora or timezone.localtime())

    def test_asistencia_antigua_falta_se_elimina(self):
        clase = self.antigua(self.clase())
        asistencia = self.asistencia(clase, self.estado("Falta"))
        eliminados = eliminar_plan(self.plan())
        self.assertFalse(Asistencia.objects.filter(pk=asistencia.pk).exists())
        self.assertIn("Asistencias Falta", eliminados)
        self.assertFalse(Clase.objects.filter(pk=clase.pk).exists())
        self.assertTrue(Asistencia.history.filter(id=asistencia.pk, history_type="-").exists())

    def test_asistencia_antigua_asistio_se_elimina_sin_tocar_registro(self):
        clase = self.antigua(self.clase())
        registro = self.registro(clase=clase)
        asistencia = Asistencia.objects.create(
            clase=clase, alumno=self.alumno, estado=self.estado("Asistió"), registro=registro
        )
        eliminar_plan(self.plan())
        self.assertFalse(Asistencia.objects.filter(pk=asistencia.pk).exists())
        registro.refresh_from_db()
        self.assertEqual(registro.clase_id, clase.pk)
        self.assertTrue(Registro.history.filter(id_registro=registro.pk).exists())

    def test_asistencias_de_hoy_y_recientes_se_conservan(self):
        hoy = self.clase(self.hoy)
        reciente = self.clase(self.manana)
        a_hoy = self.asistencia(hoy, self.estado("Falta"))
        a_reciente = self.asistencia(reciente, self.estado("Falta"))
        plan = self.plan()
        self.assertEqual(sum(qs.count() for qs in plan["asistencias"].values()), 0)
        eliminar_plan(plan)
        self.assertTrue(Asistencia.objects.filter(pk=a_hoy.pk).exists())
        self.assertTrue(Asistencia.objects.filter(pk=a_reciente.pk).exists())

    def test_estado_no_autorizado_se_conserva_y_protege_clase(self):
        clase = self.antigua(self.clase())
        asistencia = self.asistencia(clase, "Pendiente")
        plan = self.plan()
        self.assertIn(clase.pk, plan["clases_omitidas"])
        eliminar_plan(plan)
        self.assertTrue(Clase.objects.filter(pk=clase.pk).exists())
        self.assertTrue(Asistencia.objects.filter(pk=asistencia.pk).exists())

    def test_clase_antigua_sin_dependencias_se_elimina(self):
        clase = self.antigua(self.clase())
        eliminar_plan(self.plan())
        self.assertFalse(Clase.objects.filter(pk=clase.pk).exists())

    def test_clase_con_registro_se_conserva_sin_modificarlo(self):
        clase = self.antigua(self.clase())
        registro = self.registro(clase=clase)
        antes = list(Registro.objects.values())
        plan = self.plan()
        self.assertIn(clase.pk, plan["clases_omitidas"])
        eliminar_plan(plan)
        self.assertTrue(Clase.objects.filter(pk=clase.pk).exists())
        self.assertEqual(list(Registro.objects.values()), antes)
        registro.refresh_from_db()
        self.assertEqual(registro.clase_id, clase.pk)

    def test_clase_con_estado_protegido_se_conserva(self):
        clase = self.antigua(self.clase())
        asistencia = self.asistencia(clase, "Pendiente")
        plan = self.plan()
        self.assertIn("no autorizado", plan["clases_omitidas"][clase.pk])
        eliminar_plan(plan)
        self.assertTrue(Asistencia.objects.filter(pk=asistencia.pk).exists())

    def test_evento_antiguo_sin_dependencias_se_elimina_y_audita(self):
        evento = self.evento()
        EventoTallerConferencia._base_manager.filter(pk=evento.pk).update(fecha=self.ayer)
        evento.refresh_from_db()
        historial_previo = evento.history.count()
        eliminar_plan(self.plan())
        self.assertFalse(EventoTallerConferencia.objects.filter(pk=evento.pk).exists())
        self.assertGreater(evento.history.model.objects.filter(id_evento=evento.pk).count(), historial_previo)

    def test_evento_con_registro_se_conserva_y_registro_intacto(self):
        evento = self.evento()
        EventoTallerConferencia._base_manager.filter(pk=evento.pk).update(fecha=self.ayer)
        evento.refresh_from_db()
        registro = self.registro(evento=evento)
        antes = list(Registro.objects.values())
        plan = self.plan()
        self.assertIn(evento.pk, plan["eventos_omitidos"])
        eliminar_plan(plan)
        self.assertTrue(EventoTallerConferencia.objects.filter(pk=evento.pk).exists())
        self.assertEqual(list(Registro.objects.values()), antes)
        registro.refresh_from_db()
        self.assertEqual(registro.evento_id, evento.pk)

    def test_clase_se_conserva_si_un_evento_vinculado_se_conserva(self):
        clase = self.antigua(self.clase())
        evento = self.evento(clase=clase, fecha=self.manana)
        plan = self.plan()
        self.assertIn(clase.pk, plan["clases_omitidas"])
        eliminar_plan(plan)
        evento.refresh_from_db()
        self.assertEqual(evento.clase_id, clase.pk)

    def test_usuarios_operadores_y_registros_permanecen_intactos(self):
        usuario = UsuarioSistema.objects.create_user(username="operador", password="test")
        clase = self.antigua(self.clase())
        registro = self.registro(clase=clase, usuario=usuario)
        antes = list(Registro.objects.values())
        eliminar_plan(self.plan())
        self.assertTrue(UsuarioSistema.objects.filter(pk=usuario.pk).exists())
        self.assertEqual(list(Registro.objects.values()), antes)
        registro.refresh_from_db()
        self.assertEqual(registro.registrado_por_id, usuario.pk)

    def test_dry_run_no_modifica_datos_ni_historiales(self):
        clase = self.antigua(self.clase())
        asistencia = self.asistencia(clase, self.estado("Falta"))
        evento = self.evento()
        EventoTallerConferencia._base_manager.filter(pk=evento.pk).update(fecha=self.ayer)
        conteos = (
            Clase.objects.count(),
            EventoTallerConferencia.objects.count(),
            Asistencia.objects.count(),
            Registro.objects.count(),
            asistencia.history.count(),
            evento.history.count(),
        )
        salida = StringIO()
        with patch("builtins.input") as entrada:
            call_command("limpiar_historial", "--dry-run", stdout=salida)
        entrada.assert_not_called()
        self.assertIn("No se modificó ningún dato", salida.getvalue())
        self.assertEqual(
            conteos,
            (
                Clase.objects.count(),
                EventoTallerConferencia.objects.count(),
                Asistencia.objects.count(),
                Registro.objects.count(),
                asistencia.history.count(),
                evento.history.count(),
            ),
        )

    def test_transaccion_revierte_borrados_si_ocurre_error(self):
        clase = self.antigua(self.clase())
        asistencia = self.asistencia(clase, self.estado("Falta"))
        evento = self.evento()
        EventoTallerConferencia._base_manager.filter(pk=evento.pk).update(fecha=self.ayer)
        plan = self.plan()
        from django.db.models.query import QuerySet

        borrar_original = QuerySet.delete

        def borrar_y_fallar(queryset):
            if queryset.model is EventoTallerConferencia:
                raise RuntimeError("fallo simulado")
            return borrar_original(queryset)

        with patch.object(QuerySet, "delete", borrar_y_fallar):
            with self.assertRaisesRegex(RuntimeError, "fallo simulado"):
                eliminar_plan(plan)
        self.assertTrue(Asistencia.objects.filter(pk=asistencia.pk).exists())
        self.assertTrue(Clase.objects.filter(pk=clase.pk).exists())
        self.assertTrue(EventoTallerConferencia.objects.filter(pk=evento.pk).exists())
        self.assertFalse(Asistencia.history.filter(id=asistencia.pk, history_type="-").exists())

    def test_fecha_referencia_respeta_zona_local(self):
        instante_utc = datetime.fromisoformat("2026-12-01T05:30:00+00:00")
        with timezone.override("America/Mexico_City"):
            self.assertEqual(fecha_referencia(instante_utc), date(2026, 11, 30))

    def test_dia_anterior_es_elegible_y_hoy_no(self):
        antigua = self.antigua(self.clase())
        hoy = self.clase(self.hoy)
        plan = self.plan()
        self.assertIn(antigua.pk, plan["clases"])
        self.assertNotIn(hoy.pk, plan["clases"])

    def test_comando_funciona_sin_registros_elegibles(self):
        salida = StringIO()
        call_command("limpiar_historial", "--dry-run", stdout=salida)
        self.assertIn("elegibles: 0", salida.getvalue())
        self.assertIn("Total estimado de registros que se eliminarían: 0", salida.getvalue())

    def ejecutar_confirmado(self, respuestas):
        salida = StringIO()
        with patch("builtins.input", side_effect=respuestas):
            call_command("limpiar_historial", "--confirmar", stdout=salida)
        return salida.getvalue()

    def instantanea(self):
        return {
            modelo._meta.label: list(modelo._base_manager.order_by("pk").values())
            for modelo in apps.get_models(include_auto_created=True)
        }

    def test_confirmar_elimina_solo_elegibles_y_conserva_auditoria(self):
        clase = self.antigua(self.clase())
        falta = Asistencia.objects.create(
            clase=clase, alumno=self.alumno, estado=self.estado("Falta")
        )
        clase_con_registro = self.antigua(self.clase())
        operador = UsuarioSistema.objects.create_user(username="operador")
        registro = self.registro(clase=clase_con_registro, usuario=operador)
        asistio = Asistencia.objects.create(
            clase=clase_con_registro, alumno=self.alumno,
            estado=self.estado("Asistió"), registro=registro,
        )
        evento = self.evento()
        EventoTallerConferencia._base_manager.filter(pk=evento.pk).update(fecha=self.ayer)
        hoy = self.clase(self.hoy)
        protegida = self.asistencia(hoy, self.estado("Falta"))
        antes = self.instantanea()

        salida = self.ejecutar_confirmado([
            str(connection.settings_dict["NAME"]), "SÍ", "SÍ"
        ])

        self.assertFalse(Clase.objects.filter(pk=clase.pk).exists())
        self.assertTrue(Clase.objects.filter(pk=clase_con_registro.pk).exists())
        self.assertFalse(Asistencia.objects.filter(pk__in=[falta.pk, asistio.pk]).exists())
        self.assertTrue(Asistencia.objects.filter(pk=protegida.pk).exists())
        self.assertFalse(EventoTallerConferencia.objects.filter(pk=evento.pk).exists())
        despues = self.instantanea()
        autorizados = {
            "inicio.Clase", "inicio.Asistencia", "inicio.EventoTallerConferencia",
            "inicio.HistoricalAsistencia", "inicio.HistoricalEventoTallerConferencia",
        }
        for etiqueta in antes.keys() - autorizados:
            self.assertEqual(antes[etiqueta], despues[etiqueta], etiqueta)
        for etiqueta in ("inicio.HistoricalAsistencia", "inicio.HistoricalEventoTallerConferencia"):
            for fila in antes[etiqueta]:
                self.assertIn(fila, despues[etiqueta])
        self.assertTrue(Asistencia.history.filter(id=falta.pk, history_type="-").exists())
        self.assertTrue(Asistencia.history.filter(id=asistio.pk, history_type="-").exists())
        self.assertIn("Total de registros eliminados: 4", salida)
        self.assertIn("¿Estás segur@", salida)
        self.assertIn("¿Estás de acuerdo?", salida)

    def test_negativa_respuesta_invalida_o_interrupcion_cancela_sin_escrituras(self):
        self.antigua(self.clase())
        nombre = str(connection.settings_dict["NAME"])
        casos = (
            ["nombre incorrecto"],
            [nombre, "no"],
            [nombre, ""],
            [nombre, "yes"],
            [nombre, "SÍ", "no"],
            [nombre, "SÍ", ""],
            [EOFError()],
            [nombre, EOFError()],
            [nombre, "SÍ", EOFError()],
            [nombre, "SÍ", KeyboardInterrupt()],
        )
        antes = self.instantanea()
        for respuestas in casos:
            with self.subTest(respuestas=respuestas):
                with self.assertRaises(CommandError):
                    self.ejecutar_confirmado(respuestas)
                self.assertEqual(antes, self.instantanea())

    def test_confirmar_sin_elegibles_termina_con_cero(self):
        salida = self.ejecutar_confirmado([
            str(connection.settings_dict["NAME"]), "si", "sí"
        ])
        self.assertIn("Total de registros eliminados: 0", salida)

    def test_revalida_dependencias_creadas_durante_confirmacion(self):
        clase = self.antigua(self.clase())
        nombre = str(connection.settings_dict["NAME"])
        respuestas = iter([nombre, "sí", "sí"])

        def responder(prompt):
            respuesta = next(respuestas)
            if respuesta == nombre:
                self.registro(clase=clase)
            return respuesta

        with patch("builtins.input", side_effect=responder):
            with self.assertRaisesRegex(CommandError, "cambiaron"):
                call_command("limpiar_historial", "--confirmar", stdout=StringIO())
        self.assertTrue(Clase.objects.filter(pk=clase.pk).exists())
        self.assertEqual(Registro.objects.get().clase_id, clase.pk)

    def test_no_incluye_asistencias_creadas_despues_del_resumen(self):
        clase = self.antigua(self.clase())
        plan = self.plan()
        asistencia = self.asistencia(clase, self.estado("Falta"))
        with self.assertRaisesRegex(CommandError, "cambiaron"):
            eliminar_plan(plan)
        self.assertTrue(Asistencia.objects.filter(pk=asistencia.pk).exists())
        self.assertTrue(Clase.objects.filter(pk=clase.pk).exists())

    def test_confirmar_revierte_eliminaciones_e_historial_si_falla(self):
        clase = self.antigua(self.clase())
        self.asistencia(clase, self.estado("Falta"))
        antes = self.instantanea()
        from django.db.models.query import QuerySet

        original = QuerySet.delete

        def fallar(queryset):
            if queryset.model is Clase:
                raise RuntimeError("fallo de eliminación")
            return original(queryset)

        with patch.object(QuerySet, "delete", fallar):
            with self.assertRaisesRegex(CommandError, "transacción se revirtió"):
                self.ejecutar_confirmado([
                    str(connection.settings_dict["NAME"]), "sí", "sí"
                ])
        self.assertEqual(antes, self.instantanea())

    def test_rechaza_actualizacion_indirecta_sin_borrar_filas(self):
        from inicio.management.commands.limpiar_historial import _borrar_sin_efectos_indirectos

        clase = self.antigua(self.clase())
        self.registro(clase=clase)
        antes = self.instantanea()
        with self.assertRaisesRegex(CommandError, "actualización indirecta"):
            _borrar_sin_efectos_indirectos(Clase.objects.filter(pk=clase.pk))
        self.assertEqual(antes, self.instantanea())

    def test_rechaza_cascada_no_autorizada_sin_borrar_filas(self):
        from inicio.management.commands.limpiar_historial import _borrar_sin_efectos_indirectos

        clase = self.antigua(self.clase())
        self.asistencia(clase, self.estado("Falta"))
        antes = self.instantanea()
        with self.assertRaisesRegex(CommandError, "cascada no autorizada"):
            _borrar_sin_efectos_indirectos(Clase.objects.filter(pk=clase.pk))
        self.assertEqual(antes, self.instantanea())

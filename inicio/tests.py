import json
from datetime import date, datetime, time, timedelta
from io import BytesIO
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from .forms import RegistroClaseForm, RegistroEventoForm, RegistroUsuarioForm
from .models import (
    Asistencia,
    Carrera,
    Clase,
    Equipo,
    EventoTallerConferencia,
    Externo,
    Grupo,
    Materia,
    Persona,
    Registro,
    UsuarioSistema,
    normalizar_hora,
)


class LoginViewTests(TestCase):
    def test_login_page_is_available(self):
        response = self.client.get(reverse('login'))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'inicio/login.html')

    def test_valid_credentials_open_the_home_page(self):
        password = 'Prueba-segura-123'
        UsuarioSistema.objects.create_user(username='operador', password=password)

        response = self.client.post(reverse('login'), {
            'usuario': 'operador',
            'contrasena': password,
        })

        self.assertRedirects(response, reverse('homePage'))
        self.assertTrue(response.wsgi_request.user.is_authenticated)

    def test_invalid_credentials_show_an_error(self):
        response = self.client.post(reverse('login'), {
            'usuario': 'inexistente',
            'contrasena': 'incorrecta',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Usuario o contraseña incorrectos.')


class ConfirmacionSalidaSalaTests(TestCase):
    def test_sala_operator_can_confirm_with_authenticated_session(self):
        operator = UsuarioSistema.objects.create_user(
            username='operador_sala',
            password='clave-sala',
            rol='operador',
            mod_sala_computo=True,
        )
        self.client.force_login(operator)

        response = self.client.post(reverse('confirmar_salida_registros'), {
            'password': 'clave-sala',
        })

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['autorizado'])

    def test_sala_operator_can_confirm_by_entering_credentials(self):
        UsuarioSistema.objects.create_user(
            username='operador_sala',
            password='clave-sala',
            rol='operador',
            mod_sala_computo=True,
        )

        response = self.client.post(reverse('confirmar_salida_registros'), {
            'username': 'operador_sala',
            'password': 'clave-sala',
        })

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['autorizado'])

    def test_user_without_sala_permission_cannot_confirm(self):
        UsuarioSistema.objects.create_user(
            username='operador_auto',
            password='clave-auto',
            rol='operador',
            mod_auto_acceso=True,
        )

        response = self.client.post(reverse('confirmar_salida_registros'), {
            'username': 'operador_auto',
            'password': 'clave-auto',
        })

        self.assertEqual(response.status_code, 403)


class HomePageViewTests(TestCase):
    def test_home_page_requires_authentication(self):
        response = self.client.get(reverse('homePage'))

        self.assertRedirects(response, f"{reverse('login')}?next={reverse('homePage')}")

    def test_authenticated_user_can_open_home_page(self):
        user = UsuarioSistema.objects.create_user(
            username='operador',
            password='Prueba-segura-123',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('homePage'))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'inicio/homePage.html')

    def test_logout_link_appears_on_homepage_but_not_in_modules(self):
        user = UsuarioSistema.objects.create_user(
            username='operador_auto',
            password='Prueba-segura-123',
            mod_auto_acceso=True,
        )
        self.client.force_login(user)

        home_response = self.client.get(reverse('homePage'))
        module_response = self.client.get(reverse('autoacceso'))

        self.assertContains(home_response, f'href="{reverse("logout")}"')
        self.assertNotContains(module_response, f'href="{reverse("logout")}"')
        self.assertContains(module_response, f'href="{reverse("homePage")}"')

    def test_admin_dropdown_is_only_shown_on_homepage_for_superusers(self):
        user = UsuarioSistema.objects.create_superuser(
            username='administrador',
            password='Prueba-segura-123',
        )
        self.client.force_login(user)

        home_response = self.client.get(reverse('homePage'))
        module_response = self.client.get(reverse('autoacceso'))

        self.assertContains(home_response, 'class="admin-btn header-action"')
        self.assertContains(home_response, f'href="{reverse("logout")}"')
        self.assertNotContains(module_response, 'class="admin-btn header-action"')
        self.assertNotContains(module_response, f'href="{reverse("logout")}"')

    def test_splash_is_shown_only_once_after_successful_login(self):
        password = 'Prueba-segura-123'
        UsuarioSistema.objects.create_user(username='operador', password=password)

        login_response = self.client.post(reverse('login'), {
            'usuario': 'operador',
            'contrasena': password,
        })
        self.assertRedirects(login_response, reverse('homePage'), fetch_redirect_response=False)

        first_home_response = self.client.get(reverse('homePage'))
        self.assertContains(first_home_response, 'id="splash-screen"')

        next_home_response = self.client.get(reverse('homePage'))
        self.assertNotContains(next_home_response, 'id="splash-screen"')


class AutoAccesoViewTests(TestCase):
    def setUp(self):
        self.user = UsuarioSistema.objects.create_user(
            username='operador_auto',
            password='Prueba-segura-123',
            mod_auto_acceso=True,
        )
        self.client.force_login(self.user)

    def test_home_opens_autoacceso_dashboard_and_legacy_student_page_is_available(self):
        response = self.client.get(reverse('auto_acceso'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-auto-access-account')
        self.assertContains(response, 'data-auto-access-reason')
        self.assertContains(response, 'data-student-name readonly')
        self.assertContains(response, 'data-student-last-name readonly')
        self.assertContains(response, 'data-student-career readonly')
        self.assertContains(response, 'data-student-group readonly')
        self.assertContains(response, reverse('buscar_alumno_auto_acceso'))

        dashboard_url = reverse('autoacceso')
        home_response = self.client.get(reverse('homePage'))
        self.assertContains(home_response, f'href="{dashboard_url}"')

        dashboard_response = self.client.get(dashboard_url)
        self.assertEqual(dashboard_response.status_code, 200)
        self.assertTemplateUsed(
            dashboard_response, 'inicio/AutoAcceso/autoacceso.html',
        )

    def test_autoacceso_dashboard_uses_only_available_equipment_from_its_module(self):
        disponible = Equipo.objects.create(
            no_equipo='AA-01',
            lugar='Auto Acceso',
            estado='Disponible',
        )
        Equipo.objects.create(
            no_equipo='AA-02',
            lugar='Auto Acceso',
            estado='Ocupado',
        )
        occupied = Equipo.objects.get(no_equipo='AA-02')
        active_student = Persona.objects.create(
            perfil='Alumno',
            matricula='ALU-AUTO-ACTIVE-1',
            nombre='Elena',
            apellidos='Díaz',
        )
        Registro.objects.create(
            modulo='Auto_Acceso',
            persona=active_student,
            equipo=occupied,
            fecha=timezone.localdate(),
            hora_entrada=time(9, 0),
        )
        Equipo.objects.create(
            no_equipo='AA-03',
            lugar='Auto Acceso',
            estado='Mantenimiento',
        )
        Equipo.objects.create(
            no_equipo='SALA-01',
            lugar='Sala',
            estado='Disponible',
        )
        stale = Equipo.objects.create(
            no_equipo='AA-04',
            lugar='Auto Acceso',
            estado='Ocupado',
        )
        yesterday = timezone.localdate() - timedelta(days=1)
        student = Persona.objects.create(
            perfil='Alumno',
            matricula='ALU-AUTO-STALE-1',
            nombre='Luis',
            apellidos='López',
        )
        Registro.objects.create(
            modulo='Auto_Acceso',
            persona=student,
            equipo=stale,
            fecha=yesterday,
            hora_entrada=time(9, 0),
        )

        response = self.client.get(reverse('autoacceso'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['equipos_total'], 4)
        self.assertEqual(response.context['equipos_ocupados'], 1)
        self.assertEqual(response.context['equipos_disponibles'], 2)
        self.assertEqual(response.context['equipos_ocupados_porcentaje'], 25)
        self.assertContains(response, 'data-ocupados-porcentaje="25"')
        self.assertEqual(
            list(response.context['equipos_autoacceso']),
            [disponible, stale],
        )
        self.assertContains(response, 'AA-01')
        self.assertNotContains(response, 'AA-02')
        self.assertNotContains(response, 'AA-03')
        self.assertNotContains(response, 'SALA-01')
        stale.refresh_from_db()
        self.assertEqual(stale.estado, 'Ocupado')
        self.assertIsNone(Registro.objects.get(equipo=stale).hora_salida)

    def test_autoacceso_entry_wires_student_lookup_to_readonly_fields(self):
        response = self.client.get(reverse('autoacceso'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse('buscar_alumno_auto_acceso'))
        self.assertContains(response, 'id="aaNombreUsuario"')
        self.assertContains(response, 'id="aaTipoUsuario"')
        self.assertContains(response, "numeroCuenta.addEventListener('input'")

    def test_autoacceso_entry_registers_without_equipment_using_server_time(self):
        student = Persona.objects.create(
            perfil='Alumno',
            matricula='ALU-AUTO-ENTRY-1',
            nombre='Ana',
            apellidos='Pérez',
        )
        server_time = timezone.make_aware(datetime(2026, 1, 15, 9, 30))

        with patch('inicio.views.timezone.localtime', return_value=server_time):
            response = self.client.post(reverse('autoacceso'), {
                'numero_cuenta': student.matricula,
                'motivo_uso': 'conversacion',
                'fecha_entrada': '2099-12-31',
                'hora_entrada': '11:59 p. m.',
                'aaNecesitaEquipo': 'no',
                'descripcion_actividad': 'Consulta académica',
            })

        self.assertEqual(response.status_code, 201)
        registro = Registro.objects.get(modulo='Auto_Acceso')
        self.assertEqual(registro.persona, student)
        self.assertEqual(registro.motivo_uso, 'Conversacion')
        self.assertEqual(registro.fecha, server_time.date())
        self.assertEqual(registro.hora_entrada, server_time.time())
        self.assertIsNone(registro.equipo)
        self.assertEqual(registro.observaciones, 'Consulta académica')

    def test_autoacceso_entry_assigns_available_equipment(self):
        student = Persona.objects.create(
            perfil='Alumno',
            matricula='ALU-AUTO-ENTRY-2',
            nombre='Carlos',
            apellidos='Ruiz',
        )
        equipment = Equipo.objects.create(
            no_equipo='AA-ENTRY-01',
            lugar='Auto Acceso',
            estado='Disponible',
        )

        response = self.client.post(reverse('autoacceso'), {
            'numero_cuenta': student.matricula,
            'motivo_uso': 'visita',
            'aaNecesitaEquipo': 'si',
            'numero_equipo': str(equipment.pk),
            'descripcion_actividad': '',
        })

        self.assertEqual(response.status_code, 201)
        registro = Registro.objects.get(modulo='Auto_Acceso')
        self.assertEqual(registro.equipo, equipment)
        equipment.refresh_from_db()
        self.assertEqual(equipment.estado, 'Ocupado')

    def test_autoacceso_entry_reuses_equipment_with_an_open_record_from_a_prior_day(self):
        equipment = Equipo.objects.create(
            no_equipo='AA-ENTRY-OLD',
            lugar='Auto Acceso',
            estado='Ocupado',
        )
        previous_student = Persona.objects.create(
            perfil='Alumno',
            matricula='ALU-AUTO-OLD-1',
            nombre='Luis',
            apellidos='López',
        )
        Registro.objects.create(
            modulo='Auto_Acceso',
            persona=previous_student,
            equipo=equipment,
            fecha=timezone.localdate() - timedelta(days=3),
            hora_entrada=time(9, 0),
        )
        student = Persona.objects.create(
            perfil='Alumno',
            matricula='ALU-AUTO-NEW-1',
            nombre='Ana',
            apellidos='Pérez',
        )

        response = self.client.post(reverse('autoacceso'), {
            'numero_cuenta': student.matricula,
            'motivo_uso': 'visita',
            'aaNecesitaEquipo': 'si',
            'numero_equipo': str(equipment.pk),
            'descripcion_actividad': '',
        })

        self.assertEqual(response.status_code, 201, response.json())
        self.assertEqual(Registro.objects.filter(equipo=equipment).count(), 2)

    def test_autoacceso_entry_rejects_equipment_that_is_not_available(self):
        student = Persona.objects.create(
            perfil='Alumno',
            matricula='ALU-AUTO-ENTRY-3',
            nombre='Elena',
            apellidos='Díaz',
        )
        equipment = Equipo.objects.create(
            no_equipo='AA-ENTRY-02',
            lugar='Auto Acceso',
            estado='Ocupado',
        )

        response = self.client.post(reverse('autoacceso'), {
            'numero_cuenta': student.matricula,
            'motivo_uso': 'visita',
            'aaNecesitaEquipo': 'si',
            'numero_equipo': str(equipment.pk),
        })

        self.assertEqual(response.status_code, 409)
        self.assertIn('ya no está disponible', response.json()['error'])
        self.assertFalse(Registro.objects.filter(modulo='Auto_Acceso').exists())

    def test_autoacceso_class_page_and_career_catalog_provide_subjects(self):
        career = Carrera.objects.create(nombre_carrera='Sistemas')
        subject = Materia.objects.create(
            nombre_materia='Programación',
            carrera=career,
        )

        response = self.client.get(reverse('autoacceso'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context['carreras']), [career])
        self.assertEqual(list(response.context['materias']), [subject])
        self.assertContains(
            response,
            f'<option value="{career.pk}">{career.nombre_carrera}</option>',
            html=True,
        )
        catalog_url = reverse('materias_autoacceso_carrera')
        self.assertContains(response, catalog_url)

        catalog_response = self.client.get(catalog_url, {'carrera': career.pk})
        self.assertEqual(catalog_response.status_code, 200)
        self.assertEqual(
            catalog_response.json(),
            {'materias': [{'id': subject.pk, 'nombre': subject.nombre_materia}]},
        )

    def test_autoacceso_class_group_lookup_returns_only_students_in_that_group(self):
        career = Carrera.objects.create(nombre_carrera='Sistemas')
        subject = Materia.objects.create(
            nombre_materia='Programación',
            carrera=career,
        )
        group = Grupo.objects.create(
            nombre_grupo='A',
            semestre=1,
            turno='Matutino',
            carrera=career,
        )
        other_group = Grupo.objects.create(
            nombre_grupo='B',
            semestre=1,
            turno='Matutino',
            carrera=career,
        )
        student = Persona.objects.create(
            perfil='Alumno',
            matricula='ALU-CLASE-1',
            nombre='Ana',
            apellidos='Pérez',
            carrera=career,
            grupo=group,
        )
        Persona.objects.create(
            perfil='Alumno',
            matricula='ALU-CLASE-2',
            nombre='Luis',
            apellidos='López',
            carrera=career,
            grupo=other_group,
        )
        Persona.objects.create(
            perfil='Docente',
            matricula='DOC-CLASE-1',
            nombre='Eva',
            apellidos='Díaz',
            carrera=career,
            grupo=group,
        )

        response = self.client.get(reverse('alumnos_autoacceso_grupo'), {
            'carrera': career.pk,
            'grupo': 'A',
            'materia': subject.pk,
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['grupo'], str(group))
        self.assertEqual(response.json()['alumnos'], [{
            'id': student.pk,
            'matricula': student.matricula,
            'nombre': 'Ana Pérez',
            'carrera': 'Sistemas',
            'grupo': str(group),
        }])
        self.assertFalse(Clase.objects.exists())
        self.assertFalse(Asistencia.objects.exists())

    def test_autoacceso_class_group_lookup_rejects_ambiguous_group_name(self):
        career = Carrera.objects.create(nombre_carrera='Sistemas')
        subject = Materia.objects.create(
            nombre_materia='Programación',
            carrera=career,
        )
        Grupo.objects.create(
            nombre_grupo='A',
            semestre=1,
            turno='Matutino',
            carrera=career,
        )
        Grupo.objects.create(
            nombre_grupo='A',
            semestre=2,
            turno='Vespertino',
            carrera=career,
        )

        response = self.client.get(reverse('alumnos_autoacceso_grupo'), {
            'carrera': career.pk,
            'grupo': 'A',
            'materia': subject.pk,
        })

        self.assertEqual(response.status_code, 409)
        self.assertIn('varios grupos', response.json()['error'])

    def test_auto_access_lookup_returns_student_details_and_excludes_non_students(self):
        career = Carrera.objects.create(nombre_carrera='Sistemas')
        group = Grupo.objects.create(nombre_grupo='A', carrera=career)
        student = Persona.objects.create(
            perfil='Alumno',
            matricula='ALU-AUTO-1',
            nombre='Ana',
            apellidos='Pérez',
            carrera=career,
            grupo=group,
        )
        Persona.objects.create(
            perfil='Docente',
            matricula='DOC-AUTO-1',
            nombre='Luis',
            apellidos='López',
        )

        response = self.client.get(reverse('buscar_alumno_auto_acceso'), {
            'cuenta': student.matricula,
        })
        teacher_response = self.client.get(reverse('buscar_alumno_auto_acceso'), {
            'cuenta': 'DOC-AUTO-1',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            'encontrado': True,
            'nombre': 'Ana',
            'apellidos': 'Pérez',
            'carrera': 'Sistemas',
            'grupo': str(group),
        })
        self.assertEqual(teacher_response.status_code, 404)

    def test_auto_access_records_visit_and_conversation_for_the_verified_student(self):
        student = Persona.objects.create(
            perfil='Alumno',
            matricula='ALU-AUTO-2',
            nombre='Carlos',
            apellidos='Ruiz',
        )

        for reason in ('Visita', 'Conversacion'):
            with self.subTest(reason=reason):
                response = self.client.post(reverse('auto_acceso'), {
                    'numero_cuenta': student.matricula,
                    'motivo_uso': reason,
                })

                self.assertRedirects(response, reverse('auto_acceso'))
                record = Registro.objects.get(motivo_uso=reason)
                self.assertEqual(record.modulo, 'Auto_Acceso')
                self.assertIsNone(record.tipo_registro)
                self.assertEqual(record.persona, student)
                self.assertEqual(record.registrado_por, self.user)

    def test_auto_access_rejects_an_account_that_is_not_a_student(self):
        Persona.objects.create(
            perfil='Docente',
            matricula='DOC-AUTO-2',
            nombre='Elena',
            apellidos='Díaz',
        )

        response = self.client.post(reverse('auto_acceso'), {
            'numero_cuenta': 'DOC-AUTO-2',
            'motivo_uso': 'Visita',
        })

        self.assertEqual(response.status_code, 200)
        self.assertIn('numero_cuenta', response.context['form'].errors)
        self.assertFalse(Registro.objects.filter(modulo='Auto_Acceso').exists())

    def test_autoacceso_class_view_uses_career_subject_catalog(self):
        response = self.client.get(reverse('autoacceso'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse('materias_autoacceso_carrera'))
        self.assertContains(
            response,
            '<select id="aaGrupoClase" name="grupo" required>',
        )
        self.assertNotContains(response, 'list="aaGruposClase"')
        self.assertNotContains(response, 'Primero busca al docente')

    def test_autoacceso_career_catalog_returns_only_its_subjects(self):
        career = Carrera.objects.create(nombre_carrera='Sistemas')
        other_career = Carrera.objects.create(nombre_carrera='Contabilidad')
        subject = Materia.objects.create(
            nombre_materia='Programación',
            carrera=career,
        )
        Materia.objects.create(
            nombre_materia='Contabilidad financiera',
            carrera=other_career,
        )

        response = self.client.get(
            reverse('materias_autoacceso_carrera'),
            {'carrera': career.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {'materias': [{'id': subject.pk, 'nombre': 'Programación'}]},
        )

    def test_auto_access_requires_module_permission(self):
        self.client.logout()
        user = UsuarioSistema.objects.create_user(
            username='sin_auto_acceso',
            password='Prueba-segura-123',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('auto_acceso'))

        self.assertRedirects(
            response,
            f"{reverse('homePage')}?next={reverse('auto_acceso')}",
        )


class SalaComputoViewTests(TestCase):
    def test_manual_class_loads_the_selected_group_in_the_kiosk(self):
        carrera = Carrera.objects.create(nombre_carrera='Sistemas')
        materia = Materia.objects.create(nombre_materia='Programación', carrera=carrera)
        grupo = Grupo.objects.create(nombre_grupo='301', semestre=3, carrera=carrera)
        otro_grupo = Grupo.objects.create(nombre_grupo='301', semestre=4, carrera=carrera)
        alumno = Persona.objects.create(perfil='Alumno', nombre='Ana', matricula='101', grupo=grupo, carrera=carrera)
        Persona.objects.create(perfil='Alumno', nombre='Luis', matricula='102', grupo=otro_grupo)

        docente = Persona.objects.create(perfil='Docente', matricula='100', nombre='Docente', carrera=carrera)
        url = reverse('alumnos_clase_manual_sala')
        params = {'carrera': carrera.pk, 'grupo': grupo.pk, 'materia': materia.pk, 'cuenta_docente': docente.matricula}
        response = self.client.get(url, params)

        self.assertEqual(response.status_code, 200)
        self.assertEqual([{k: a[k] for k in ('id', 'matricula', 'nombre')} for a in response.json()['alumnos']], [
            {'id': alumno.pk, 'matricula': '101', 'nombre': 'Ana'},
        ])
        another_career = Carrera.objects.create(nombre_carrera='Contabilidad')
        other_subject = Materia.objects.create(nombre_materia='Costos', carrera=another_career)
        self.assertEqual(self.client.get(url, {**params, 'materia': other_subject.pk}).status_code, 400)


    def test_entry_type_must_be_selected_before_its_form_is_shown(self):
        response = self.client.get(reverse('sala_computo'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Selecciona un tipo de entrada.')
        self.assertContains(response, 'data-registro-fields="Clase" hidden')
        self.assertContains(response, 'data-registro-type="Clase" aria-pressed="false"')
        self.assertContains(response, 'data-register-attendance')
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
        self.assertNotContains(response, 'data-demo-save')
        self.assertContains(response, 'list="registro-grupos"')
        self.assertContains(response, 'list="registro-materias"')

    def test_scheduling_forms_use_styled_time_picker_with_native_form_values(self):
        response = self.client.get(reverse('sala_computo'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'type="time" name="hora_inicio"')
        self.assertContains(response, 'type="time" name="hora_fin"')
        self.assertContains(response, 'data-time-picker')
        self.assertContains(response, 'Selecciona la hora')
        self.assertContains(response, 'data-time-apply')
        self.assertContains(response, 'data-nombre-ponente-interno')
        self.assertContains(response, 'data-ponente-externo-fields')
        self.assertContains(response, 'class="app-confirm-dialog"')
        self.assertContains(response, 'data-confirm-accept')

    def test_class_form_lists_careers_from_database(self):
        systems = Carrera.objects.create(nombre_carrera='Sistemas')
        accounting = Carrera.objects.create(nombre_carrera='Contabilidad')

        response = self.client.get(reverse('sala_computo'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context['clase_form'].fields['carrera'].choices),
            [
                ('', 'Selecciona la carrera'),
                (str(accounting.pk), 'Contabilidad'),
                (str(systems.pk), 'Sistemas'),
            ],
        )

    def test_today_classes_include_group_and_subject_for_registration_suggestions(self):
        career = Carrera.objects.create(nombre_carrera='Sistemas')
        subject = Materia.objects.create(nombre_materia='Programación', carrera=career)
        group = Grupo.objects.create(
            nombre_grupo='301', carrera=career, turno='MATUTINO', semestre=3,
        )
        today = timezone.localdate()
        tomorrow = today + timedelta(days=1)
        teacher = Persona.objects.create(
            perfil='Docente',
            matricula='DOC-REGISTRO-1',
            nombre='Ana',
            apellidos='Pérez',
        )
        with patch(
            'inicio.models.timezone.localtime',
            return_value=datetime.combine(timezone.localdate(), time(8, 0)),
        ):
            Clase.objects.create(
                materia=subject,
                grupo=group,
                docente=teacher,
                fecha=today,
                hora_inicio=time(9, 0),
                hora_fin=time(10, 0),
            )
        future_class = Clase.objects.create(
            materia=subject,
            grupo=group,
            docente=teacher,
            fecha=tomorrow,
            hora_inicio=time(9, 0),
            hora_fin=time(10, 0),
        )

        url = reverse('clases_registro')
        with patch(
            'inicio.views.timezone.localtime',
            return_value=timezone.make_aware(datetime.combine(today, time(9, 30))),
        ):
            response = self.client.get(url)
            future_response = self.client.get(url, {'fecha': tomorrow.isoformat()})
            invalid_response = self.client.get(url, {'fecha': '2026-02-30'})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [(clase['materia'], clase['grupo']) for clase in response.json()['clases']],
            [('Programación', str(group))],
        )
        self.assertTrue(response.json()['clases'][0]['en_horario'])
        self.assertEqual(future_response.status_code, 200)
        future_options = future_response.json()['clases']
        self.assertEqual([clase['id'] for clase in future_options], [future_class.pk])
        self.assertEqual(future_options[0]['grupo_id'], group.pk)
        self.assertEqual(future_options[0]['semestre'], 3)
        self.assertEqual(future_options[0]['turno'], 'MATUTINO')
        self.assertTrue(future_options[0]['proxima'])
        self.assertFalse(future_options[0]['en_horario'])
        self.assertEqual(invalid_response.status_code, 400)

    def test_class_submission_renders_date_validation_errors(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        response = self.client.post(reverse('sala_computo'), {
            'categoria': 'clase',
            'fecha': yesterday.isoformat(),
            'fecha_fin_repeticion': timezone.localdate().isoformat(),
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'La fecha de inicio no puede ser anterior a hoy.')
        self.assertEqual(response.context['active_schedule_view'], 'clase')

    def test_event_submission_renders_date_validation_errors(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        response = self.client.post(reverse('sala_computo'), {
            'categoria': 'evento',
            'tipo_evento': 'Taller',
            'nombre_evento': 'Evento de prueba',
            'pertenece_al_plantel': 'no',
            'nombre_ponente_externo': 'Ponente de prueba',
            'apellidos_ponente_externo': 'Externo',
            'fecha': yesterday.isoformat(),
            'hora_inicio': '09:00',
            'hora_fin': '10:00',
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'La fecha del evento no puede ser anterior a hoy.')
        self.assertEqual(response.context['active_schedule_view'], 'evento')

    def test_scheduling_and_editing_an_event_normalizes_external_speaker_names(self):
        data = {
            'categoria': 'evento',
            'tipo_evento': 'Taller',
            'nombre_evento': 'Introducción a Python 3',
            'pertenece_al_plantel': 'no',
            'nombre_ponente_externo': 'María José',
            'apellidos_ponente_externo': 'Núñez del Río',
            'institucion_ponente_externo': 'Institución 2-A',
            'fecha': (timezone.localdate() + timedelta(days=1)).isoformat(),
            'hora_inicio': '09:00',
            'hora_fin': '10:00',
        }

        response = self.client.post(reverse('sala_computo'), data)

        self.assertRedirects(response, reverse('sala_computo'), fetch_redirect_response=False)
        event = EventoTallerConferencia.objects.get()
        self.assertEqual(event.nombre_evento, 'Introducción a Python 3')
        self.assertEqual(event.ponente_externo.nombre, 'MARIA JOSE')
        self.assertEqual(event.ponente_externo.apellidos, 'NUÑEZ DEL RIO')
        self.assertEqual(event.ponente_externo.institucion, 'Institución 2-A')

        edit_url = reverse('editar_evento_agendado', args=[event.pk])
        response = self.client.post(edit_url, {
            **data,
            'nombre_ponente_externo': 'Ángela Lucía',
            'apellidos_ponente_externo': 'Peña López',
        })

        self.assertRedirects(response, edit_url, fetch_redirect_response=False)
        event.refresh_from_db()
        self.assertEqual(event.ponente_externo.nombre, 'ANGELA LUCIA')
        self.assertEqual(event.ponente_externo.apellidos, 'PEÑA LOPEZ')
        self.assertEqual(event.ponente_externo.institucion, 'Institución 2-A')

    def test_internal_speaker_lookup_returns_administrator_or_teacher(self):
        for perfil, matricula in (('Administrativo', '101'), ('Docente', '102')):
            with self.subTest(perfil=perfil):
                persona = Persona.objects.create(
                    perfil=perfil,
                    matricula=matricula,
                    nombre='Ana',
                    apellidos='Pérez',
                )

                response = self.client.get(reverse('buscar_ponente_sala'), {'cuenta': matricula})

                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {
                    'encontrado': True,
                    'persona_id': persona.pk,
                    'nombre': 'Ana Pérez',
                })

    def test_internal_speaker_lookup_rejects_student_profile(self):
        Persona.objects.create(
            perfil='Alumno',
            matricula='101',
            nombre='Luis',
            apellidos='López',
        )

        response = self.client.get(reverse('buscar_ponente_sala'), {'cuenta': '101'})

        self.assertEqual(response.status_code, 404)
        self.assertFalse(response.json()['encontrado'])

    def test_internal_speaker_lookup_rejects_non_numeric_account(self):
        response = self.client.get(
            reverse('buscar_ponente_sala'),
            {'cuenta': '101-A'},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('únicamente números', response.json()['error'])

    def test_student_lookup_rejects_non_numeric_account(self):
        response = self.client.get(
            reverse('buscar_alumno_sala'),
            {'cuenta': '301-A'},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('únicamente números', response.json()['error'])

    def test_visit_lookup_rejects_an_active_session_without_affecting_default_lookup(self):
        student = Persona.objects.create(
            perfil='Alumno', matricula='301', nombre='Ana', apellidos='Pérez',
        )
        Registro.objects.create(
            persona=student,
            modulo='Sala_Computo',
            tipo_registro='Visita',
            fecha=timezone.localdate(),
            hora_entrada=time(9, 0),
        )
        url = reverse('buscar_alumno_sala')

        visit_response = self.client.get(url, {'cuenta': student.matricula, 'tipo': 'visita'})
        self.assertEqual(visit_response.status_code, 409)
        self.assertEqual(visit_response.json()['codigo'], 'sesion_activa')
        self.assertFalse(visit_response.json()['encontrado'])

        default_response = self.client.get(url, {'cuenta': student.matricula})
        self.assertEqual(default_response.status_code, 200)
        self.assertEqual(default_response.json(), {
            'encontrado': True,
            'persona_id': student.pk,
            'nombre': 'Ana Pérez',
        })

    def test_exit_lookup_rejects_non_numeric_account_without_a_folio(self):
        response = self.client.get(
            reverse('buscar_salida_sala'),
            {'cuenta': '301-A'},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('únicamente números', response.json()['error'])

    def test_class_search_rejects_non_numeric_teacher_account(self):
        response = self.client.get(
            reverse('buscar_clases_registro'),
            {'docente': 'DOC-103'},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('únicamente números', response.json()['error'])

    def test_teacher_lookup_returns_teacher_and_career_from_database(self):
        career = Carrera.objects.create(nombre_carrera='Sistemas')
        teacher = Persona.objects.create(
            perfil='Docente',
            matricula='DOC-102',
            nombre='Ana',
            apellidos='Pérez',
            carrera=career,
        )

        response = self.client.get(reverse('buscar_docente_sala'), {'cuenta': teacher.matricula})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            'encontrado': True,
            'persona_id': teacher.pk,
            'nombre': 'Ana Pérez',
            'carrera_id': career.pk,
            'carrera': 'Sistemas',
        })

    def test_teacher_lookup_can_enforce_numeric_accounts_for_sala_forms(self):
        response = self.client.get(reverse('buscar_docente_sala'), {
            'cuenta': 'DOC-102',
            'numeric_only': '1',
        })

        self.assertEqual(response.status_code, 400)
        self.assertIn('únicamente números', response.json()['error'])

    def test_teacher_lookup_does_not_return_students(self):
        Persona.objects.create(
            perfil='Alumno',
            matricula='ALU-102',
            nombre='Luis',
            apellidos='López',
        )

        response = self.client.get(reverse('buscar_docente_sala'), {'cuenta': 'ALU-102'})

        self.assertEqual(response.status_code, 404)
        self.assertFalse(response.json()['encontrado'])

    def test_class_catalogs_only_return_entries_for_the_teacher_career(self):
        career = Carrera.objects.create(nombre_carrera='Sistemas')
        other_career = Carrera.objects.create(nombre_carrera='Contabilidad')
        teacher = Persona.objects.create(
            perfil='Docente',
            matricula='103',
            nombre='Ana',
            apellidos='Pérez',
            carrera=career,
        )
        subject = Materia.objects.create(nombre_materia='Programación', carrera=career)
        Materia.objects.create(nombre_materia='Contabilidad financiera', carrera=other_career)
        group = Grupo.objects.create(
            nombre_grupo='A',
            semestre=1,
            turno='Matutino',
            carrera=career,
        )
        Grupo.objects.create(nombre_grupo='B', carrera=other_career)

        response = self.client.get(reverse('catalogos_clase_docente'), {
            'cuenta': teacher.matricula,
            'carrera': career.pk,
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            'carreras': [{'id': career.pk, 'nombre': 'Sistemas'}],
            'materias': [{'id': subject.pk, 'nombre': 'Programación'}],
            'grupos': [{'id': group.pk, 'nombre': str(group)}],
        })

    def test_class_catalogs_reject_a_career_different_from_the_teacher(self):
        career = Carrera.objects.create(nombre_carrera='Sistemas')
        other_career = Carrera.objects.create(nombre_carrera='Contabilidad')
        teacher = Persona.objects.create(
            perfil='Docente',
            matricula='104',
            nombre='Ana',
            apellidos='Pérez',
            carrera=career,
        )

        response = self.client.get(reverse('catalogos_clase_docente'), {
            'cuenta': teacher.matricula,
            'carrera': other_career.pk,
        })

        self.assertEqual(response.status_code, 400)
        self.assertIn('La carrera seleccionada no corresponde al docente.', response.json()['error'])

    def test_class_catalogs_reject_non_numeric_teacher_accounts(self):
        career = Carrera.objects.create(nombre_carrera='Sistemas')

        response = self.client.get(reverse('catalogos_clase_docente'), {
            'cuenta': 'DOC-104',
            'carrera': career.pk,
        })

        self.assertEqual(response.status_code, 400)
        self.assertIn('únicamente números', response.json()['error'])

    def test_unassigned_teacher_can_load_catalogs_for_a_selected_career(self):
        career = Carrera.objects.create(nombre_carrera='Sistemas')
        other_career = Carrera.objects.create(nombre_carrera='Contabilidad')
        teacher = Persona.objects.create(
            perfil='Docente',
            matricula='105',
            nombre='Ana',
            apellidos='Pérez',
        )
        subject = Materia.objects.create(nombre_materia='Programación', carrera=career)
        Materia.objects.create(nombre_materia='Contabilidad financiera', carrera=other_career)
        group = Grupo.objects.create(nombre_grupo='A', carrera=career)
        Grupo.objects.create(nombre_grupo='B', carrera=other_career)

        response = self.client.get(reverse('catalogos_clase_docente'), {
            'cuenta': teacher.matricula,
            'carrera': career.pk,
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                'carreras': [
                    {'id': other_career.pk, 'nombre': 'Contabilidad'},
                    {'id': career.pk, 'nombre': 'Sistemas'},
                ],
                'materias': [{'id': subject.pk, 'nombre': 'Programación'}],
                'grupos': [{'id': group.pk, 'nombre': str(group)}],
            },
        )

    def test_class_submission_validates_database_catalogs_and_saves(self):
        career = Carrera.objects.create(nombre_carrera='Sistemas')
        teacher = Persona.objects.create(
            perfil='Docente',
            matricula='106',
            nombre='Ana',
            apellidos='Pérez',
            carrera=career,
        )
        subject = Materia.objects.create(nombre_materia='Programación', carrera=career)
        group = Grupo.objects.create(nombre_grupo='A', carrera=career)
        Persona.objects.create(perfil='Alumno', nombre='Luis', matricula='200', carrera=career, grupo=group)
        start = timezone.localdate() + timedelta(days=1)
        while start.weekday() > 4:
            start += timedelta(days=1)

        response = self.client.post(reverse('sala_computo'), {
            'categoria': 'clase',
            'tipo_actividad': 'regular',
            'numero_cuenta_docente': teacher.matricula,
            'docente_id': str(teacher.pk),
            'carrera': str(career.pk),
            'materia': str(subject.pk),
            'grupo': str(group.pk),
            'fecha': start.isoformat(),
            'fecha_fin_repeticion': start.isoformat(),
            'hora_inicio': '09:00',
            'hora_fin': '10:00',
            'dias_repeticion': [str(start.weekday())],
        })

        self.assertRedirects(response, reverse('sala_computo'))
        self.assertEqual(Clase.objects.count(), 1)


    def test_class_submission_saves_for_unassigned_teacher_and_selected_career(self):
        career = Carrera.objects.create(nombre_carrera='Sistemas')
        teacher = Persona.objects.create(
            perfil='Docente',
            matricula='107',
            nombre='Ana',
            apellidos='Pérez',
        )
        subject = Materia.objects.create(nombre_materia='Programación', carrera=career)
        group = Grupo.objects.create(nombre_grupo='A', carrera=career)
        Persona.objects.create(perfil='Alumno', nombre='Luis', matricula='200', carrera=career, grupo=group)
        start = timezone.localdate() + timedelta(days=1)
        while start.weekday() > 4:
            start += timedelta(days=1)

        response = self.client.post(reverse('sala_computo'), {
            'categoria': 'clase',
            'tipo_actividad': 'regular',
            'numero_cuenta_docente': teacher.matricula,
            'docente_id': str(teacher.pk),
            'carrera': str(career.pk),
            'materia': str(subject.pk),
            'grupo': str(group.pk),
            'fecha': start.isoformat(),
            'fecha_fin_repeticion': start.isoformat(),
            'hora_inicio': '09:00',
            'hora_fin': '10:00',
            'dias_repeticion': [str(start.weekday())],
        })

        self.assertRedirects(response, reverse('sala_computo'))
        clase = Clase.objects.get()
        self.assertEqual(clase.docente, teacher)
        self.assertEqual(clase.materia, subject)
        self.assertEqual(clase.grupo, group)


    def test_agenda_preparation_saves_effective_rosters_without_attendance(self):
        career = Carrera.objects.create(nombre_carrera='Sistemas')
        group = Grupo.objects.create(nombre_grupo='A', carrera=career)
        teacher = Persona.objects.create(
            perfil='Docente', matricula='107', nombre='Ana', carrera=career,
        )
        excluded = Persona.objects.create(
            perfil='Alumno', matricula='201', nombre='Elena', grupo=group, carrera=career,
        )
        added = Persona.objects.create(perfil='Alumno', matricula='202', nombre='Luis', carrera=career)
        subject = Materia.objects.create(nombre_materia='Programación', carrera=career)
        start = timezone.localdate() + timedelta(days=7 - timezone.localdate().weekday())
        payload = {
            'categoria': 'clase',
            'tipo_actividad': 'regular',
            'numero_cuenta_docente': teacher.matricula,
            'docente_id': teacher.pk,
            'carrera': career.pk,
            'materia': subject.pk,
            'grupo': group.pk,
            'fecha': start.isoformat(),
            'fecha_fin_repeticion': (start + timedelta(days=10)).isoformat(),
            'hora_inicio': '09:00',
            'hora_fin': '10:00',
            'dias_repeticion': ['0', '3'],
        }
        roster = self.client.get(reverse('alumnos_grupo_agenda'), {'grupo': group.pk, 'carrera': career.pk, 'cuenta_docente': teacher.matricula})
        self.assertEqual([item['id'] for item in roster.json()['alumnos']], [excluded.pk])
        self.assertFalse(Clase.objects.exists())

        payload['alumnos'] = json.dumps([added.pk])
        response = self.client.post(reverse('sala_computo'), payload)
        self.assertRedirects(response, reverse('sala_computo'))
        sessions = list(Clase.objects.order_by('fecha'))
        self.assertEqual([clase.fecha for clase in sessions], [
            start + timedelta(days=offset) for offset in (0, 3, 7, 10)
        ])
        self.assertIsNotNone(sessions[0].programacion_id)
        for clase in sessions:
            self.assertEqual(clase.programacion_id, sessions[0].programacion_id)
            self.assertEqual(list(clase.lista_personalizada.alumnos.values_list('pk', flat=True)), [added.pk])
        self.assertFalse(Asistencia.objects.exists())
        self.assertFalse(Registro.objects.exists())


    def test_class_submission_rejects_a_subject_from_another_career(self):
        career = Carrera.objects.create(nombre_carrera='Sistemas')
        other_career = Carrera.objects.create(nombre_carrera='Contabilidad')
        teacher = Persona.objects.create(
            perfil='Docente',
            matricula='108',
            nombre='Ana',
            apellidos='Pérez',
            carrera=career,
        )
        foreign_subject = Materia.objects.create(
            nombre_materia='Contabilidad financiera',
            carrera=other_career,
        )
        group = Grupo.objects.create(nombre_grupo='A', carrera=career)
        start = timezone.localdate() + timedelta(days=1)
        while start.weekday() > 4:
            start += timedelta(days=1)

        response = self.client.post(reverse('sala_computo'), {
            'categoria': 'clase',
            'tipo_actividad': 'regular',
            'numero_cuenta_docente': teacher.matricula,
            'docente_id': str(teacher.pk),
            'carrera': str(career.pk),
            'materia': str(foreign_subject.pk),
            'grupo': str(group.pk),
            'fecha': start.isoformat(),
            'fecha_fin_repeticion': start.isoformat(),
            'hora_inicio': '09:00',
            'hora_fin': '10:00',
            'dias_repeticion': [str(start.weekday())],
        })

        self.assertEqual(response.status_code, 200)
        self.assertIn('materia', response.context['clase_form'].errors)
        self.assertFalse(Clase.objects.exists())

    def test_equipment_lookup_preserves_available_default_and_can_include_all(self):
        available = Equipo.objects.create(no_equipo='PC-01', lugar='Sala', estado='Disponible')
        occupied = Equipo.objects.create(no_equipo='PC-02', lugar='Sala', estado='Ocupado')
        Equipo.objects.create(no_equipo='PC-03', lugar='Biblioteca', estado='Disponible')

        available_response = self.client.get(reverse('equipos_sala'))
        all_response = self.client.get(reverse('equipos_sala'), {'todos': '1'})

        self.assertEqual(available_response.status_code, 200)
        self.assertEqual([item['id'] for item in available_response.json()['equipos']], [available.pk])
        self.assertEqual(
            [item['id'] for item in all_response.json()['equipos']],
            [available.pk, occupied.pk],
        )

    def test_visit_equipment_disappears_during_use_and_returns_after_exit(self):
        student = Persona.objects.create(perfil='Alumno', matricula='301', nombre='Ana')
        other_student = Persona.objects.create(perfil='Alumno', matricula='302', nombre='Luis')
        equipment = Equipo.objects.create(no_equipo='PC-01', lugar='Sala', estado='Disponible')
        available = Equipo.objects.create(no_equipo='PC-02', lugar='Sala', estado='Disponible')
        equipment_url = reverse('equipos_sala')
        entry_url = reverse('registrar_entrada_sala')
        day = timezone.localdate()

        response = self.client.get(equipment_url)
        self.assertEqual([item['id'] for item in response.json()['equipos']], [equipment.pk, available.pk])
        with patch('inicio.views.timezone.localtime', return_value=datetime.combine(day, time(9, 0))):
            entry = self.client.post(entry_url, {
                'tipo': 'visita', 'persona_id': student.pk, 'equipo_id': equipment.pk,
            })
            self.assertEqual(entry.status_code, 200, entry.json())
            conflict = self.client.post(entry_url, {
                'tipo': 'visita', 'persona_id': other_student.pk, 'equipo_id': equipment.pk,
            })

        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.json()['codigo'], 'equipo_no_disponible')
        self.assertEqual(Registro.objects.filter(equipo=equipment).count(), 1)
        response = self.client.get(equipment_url)
        self.assertEqual([item['id'] for item in response.json()['equipos']], [available.pk])

        with patch('inicio.views.timezone.localtime', return_value=datetime.combine(day, time(9, 30))):
            closed = self.client.post(reverse('registrar_salida_sala'), {
                'registro_id': entry.json()['registro_id'],
            })

        self.assertEqual(closed.status_code, 200, closed.json())
        response = self.client.get(equipment_url)
        self.assertEqual([item['id'] for item in response.json()['equipos']], [equipment.pk, available.pk])

    def test_equipment_lookup_releases_a_device_with_an_open_record_from_a_prior_day(self):
        equipment = Equipo.objects.create(
            no_equipo='PC-OLD',
            lugar='Sala',
            estado='Ocupado',
        )
        previous_student = Persona.objects.create(
            perfil='Alumno',
            matricula='501',
            nombre='Luis',
            apellidos='López',
        )
        record = Registro.objects.create(
            modulo='Sala_Computo',
            tipo_registro='Visita',
            persona=previous_student,
            equipo=equipment,
            fecha=timezone.localdate() - timedelta(days=4),
            hora_entrada=time(9, 0),
        )

        response = self.client.get(reverse('equipos_sala'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item['id'] for item in response.json()['equipos']], [equipment.pk])
        equipment.refresh_from_db()
        record.refresh_from_db()
        self.assertEqual(equipment.estado, 'Ocupado')
        self.assertIsNone(record.hora_salida)

    def test_entry_can_use_a_device_with_an_open_record_from_a_prior_day(self):
        equipment = Equipo.objects.create(
            no_equipo='PC-OLD-ENTRY',
            lugar='Sala',
            estado='Ocupado',
        )
        student = Persona.objects.create(
            perfil='Alumno',
            matricula='502',
            nombre='Luis',
            apellidos='López',
        )
        Registro.objects.create(
            modulo='Sala_Computo',
            tipo_registro='Visita',
            persona=student,
            equipo=equipment,
            fecha=timezone.localdate() - timedelta(days=4),
            hora_entrada=time(9, 0),
        )

        response = self.client.post(reverse('registrar_entrada_sala'), {
            'tipo': 'visita',
            'persona_id': student.pk,
            'equipo_id': equipment.pk,
        })

        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(Registro.objects.filter(equipo=equipment).count(), 2)

    def test_equipment_lookup_sorts_numeric_numbers_in_natural_order(self):
        for number in ('10', '2', '1'):
            Equipo.objects.create(no_equipo=number, lugar='Sala', estado='Disponible')

        response = self.client.get(reverse('equipos_sala'))

        self.assertEqual(
            [item['nombre'] for item in response.json()['equipos']],
            ['1', '2', '10'],
        )

    def test_equipment_history_filters_by_equipment_date_and_type(self):
        equipment = Equipo.objects.create(no_equipo='PC-11', lugar='Sala')
        other_equipment = Equipo.objects.create(no_equipo='PC-12', lugar='Sala')
        person = Persona.objects.create(
            perfil='Alumno',
            matricula='ALU-111',
            nombre='Luis',
            apellidos='López',
        )
        Registro.objects.create(
            equipo=equipment,
            persona=person,
            modulo='Sala_Computo',
            tipo_registro='Clase',
            fecha=timezone.localdate(),
            hora_entrada=time(9, 0),
        )
        Registro.objects.create(
            equipo=other_equipment,
            persona=person,
            modulo='Sala_Computo',
            tipo_registro='Visita',
            fecha=timezone.localdate(),
            hora_entrada=time(10, 0),
        )

        response = self.client.get(reverse('historial_equipo_sala'), {
            'equipo_id': equipment.pk,
            'fecha': timezone.localdate().isoformat(),
            'tipo': 'CLASE',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['registros'], [{
            'id': Registro.objects.get(equipo=equipment).pk,
            'tipo': 'Clase',
            'persona': 'Luis López',
            'cuenta': 'ALU-111',
            'fecha': timezone.localdate().isoformat(),
            'hora': '09:00',
        }])

        today = timezone.localdate()
        yesterday = today - timedelta(days=1)
        previous_record = Registro.objects.create(
            equipo=equipment, persona=person, modulo='Sala_Computo',
            tipo_registro='Clase', fecha=yesterday, hora_entrada=time(11, 0),
        )
        Registro.objects.create(
            equipo=equipment, persona=person, modulo='Sala_Computo',
            tipo_registro='Clase', fecha=today - timedelta(days=2), hora_entrada=time(8, 0),
        )
        url = reverse('historial_equipo_sala')
        filters = {'equipo_id': equipment.pk, 'fecha_desde': yesterday, 'fecha_hasta': today, 'tipo': 'CLASE'}
        response = self.client.get(url, filters)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [row['id'] for row in response.json()['registros']],
            [previous_record.pk, Registro.objects.get(equipo=equipment, fecha=today).pk],
        )
        self.assertEqual(self.client.get(url, {**filters, 'fecha_desde': today, 'fecha_hasta': yesterday}).status_code, 400)

    def test_incident_history_and_export_include_only_sala_reports(self):
        url = reverse('historial_incidencias_sala')
        self.assertEqual(self.client.get(url).status_code, 403)
        operator = UsuarioSistema.objects.create_user(
            username='operador_bitacora', rol='operador', mod_sala_computo=True,
        )
        self.client.force_login(operator)
        for number, location in [('PC-21', 'Sala'), ('PC-22', 'Biblioteca')]:
            equipment = Equipo.objects.create(no_equipo=number, lugar=location)
            equipment.incidencias.create(descripcion_falla='=1+1', usuario_sistema=operator)

        history = self.client.get(url).json()
        self.assertEqual([row[1] for row in history['incidencias']], ['PC-21'])
        today = timezone.localdate().isoformat()
        self.assertEqual(self.client.get(url, {'formato': 'xlsx'}).status_code, 400)
        export = self.client.get(url, {'formato': 'xlsx', 'desde': today, 'hasta': today})
        self.assertEqual(export.status_code, 200)
        workbook = load_workbook(BytesIO(export.content))
        sheet = workbook.active
        self.assertEqual(sheet.max_row, 2)
        self.assertEqual(sheet['B2'].value, 'PC-21')
        self.assertEqual(sheet['C2'].value, '=1+1')
        self.assertEqual(sheet['C2'].data_type, 's')
        workbook.close()

    def test_incident_submission_saves_equipment_without_retired_fields(self):
        equipment = Equipo.objects.create(no_equipo='PC-21', lugar='Sala')
        person = Persona.objects.create(
            perfil='Alumno',
            matricula='ALU-121',
            nombre='Ana',
            apellidos='Pérez',
        )
        record = Registro.objects.create(
            equipo=equipment,
            persona=person,
            modulo='Sala_Computo',
            tipo_registro='Visita',
            fecha=timezone.localdate(),
            hora_entrada=time(11, 0),
        )

        response = self.client.post(reverse('registrar_incidencia_sala'), {
            'equipo_id': equipment.pk,
            'registro_id': record.pk,
            'momento_deteccion': 'durante_uso',
            'descripcion': 'El teclado no responde.',
        })

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['guardado'])
        incidencia = equipment.incidencias.get()
        self.assertEqual(incidencia.equipo, equipment)
        for field in ('registro', 'momento_deteccion', 'estado_atencion'):
            self.assertFalse(hasattr(incidencia, field))
        self.assertEqual(incidencia.descripcion_falla, 'El teclado no responde.')

    def test_external_attendee_can_register_for_multiple_events_in_one_request(self):
        day = timezone.localdate()
        speaker = Externo.objects.create(nombre='Ponente', apellidos='Externo')
        with patch('inicio.models.timezone.localtime', return_value=datetime.combine(day, time(8, 0))):
            events = [
                EventoTallerConferencia.objects.create(
                    tipo_evento='Taller', nombre_evento=f'Taller {hour}',
                    tipo_ponente='Externo', ponente_externo=speaker, fecha=day,
                    hora_inicio=time(9, 0), hora_fin=time(hour, 0),
                )
                for hour in (10, 11)
            ]
        equipment = Equipo.objects.create(no_equipo='PC-32', lugar='Sala')
        data = {
            'tipo': 'evento', 'nombre': 'María', 'apellidos': 'Gómez',
            'equipo_id': equipment.pk, 'evento_id': [event.pk for event in events],
        }
        url = reverse('registrar_entrada_sala')
        with patch('inicio.views.timezone.localtime', return_value=datetime.combine(day, time(10, 30))):
            unavailable = self.client.post(url, data)
        self.assertEqual(unavailable.status_code, 409)
        self.assertFalse(Registro.objects.filter(evento__in=events).exists())

        with patch('inicio.views.timezone.localtime', return_value=datetime.combine(day, time(9, 30))):
            entry = self.client.post(url, data)
            repeated = self.client.post(url, data)
        self.assertEqual(entry.status_code, 200, entry.json())
        self.assertEqual(repeated.status_code, 409)
        records = Registro.objects.filter(pk__in=entry.json()['registro_ids']).order_by('evento_id')
        first, second = records
        self.assertEqual([first.evento_id, second.evento_id], data['evento_id'])
        self.assertEqual(first.externo_id, second.externo_id)
        self.assertEqual(first.externo.nombre, 'MARIA')
        self.assertEqual(first.externo.apellidos, 'GOMEZ')
        self.assertIsNone(first.equipo_id)
        self.assertEqual(second.equipo_id, equipment.pk)

    def _create_morning_event(self, name='Taller de prueba'):
        day = timezone.localdate()
        speaker = Externo.objects.create(
            nombre='Ponente',
            apellidos='Externo',
            institucion='Universidad de prueba',
        )
        with patch(
            'inicio.models.timezone.localtime',
            return_value=datetime.combine(day, time(8, 0)),
        ):
            return EventoTallerConferencia.objects.create(
                tipo_evento='Taller',
                nombre_evento=name,
                tipo_ponente='Externo',
                ponente_externo=speaker,
                fecha=day,
                hora_inicio=time(9, 0),
                hora_fin=time(10, 0),
            )

    def test_external_event_attendee_can_register_find_and_close_entry_by_folio(self):
        event = self._create_morning_event()
        equipment = Equipo.objects.create(no_equipo='PC-31', lugar='Sala')
        with patch(
            'inicio.views.timezone.localtime',
            return_value=datetime.combine(event.fecha, time(9, 30)),
        ):
            entry = self.client.post(reverse('registrar_entrada_sala'), {
                'tipo': 'evento',
                'evento_id': event.pk,
                'nombre': 'Mari\u0301a José',
                'apellidos': 'Mun\u0303oz de la Peña',
                'institucion': 'Institución 2-A & B',
                'equipo_id': equipment.pk,
            })
        self.assertEqual(entry.status_code, 200, entry.json())
        record = Registro.objects.get(pk=entry.json()['registro_id'])
        self.assertEqual(record.externo.nombre, 'MARIA JOSE')
        self.assertEqual(record.externo.apellidos, 'MUÑOZ DE LA PEÑA')
        self.assertEqual(record.externo.institucion, 'Institución 2-A & B')

        lookup = self.client.get(reverse('buscar_salida_sala'), {'folio': f'R-{record.pk}'})

        self.assertEqual(lookup.status_code, 200)
        self.assertEqual(lookup.json()['nombre'], 'MARIA JOSE MUÑOZ DE LA PEÑA')
        self.assertEqual(lookup.json()['cuenta'], '')

        close = self.client.post(reverse('registrar_salida_sala'), {'registro_id': record.pk})

        self.assertEqual(close.status_code, 200)
        record.refresh_from_db()
        equipment.refresh_from_db()
        self.assertIsNotNone(record.hora_salida)
        self.assertEqual(equipment.estado, 'Disponible')

    def test_visit_rejects_a_second_open_session_for_the_same_person(self):
        student = Persona.objects.create(
            perfil='Alumno',
            matricula='301',
            nombre='Ana',
            apellidos='Pérez',
        )
        Registro.objects.create(
            persona=student,
            modulo='Sala_Computo',
            tipo_registro='Visita',
            fecha=timezone.localdate(),
            hora_entrada=time(9, 0),
        )

        response = self.client.post(reverse('registrar_entrada_sala'), {
            'tipo': 'visita',
            'persona_id': student.pk,
        })

        self.assertEqual(response.status_code, 409)
        self.assertIn('sesión activa', response.json()['error'])
        self.assertEqual(response.json()['codigo'], 'sesion_activa')
        self.assertEqual(Registro.objects.filter(persona=student).count(), 1)

    def test_visit_allows_a_new_session_after_the_previous_one_closed(self):
        student = Persona.objects.create(
            perfil='Alumno',
            matricula='302',
            nombre='Ana',
            apellidos='Pérez',
        )
        Registro.objects.create(
            persona=student,
            modulo='Sala_Computo',
            tipo_registro='Visita',
            fecha=timezone.localdate(),
            hora_entrada=time(8, 0),
            hora_salida=time(8, 30),
        )

        lookup = self.client.get(reverse('buscar_alumno_sala'), {
            'cuenta': student.matricula, 'tipo': 'visita',
        })
        self.assertEqual(lookup.status_code, 200)
        self.assertEqual(lookup.json()['persona_id'], student.pk)

        response = self.client.post(reverse('registrar_entrada_sala'), {
            'tipo': 'visita',
            'persona_id': student.pk,
        })

        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(Registro.objects.filter(persona=student).count(), 2)

    def test_event_rejects_the_same_attendee_twice(self):
        event = self._create_morning_event()
        other_event = self._create_morning_event('Otro taller')
        attendee = Externo.objects.create(
            nombre='María',
            apellidos='Gómez',
            institucion='Institución visitante',
        )
        Registro.objects.create(
            externo=attendee,
            evento=event,
            modulo='Sala_Computo',
            tipo_registro='Evento',
            fecha=event.fecha,
            hora_entrada=time(9, 0),
            hora_salida=time(9, 15),
        )

        with patch(
            'inicio.views.timezone.localtime',
            return_value=datetime.combine(event.fecha, time(9, 30)),
        ):
            response = self.client.post(reverse('registrar_entrada_sala'), {
                'tipo': 'evento',
                'evento_id': [event.pk, other_event.pk],
                'nombre': 'MARIA',
                'apellidos': 'GOMEZ',
                'institucion': 'institución visitante',
            })

        self.assertEqual(response.status_code, 409)
        self.assertIn('ya está registrada', response.json()['error'])
        self.assertEqual(Registro.objects.filter(evento=event).count(), 1)
        self.assertFalse(Registro.objects.filter(evento=other_event).exists())

    def test_event_rejects_numbers_and_symbols_in_attendee_names(self):
        event = self._create_morning_event()
        data = {'tipo': 'evento', 'evento_id': event.pk, 'nombre': 'Ana', 'apellidos': 'Pérez'}
        url = reverse('registrar_entrada_sala')

        with patch(
            'inicio.views.timezone.localtime',
            return_value=datetime.combine(event.fecha, time(9, 30)),
        ):
            for field, invalid_value in (('nombre', 'Ana2'), ('apellidos', 'Pérez@')):
                with self.subTest(field=field):
                    response = self.client.post(url, {**data, field: invalid_value})
                    self.assertEqual(response.status_code, 400)

        self.assertFalse(Registro.objects.filter(evento=event).exists())
        self.assertEqual(Externo.objects.count(), 1)

    def test_class_individual_entry_preserves_pending_students_and_equipment(self):
        from .services.listas_clase import guardar_listas_iniciales
        from .services.asistencias_clase import finalizar_asistencias
        career = Carrera.objects.create(nombre_carrera='Sistemas')
        group = Grupo.objects.create(nombre_grupo='A', carrera=career)
        subject = Materia.objects.create(nombre_materia='Programación', carrera=career)
        teacher = Persona.objects.create(perfil='Docente', matricula='131', nombre='Elena', carrera=career)
        students = [Persona.objects.create(perfil='Alumno', matricula=str(132 + n),
            nombre=nombre, carrera=career, grupo=group) for n, nombre in enumerate(('Luis', 'Ana'))]
        today = timezone.localdate()
        def momento(hora):
            return timezone.make_aware(datetime.combine(today, hora))
        with patch('django.utils.timezone.now', return_value=momento(time(8))):
            clase = Clase.objects.create(materia=subject, grupo=group, docente=teacher,
                fecha=today, hora_inicio=time(9), hora_fin=time(10))
            guardar_listas_iniciales([clase], [p.pk for p in students])
        self.assertFalse(Asistencia.objects.filter(clase=clase).exists())
        self.assertFalse(Registro.objects.filter(clase=clase).exists())
        equipment = Equipo.objects.create(no_equipo='PC-41', lugar='Sala')
        payload = {'clase_id': clase.pk, 'alumno_id': students[0].pk,
            'cuenta': students[0].matricula, 'equipo_id': equipment.pk}
        with patch('django.utils.timezone.now', return_value=momento(time(9, 30))):
            response = self.client.post(reverse('registrar_asistencia_sala'), payload)
            self.assertEqual(response.status_code, 200, response.json())
            repeated = self.client.post(reverse('registrar_asistencia_sala'), payload)
            self.assertEqual(repeated.status_code, 200, repeated.json())
            self.assertTrue(repeated.json()['yaRegistrado'])
            self.assertEqual(Asistencia.objects.filter(clase=clase).count(), 1)
            self.assertFalse(Asistencia.objects.filter(clase=clase, alumno=students[1]).exists())
            restored = self.client.get(reverse('alumnos_clase_registro'), {'clase_id': clase.pk}).json()
            entered = next(row for row in restored['alumnos'] if row['id'] == students[0].pk)
            self.assertTrue(entered['entrada']['confirmada'])
            self.assertEqual(entered['matricula'], '')
        with patch('django.utils.timezone.now', return_value=momento(time(10))):
            self.assertEqual(finalizar_asistencias(clase), 1)
            self.assertEqual(finalizar_asistencias(clase), 0)
        self.assertEqual(set(Asistencia.objects.filter(clase=clase).values_list('estado', flat=True)), {'Asistió', 'Falta'})
        self.assertEqual(Registro.objects.filter(clase=clase).count(), 1)
        equipment.refresh_from_db()
        self.assertEqual(equipment.estado, 'Ocupado')

    def test_class_attendance_rejects_a_person_with_another_open_session(self):
        career = Carrera.objects.create(nombre_carrera='Sistemas')
        group = Grupo.objects.create(nombre_grupo='A', carrera=career)
        subject = Materia.objects.create(nombre_materia='Programación', carrera=career)
        teacher = Persona.objects.create(
            perfil='Docente',
            matricula='401',
            nombre='Elena',
            apellidos='Ruiz',
            carrera=career,
        )
        student = Persona.objects.create(
            perfil='Alumno',
            matricula='402',
            nombre='Luis',
            apellidos='López',
            carrera=career,
            grupo=group,
        )
        with patch(
            'inicio.models.timezone.localtime',
            return_value=datetime.combine(timezone.localdate(), time(8, 0)),
        ):
            clase = Clase.objects.create(
                materia=subject,
                grupo=group,
                docente=teacher,
                fecha=timezone.localdate(),
                hora_inicio=time(9, 0),
                hora_fin=time(10, 0),
            )
        Registro.objects.create(
            persona=student,
            modulo='Sala_Computo',
            tipo_registro='Visita',
            fecha=timezone.localdate(),
            hora_entrada=time(8, 30),
        )

        with patch(
            'inicio.views.timezone.localtime',
            return_value=datetime.combine(timezone.localdate(), time(9, 30)),
        ):
            response = self.client.post(reverse('registrar_asistencia_sala'), {
                'clase_id': clase.pk,
                'alumno_id': student.pk, 'cuenta': student.matricula,
            })

        self.assertEqual(response.status_code, 409)
        self.assertIn('sesión activa', response.json()['error'])
        self.assertFalse(Asistencia.objects.filter(clase=clase).exists())



class RegistroClaseFormValidationTests(TestCase):
    def form(self, **data):
        defaults = {
            'fecha': (timezone.localdate() + timedelta(days=1)).isoformat(),
            'fecha_fin_repeticion': (timezone.localdate() + timedelta(days=8)).isoformat(),
            'hora_inicio': '09:00',
            'hora_fin': '10:00',
            'dias_repeticion': [str((timezone.localdate() + timedelta(days=1)).weekday())],
        }
        defaults.update(data)
        return RegistroClaseForm(data=defaults)

    def test_rejects_start_date_in_the_past(self):
        form = self.form(
            fecha=(timezone.localdate() - timedelta(days=1)).isoformat(),
        )

        self.assertFalse(form.is_valid())
        self.assertIn('La fecha de inicio no puede ser anterior a hoy.', form.errors['fecha'])

    def test_rejects_non_numeric_teacher_account(self):
        form = self.form(numero_cuenta_docente='DOC-123')

        self.assertFalse(form.is_valid())
        self.assertIn(
            'El número de cuenta debe contener únicamente números.',
            form.errors['numero_cuenta_docente'],
        )

    def test_rejects_end_date_in_the_past(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        form = self.form(
            fecha=yesterday.isoformat(),
            fecha_fin_repeticion=yesterday.isoformat(),
            dias_repeticion=[str(yesterday.weekday())],
        )

        self.assertFalse(form.is_valid())
        self.assertIn('La fecha final no puede ser anterior a hoy.', form.errors['fecha_fin_repeticion'])

    def test_rejects_end_date_before_start_date(self):
        start = timezone.localdate() + timedelta(days=7)
        form = self.form(
            fecha=start.isoformat(),
            fecha_fin_repeticion=(start - timedelta(days=1)).isoformat(),
            dias_repeticion=[str(start.weekday())],
        )

        self.assertFalse(form.is_valid())
        self.assertIn(
            'La fecha final debe ser igual o posterior a la fecha inicial.',
            form.errors['fecha_fin_repeticion'],
        )

    def test_rejects_end_time_equal_to_or_before_start_time(self):
        for end_time in ('09:00', '08:59'):
            with self.subTest(end_time=end_time):
                form = self.form(hora_fin=end_time)

                self.assertFalse(form.is_valid())
                self.assertIn(
                    'La hora de término debe ser posterior a la hora de inicio.',
                    form.errors['hora_fin'],
                )

    def test_requires_both_times(self):
        form = self.form(hora_inicio='', hora_fin='')

        self.assertFalse(form.is_valid())
        self.assertTrue(form.errors['hora_inicio'])
        self.assertTrue(form.errors['hora_fin'])

    def test_rejects_a_start_time_that_already_passed_today(self):
        today = date(2026, 1, 5)
        now = datetime.combine(today, time(10, 0), tzinfo=timezone.get_current_timezone())
        form = self.form(
            fecha=today.isoformat(),
            fecha_fin_repeticion=(today + timedelta(days=7)).isoformat(),
            hora_inicio='09:00',
            hora_fin='10:30',
            dias_repeticion=['0'],
        )

        with patch('inicio.forms.timezone.localdate', return_value=today), patch(
            'inicio.forms.timezone.localtime',
            return_value=now,
        ):
            self.assertFalse(form.is_valid())

        self.assertIn(
            'La hora de inicio ya pasó para la clase de hoy (fuera del margen de 5 minutos).',
            form.errors['hora_inicio'],
        )


class RegistroEventoFormValidationTests(TestCase):
    def form(self, **data):
        defaults = {
            'tipo_evento': 'Taller',
            'nombre_evento': 'Evento de prueba',
            'pertenece_al_plantel': 'no',
            'nombre_ponente_externo': 'Ponente de prueba',
            'apellidos_ponente_externo': 'Externo',
            'fecha': (timezone.localdate() + timedelta(days=1)).isoformat(),
            'hora_inicio': '09:00',
            'hora_fin': '10:00',
        }
        defaults.update(data)
        return RegistroEventoForm(data=defaults)

    def test_rejects_an_event_date_in_the_past(self):
        form = self.form(fecha=(timezone.localdate() - timedelta(days=1)).isoformat())

        self.assertFalse(form.is_valid())
        self.assertIn('La fecha del evento no puede ser anterior a hoy.', form.errors['fecha'])

    def test_rejects_end_time_equal_to_or_before_start_time(self):
        for end_time in ('09:00', '08:59'):
            with self.subTest(end_time=end_time):
                form = self.form(hora_fin=end_time)

                self.assertFalse(form.is_valid())
                self.assertIn(
                    'La hora de término debe ser posterior a la hora de inicio.',
                    form.errors['hora_fin'],
                )

    def test_rejects_a_start_time_that_already_passed_today(self):
        today = date(2026, 1, 5)
        now = datetime.combine(today, time(10, 0), tzinfo=timezone.get_current_timezone())
        form = self.form(
            fecha=today.isoformat(),
            hora_inicio='09:00',
            hora_fin='10:30',
        )

        with patch('inicio.forms.timezone.localdate', return_value=today), patch(
            'inicio.forms.timezone.localtime',
            return_value=now,
        ):
            self.assertFalse(form.is_valid())

        self.assertIn(
            'La hora de inicio ya pasó para el evento (fuera del margen de 5 minutos).',
            form.errors['hora_inicio'],
        )

    def test_requires_date_and_both_times(self):
        form = self.form(fecha='', hora_inicio='', hora_fin='')

        self.assertFalse(form.is_valid())
        self.assertTrue(form.errors['fecha'])
        self.assertTrue(form.errors['hora_inicio'])
        self.assertTrue(form.errors['hora_fin'])

    def test_rejects_numbers_and_symbols_in_external_speaker_names(self):
        form = self.form(
            nombre_ponente_externo='Ana2',
            apellidos_ponente_externo='Pérez@',
        )

        self.assertFalse(form.is_valid())
        self.assertIn('nombre_ponente_externo', form.errors)
        self.assertIn('apellidos_ponente_externo', form.errors)

    def test_accepts_administrator_or_teacher_as_internal_speaker(self):
        for perfil, matricula in (('Administrativo', '201'), ('Docente', '202')):
            with self.subTest(perfil=perfil):
                persona = Persona.objects.create(
                    perfil=perfil,
                    matricula=matricula,
                    nombre='María',
                    apellidos='García',
                )
                form = self.form(
                    pertenece_al_plantel='si',
                    numero_cuenta_ponente=matricula,
                    persona_id=str(persona.pk),
                )

                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(form.cleaned_data['persona'], persona)

    def test_rejects_non_numeric_internal_speaker_account(self):
        form = self.form(
            pertenece_al_plantel='si',
            numero_cuenta_ponente='201-A',
            persona_id='1',
        )

        self.assertFalse(form.is_valid())
        self.assertIn(
            'El número de cuenta debe contener únicamente números.',
            form.errors['numero_cuenta_ponente'],
        )
        self.assertEqual(len(form.errors['numero_cuenta_ponente']), 1)

    def test_rejects_a_student_as_internal_speaker(self):
        Persona.objects.create(
            perfil='Alumno',
            matricula='203',
            nombre='Luis',
            apellidos='López',
        )
        form = self.form(
            pertenece_al_plantel='si',
            numero_cuenta_ponente='203',
            persona_id='1',
        )

        self.assertFalse(form.is_valid())
        self.assertIn(
            'No se encontró un administrador o docente con ese número de cuenta.',
            form.errors['numero_cuenta_ponente'],
        )

    def test_scheduling_forms_include_compact_classes_and_footer(self):
        response = self.client.get(reverse('sala_computo'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'sala-form-panel--schedule')
        self.assertContains(response, 'institutional-footer')
        self.assertContains(response, 'sala-schedule-form-active')


class RegistroUsuarioFormTests(TestCase):
    def test_form_hashes_password_before_saving_user(self):
        form = RegistroUsuarioForm(data={
            'username': 'nuevo_operador',
            'password': 'Prueba-segura-123',
            'rol': 'operador',
        })

        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()

        self.assertTrue(user.check_password('Prueba-segura-123'))
        self.assertNotEqual(user.password, 'Prueba-segura-123')
        self.assertEqual(user.rol, 'operador')


class HorarioNormalizacionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.carrera = Carrera.objects.create(nombre_carrera='Sistemas')
        cls.materia = Materia.objects.create(
            nombre_materia='Programación',
            carrera=cls.carrera,
        )
        cls.grupo = Grupo.objects.create(
            nombre_grupo='A',
            semestre=1,
            turno='Matutino',
            carrera=cls.carrera,
        )
        cls.persona = Persona.objects.create(
            perfil='Docente',
            matricula='001',
            nombre='Ana',
            apellidos='Prueba',
            carrera=cls.carrera,
        )

    def nueva_clase(self, **horarios):
        return Clase(
            materia=self.materia,
            grupo=self.grupo,
            docente=self.persona,
            fecha=timezone.localdate() + timedelta(days=1),
            hora_inicio=horarios.get('hora_inicio', time(9, 30)),
            hora_fin=horarios.get('hora_fin', time(10, 30)),
        )

    def test_model_save_normalizes_and_round_trips_class_times(self):
        clase = self.nueva_clase(
            hora_inicio=time(9, 30, 45, 123456),
            hora_fin=time(10, 30, 45, 654321),
        )
        clase.save()

        guardada = Clase.objects.get(pk=clase.pk)
        self.assertEqual(guardada.hora_inicio, time(9, 30))
        self.assertEqual(guardada.hora_fin, time(10, 30))

    def test_event_model_save_normalizes_both_schedule_fields(self):
        evento = EventoTallerConferencia(
            nombre_evento='Conferencia de prueba',
            fecha=timezone.localdate() + timedelta(days=1),
            hora_inicio=time(9, 30, 45, 123456),
            hora_fin=time(10, 30, 45, 654321),
            ponente_interno=self.persona,
        )
        evento.save()

        guardado = EventoTallerConferencia.objects.get(pk=evento.pk)
        self.assertEqual(guardado.hora_inicio, time(9, 30))
        self.assertEqual(guardado.hora_fin, time(10, 30))

    def test_bulk_create_bulk_update_and_queryset_update_normalize_times(self):
        primera = self.nueva_clase(
            hora_inicio=time(9, 30, 45, 123456),
            hora_fin=time(10, 30, 45, 654321),
        )
        Clase.objects.bulk_create([primera])
        primera.refresh_from_db()
        self.assertEqual(primera.hora_inicio, time(9, 30))
        self.assertEqual(primera.hora_fin, time(10, 30))

        primera.hora_inicio = time(11, 15, 59, 999999)
        primera.hora_fin = time(12, 15, 59, 999999)
        Clase.objects.bulk_update([primera], ['hora_inicio', 'hora_fin'])
        primera.refresh_from_db()
        self.assertEqual(primera.hora_inicio, time(11, 15))
        self.assertEqual(primera.hora_fin, time(12, 15))

        Clase.objects.filter(pk=primera.pk).update(
            hora_inicio=time(13, 45, 59, 123456),
            hora_fin=time(14, 45, 59, 654321),
        )
        primera.refresh_from_db()
        self.assertEqual(primera.hora_inicio, time(13, 45))
        self.assertEqual(primera.hora_fin, time(14, 45))

    def test_validation_compares_normalized_start_and_end(self):
        clase = self.nueva_clase(
            hora_inicio=time(9, 30, 45, 123456),
            hora_fin=time(9, 30, 30, 654321),
        )

        with self.assertRaises(ValidationError) as error:
            clase.save()

        self.assertIn('hora_fin', error.exception.message_dict)

    def test_empty_optional_values_are_left_unchanged(self):
        self.assertIsNone(normalizar_hora(None))
        self.assertEqual(normalizar_hora(''), '')

    def test_scheduling_forms_normalize_before_comparing(self):
        clase_form = RegistroClaseForm(data={
            'tipo_actividad': 'regular',
            'numero_cuenta_docente': self.persona.matricula,
            'docente_id': str(self.persona.pk),
            'carrera': str(self.carrera.pk),
            'materia': str(self.materia.pk),
            'grupo': str(self.grupo.pk),
            'fecha': (timezone.localdate() + timedelta(days=1)).isoformat(),
            'fecha_fin_repeticion': (timezone.localdate() + timedelta(days=7)).isoformat(),
            'hora_inicio': '09:30:45.123456',
            'hora_fin': '09:30:30.654321',
            'dias_repeticion': ['0'],
        }, catalogos={
            'carreras': [{'id': self.carrera.pk, 'nombre': self.carrera.nombre_carrera}],
            'materias': [{'id': self.materia.pk, 'nombre': self.materia.nombre_materia}],
            'grupos': [{'id': self.grupo.pk, 'nombre': str(self.grupo)}],
        })

        self.assertFalse(clase_form.is_valid())
        self.assertIn('hora_fin', clase_form.errors)

        evento_form = RegistroEventoForm(data={
            'tipo_evento': 'Conferencia',
            'nombre_evento': 'Conferencia de prueba',
            'pertenece_al_plantel': 'si',
            'numero_cuenta_ponente': self.persona.matricula,
            'persona_id': str(self.persona.pk),
            'fecha': (timezone.localdate() + timedelta(days=1)).isoformat(),
            'hora_inicio': '09:30:45.123456',
            'hora_fin': '10:30:15.654321',
        })
        self.assertTrue(evento_form.is_valid(), evento_form.errors)
        self.assertEqual(evento_form.cleaned_data['hora_inicio'], time(9, 30))
        self.assertEqual(evento_form.cleaned_data['hora_fin'], time(10, 30))

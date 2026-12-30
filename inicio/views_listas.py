"""Consulta, autorización y edición de listas de clases de Sala."""
import json
from datetime import timedelta

from django.contrib.auth import authenticate
from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .models import Clase, Persona
from .services.listas_clase import (
    alumnos_compatibles, carrera_clase, estado_lista, guardar_lista,
    incorporar_alumno_a_sesion,
    sesion_activa, sesion_finalizada, sesion_realizada,
)


def puede_operar_sala(user):
    return user.is_authenticated and user.is_active and (
        user.is_superuser or (
            getattr(user, 'rol', None) == 'operador'
            and getattr(user, 'mod_sala_computo', False)
        )
    )


def cuenta_institucional(valor):
    cuenta = str(valor or '').strip()
    if not cuenta or len(cuenta) > 20 or not cuenta.isascii() or not cuenta.isdigit():
        raise ValidationError('Ingresa un número de cuenta institucional válido.')
    return cuenta


def cuenta_docente_autorizacion(valor):
    cuenta = str(valor or '').strip()
    if len(cuenta) != 5 or not cuenta.isascii() or not cuenta.isdigit():
        raise ValidationError('El número de cuenta del docente debe tener exactamente 5 dígitos numéricos.')
    return cuenta


def obtener_clase(clase_id):
    return get_object_or_404(
        Clase.objects.select_related('materia', 'grupo', 'docente'), pk=clase_id,
    )


def autorizacion_vigente(request, clase=None):
    if request.user.is_authenticated and not request.user.is_superuser and request.user.rol == 'visualizador':
        return False
    ahora = timezone.now().timestamp()
    if (
        puede_operar_sala(request.user)
        and request.session.get('listas_sala_operador_id') == request.user.pk
        and request.session.get('listas_sala_autorizado_hasta', 0) > ahora
    ):
        return True
    if clase is None:
        return False
    permiso = request.session.get('listas_sala_docente', {})
    return (
        permiso.get('hasta', 0) > ahora
        and permiso.get('docente') == clase.docente_id
        and clase.docente.tiene_perfil('Docente')
        and (
            permiso.get('clase') == clase.pk
            or (clase.programacion_id and permiso.get('programacion') == str(clase.programacion_id))
        )
    )


def exigir_autorizacion(request, clase):
    if not autorizacion_vigente(request, clase):
        raise ValidationError('Confirma la cuenta del docente responsable o la autorización administrativa.', code='autorizacion_requerida')


def revocar_autorizacion(request):
    for nombre in ('listas_sala_operador_id', 'listas_sala_autorizado_hasta', 'listas_sala_docente'):
        request.session.pop(nombre, None)


def datos_alumno(alumno, *, privado=True):
    return {
        'id': alumno.pk, 'persona_id': alumno.pk,
        'matricula': (alumno.matricula or '') if privado else '',
        'nombre': f'{alumno.nombre} {alumno.apellidos}'.strip(),
        'grupo': str(alumno.grupo) if alumno.grupo_id else 'Sin grupo',
        'carrera': str(alumno.carrera) if alumno.carrera_id else 'Sin carrera',
    }


def datos_lista(clase, request):
    estado = estado_lista(clase)
    autorizada = autorizacion_vigente(request, clase)
    # La consulta de agenda muestra la cuenta al operador de Sala; otros usuarios
    # conservan la redacción existente hasta que tengan autorización de lista.
    puede_ver_cuentas = autorizada or puede_operar_sala(request.user)
    alumnos = [dict(datos_alumno(p, privado=puede_ver_cuentas), protegido=p.pk in estado['protegidos']) for p in estado['alumnos']]
    grupo = alumnos_compatibles(carrera_clase(clase)).filter(grupo_id=clase.grupo_id).order_by('apellidos', 'nombre', 'pk')
    return {
        'claseId': clase.pk, 'clase_id': clase.pk, 'alumnos': alumnos, 'incluidos': alumnos,
        'grupoOriginal': [datos_alumno(p, privado=puede_ver_cuentas) for p in grupo],
        'grupo_id': clase.grupo_id, 'carrera_id': carrera_clase(clase), 'grupo': str(clase.grupo), 'materia': str(clase.materia),
        'personalizada': estado['personalizada'], 'revision': estado['revision'],
        'puede_editar': (
            not clase.asistencias.exists()
            and clase.fecha == timezone.localdate()
        ) or (not sesion_finalizada(clase) and (sesion_activa(clase) or not sesion_realizada(clase))),
        'activa': sesion_activa(clase), 'recurrente': bool(clase.programacion_id),
        'autorizada': autorizada, 'autorizado': autorizada,
        'protegidos': sorted(estado['protegidos']),
    }


def error_lista(error):
    if isinstance(error, ValidationError):
        codigo = getattr(error, 'code', None)
        return JsonResponse({'error': '; '.join(error.messages), 'codigo': codigo}, status=403 if codigo == 'autorizacion_requerida' else 409 if codigo == 'conflicto' else 400)
    return JsonResponse({'error': 'No se pudo confirmar el guardado; se conserva el borrador.'}, status=409)


@require_GET
def lista_alumnos_view(request, clase_id):
    obtener_clase(clase_id)
    # Un único editor diseñado: conservar los enlaces antiguos sin otra pantalla.
    return redirect(reverse('agenda_programada_sala') + '?lista=' + str(clase_id))


@never_cache
@require_POST
def autorizar_lista_view(request, clase_id=None):
    try:
        if request.user.is_authenticated and not request.user.is_superuser and request.user.rol == 'visualizador':
            raise ValidationError('La cuenta de visualización sólo tiene permisos de consulta.', code='autorizacion_requerida')
        password = request.POST.get('password')
        if password is not None:
            usuario = authenticate(request, username=request.user.get_username(), password=password) if puede_operar_sala(request.user) else None
            if usuario is None or usuario.pk != request.user.pk or not puede_operar_sala(usuario):
                revocar_autorizacion(request)
                raise ValidationError('Verifica la contraseña del operador actual.')
            request.session['listas_sala_operador_id'] = request.user.pk
            request.session['listas_sala_autorizado_hasta'] = (timezone.now() + timedelta(minutes=10)).timestamp()
        else:
            clase = obtener_clase(clase_id or request.POST.get('clase_id'))
            cuenta = cuenta_docente_autorizacion(request.POST.get('cuenta'))
            if clase.docente.matricula != cuenta or not clase.docente.tiene_perfil('Docente'):
                raise ValidationError('La cuenta no corresponde al docente responsable de esta clase.')
            request.session['listas_sala_docente'] = {
                'clase': clase.pk, 'programacion': str(clase.programacion_id) if clase.programacion_id else None,
                'docente': clase.docente_id, 'hasta': (timezone.now() + timedelta(minutes=10)).timestamp(),
            }
        respuesta = {'autorizado': True}
        if clase_id or request.POST.get('clase_id'):
            respuesta.update(datos_lista(obtener_clase(clase_id or request.POST['clase_id']), request))
        return JsonResponse(respuesta)
    except (ValidationError, ValueError, TypeError) as error:
        return error_lista(error if isinstance(error, ValidationError) else ValidationError('Selecciona una clase válida.'))


@never_cache
@require_GET
def lista_datos_view(request, clase_id):
    try:
        return JsonResponse(datos_lista(obtener_clase(clase_id), request))
    except ValidationError as error:
        return error_lista(error)


def carrera_preparacion(request):
    """Confirmación por cuenta ya capturada en el formulario de preparación."""
    cuenta = cuenta_institucional(request.GET.get('cuenta_docente') or request.POST.get('numero_cuenta_docente'))
    if len(cuenta) != 5:
        raise ValidationError('El número de cuenta del docente debe tener exactamente 5 dígitos.')
    docente = Persona.objects.con_perfiles('Docente').filter(matricula=cuenta).first()
    if docente is None:
        raise ValidationError('Confirma un docente válido antes de preparar integrantes.')
    valor = request.GET.get('carrera') or request.POST.get('carrera')
    try:
        carrera = int(valor)
    except (TypeError, ValueError):
        raise ValidationError('Selecciona una carrera válida.')
    if docente.carrera_id and docente.carrera_id != carrera:
        raise ValidationError('La carrera no corresponde al docente seleccionado.')
    return carrera


@never_cache
@require_GET
def buscar_alumnos_view(request):
    try:
        clase_id = request.GET.get('clase_id')
        if clase_id:
            clase = obtener_clase(clase_id)
            carrera = carrera_clase(clase)
            privada = autorizacion_vigente(request, clase)
        else:
            carrera = carrera_preparacion(request)
            privada = True
        alumnos = alumnos_compatibles(carrera)
        cuenta = request.GET.get('cuenta')
        if cuenta is not None:
            cuenta = cuenta_institucional(cuenta)
            alumnos = alumnos.filter(matricula=cuenta)
        else:
            if not privada:
                raise ValidationError('Autoriza la edición para buscar por nombre.', code='autorizacion_requerida')
            consulta = request.GET.get('q', '').strip()
            if len(consulta) < 2:
                return JsonResponse({'alumnos': [], 'hay_mas': False})
            for termino in consulta.split():
                alumnos = alumnos.filter(Q(matricula__icontains=termino) | Q(nombre__icontains=termino) | Q(apellidos__icontains=termino))
        encontrados = list(alumnos.order_by('apellidos', 'nombre', 'pk')[:31])
        return JsonResponse({'alumnos': [datos_alumno(p, privado=privada or cuenta is not None) for p in encontrados[:30]], 'hay_mas': len(encontrados) > 30})
    except (ValidationError, ValueError, TypeError) as error:
        return error_lista(error if isinstance(error, ValidationError) else ValidationError('Los datos de búsqueda no son válidos.'))


@never_cache
@require_POST
def guardar_lista_view(request, clase_id):
    try:
        if request.POST.get('accion') == 'incorporarme':
            cuenta = cuenta_institucional(request.POST.get('cuenta'))
            alumno = incorporar_alumno_a_sesion(obtener_clase(clase_id), cuenta)
            return JsonResponse({
                'guardado': True,
                'confirmada': True,
                'alumno': datos_alumno(alumno),
            })
        with transaction.atomic():
            clase = obtener_clase(clase_id)
            operador_agenda = request.POST.get('operador_agenda') == '1' and puede_operar_sala(request.user)
            if not operador_agenda:
                exigir_autorizacion(request, clase)
            total = guardar_lista(
                clase, json.loads(request.POST.get('alumnos', '')),
                alcance=request.POST.get('alcance', 'sesion'), revision=request.POST.get('revision'),
                autorizar=lambda destino: operador_agenda or autorizacion_vigente(request, destino),
            )
            respuesta = datos_lista(obtener_clase(clase_id), request)
            respuesta.update(guardado=True, sesiones_actualizadas=total)
        return JsonResponse(respuesta)
    except (ValidationError, ValueError, TypeError) as error:
        return error_lista(error if isinstance(error, ValidationError) else ValidationError('Los integrantes enviados no son válidos.'))
    except (IntegrityError, OperationalError) as error:
        return error_lista(error)

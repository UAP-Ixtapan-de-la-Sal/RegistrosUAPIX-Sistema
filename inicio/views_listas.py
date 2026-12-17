"""Consulta y edición de integrantes de clases de Sala de Cómputo."""
import json
from functools import wraps
from datetime import timedelta

from django.contrib.auth import authenticate
from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .models import Clase, Persona
from .services.listas_clase import estado_lista, guardar_lista, sesion_realizada


def puede_operar_sala(user):
    return user.is_authenticated and (
        user.is_superuser or (
            getattr(user, 'rol', None) == 'operador'
            and getattr(user, 'mod_sala_computo', False)
        )
    )


def operador_sala(view):
    @wraps(view)
    @never_cache
    def protegida(request, *args, **kwargs):
        if not request.user.is_active or not puede_operar_sala(request.user):
            return JsonResponse({
                'error': 'Se requiere un operador activo autorizado para Sala.',
                'codigo': 'sin_permiso',
            }, status=403)
        return view(request, *args, **kwargs)
    return protegida


def autorizacion_vigente(request):
    return (
        request.session.get('listas_sala_operador_id') == request.user.pk
        and request.session.get('listas_sala_autorizado_hasta', 0)
        > timezone.now().timestamp()
    )


def revocar_autorizacion(request):
    request.session.pop('listas_sala_operador_id', None)
    request.session.pop('listas_sala_autorizado_hasta', None)


def edicion_lista_autorizada(view):
    @wraps(view)
    @operador_sala
    def protegida(request, *args, **kwargs):
        if not autorizacion_vigente(request):
            return JsonResponse({
                'error': 'Confirma la contraseña del operador para editar.',
                'codigo': 'autorizacion_requerida',
            }, status=403)
        return view(request, *args, **kwargs)
    return protegida


def obtener_clase(clase_id):
    return get_object_or_404(
        Clase.objects.select_related('materia', 'grupo', 'docente'),
        pk=clase_id,
    )


def datos_alumno(alumno):
    return {
        'id': alumno.pk,
        'matricula': alumno.matricula or '',
        'nombre': f'{alumno.nombre} {alumno.apellidos}'.strip(),
        'grupo': str(alumno.grupo) if alumno.grupo_id else 'Sin grupo',
        'carrera': str(alumno.carrera) if alumno.carrera_id else 'Sin carrera',
    }


def datos_lista(clase, request):
    estado = estado_lista(clase)
    return {
        'alumnos': [datos_alumno(alumno) for alumno in estado['alumnos']],
        'personalizada': estado['personalizada'],
        'revision': estado['revision'],
        'puede_editar': not sesion_realizada(clase),
        'recurrente': bool(clase.programacion_id),
        'autorizada': autorizacion_vigente(request),
    }


@operador_sala
@require_GET
def lista_alumnos_view(request, clase_id):
    clase = obtener_clase(clase_id)
    revocar_autorizacion(request)
    return render(request, 'inicio/Sala_Computo/lista_alumnos.html', {
        'sesion': clase,
    })


@operador_sala
@require_POST
def autorizar_lista_view(request):
    password = request.POST.get('password', '')
    usuario = authenticate(
        request, username=request.user.get_username(), password=password,
    ) if password else None
    if (
        usuario is None
        or usuario.pk != request.user.pk
        or not usuario.is_active
        or not puede_operar_sala(usuario)
    ):
        revocar_autorizacion(request)
        return JsonResponse({
            'error': 'Verifica la contraseña del operador actual.',
            'codigo': 'credenciales_invalidas',
        }, status=403)
    request.session['listas_sala_operador_id'] = request.user.pk
    request.session['listas_sala_autorizado_hasta'] = (
        timezone.now() + timedelta(minutes=10)
    ).timestamp()
    return JsonResponse({'autorizado': True})


@operador_sala
@require_GET
def lista_datos_view(request, clase_id):
    return JsonResponse(datos_lista(obtener_clase(clase_id), request))


@edicion_lista_autorizada
@require_GET
def buscar_alumnos_view(request):
    cuenta = request.GET.get('cuenta')
    if cuenta is not None:
        cuenta = cuenta.strip()
        if not cuenta or not cuenta.isascii() or not cuenta.isdigit():
            return JsonResponse({'error': 'Ingresa un número de cuenta válido.'}, status=400)
        alumnos = Persona.objects.con_perfiles('Alumno').select_related('grupo', 'carrera')
        return JsonResponse({
            'alumnos': [datos_alumno(alumno) for alumno in alumnos.filter(matricula=cuenta)],
            'hay_mas': False,
        })
    consulta = request.GET.get('q', '').strip()
    if len(consulta) < 2:
        return JsonResponse({'alumnos': [], 'hay_mas': False})
    alumnos = Persona.objects.con_perfiles('Alumno').select_related('grupo', 'carrera')
    for termino in consulta.split():
        alumnos = alumnos.filter(
            Q(matricula__icontains=termino)
            | Q(nombre__icontains=termino)
            | Q(apellidos__icontains=termino)
        )
    encontrados = list(alumnos.order_by('apellidos', 'nombre')[:31])
    return JsonResponse({
        'alumnos': [datos_alumno(alumno) for alumno in encontrados[:30]],
        'hay_mas': len(encontrados) > 30,
    })


@edicion_lista_autorizada
@require_POST
def guardar_lista_view(request, clase_id):
    try:
        with transaction.atomic():
            clase = obtener_clase(clase_id)
            total = guardar_lista(
                clase,
                json.loads(request.POST.get('alumnos', '')),
                alcance=request.POST.get('alcance', 'sesion'),
                revision=request.POST.get('revision'),
            )
            clase.refresh_from_db()
            respuesta = datos_lista(clase, request)
            respuesta.update(guardado=True, sesiones_actualizadas=total)
        return JsonResponse(respuesta)
    except (ValidationError, ValueError, TypeError) as error:
        mensaje = (
            '; '.join(error.messages)
            if isinstance(error, ValidationError)
            else 'Los datos enviados no son válidos.'
        )
        return JsonResponse({'error': mensaje}, status=400)
    except (IntegrityError, OperationalError):
        return JsonResponse({
            'error': 'No se pudo confirmar el guardado. Recarga y comprueba la lista.',
        }, status=409)

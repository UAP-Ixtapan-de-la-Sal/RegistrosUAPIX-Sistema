"""Listas de sesiones y reglas de herencia, sin reasignar datos académicos."""
from hashlib import sha256

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from inicio.models import (
    Asistencia, Clase, ListaPersonalizadaClase, Persona, ProgramacionClase,
    Registro, ReglaListaProgramacion,
)


def carrera_clase(clase):
    carrera = clase.materia.carrera_id
    if not carrera or carrera != clase.grupo.carrera_id:
        raise ValidationError('No se puede comprobar una carrera compatible para esta clase.')
    return carrera


def alumnos_compatibles(carrera_id):
    if not carrera_id:
        raise ValidationError('Selecciona una carrera válida antes de consultar alumnos.')
    return Persona.objects.con_perfiles('Alumno').filter(
        Q(grupo__isnull=True) | Q(grupo__carrera_id=carrera_id),
        carrera_id=carrera_id,
    ).select_related('grupo', 'carrera')


def alumnos_clase(clase):
    """Una lista existente nunca se sustituye silenciosamente por el grupo."""
    alumnos = Persona.objects.con_perfiles('Alumno')
    if ListaPersonalizadaClase.objects.filter(clase_id=clase.pk).exists():
        alumnos = alumnos.filter(listas_personalizadas_clase__clase_id=clase.pk)
    else:
        alumnos = alumnos.filter(grupo_id=clase.grupo_id)
    return alumnos.order_by('apellidos', 'nombre', 'pk')


def sesion_activa(clase, ahora=None):
    ahora = ahora or timezone.localtime()
    return clase.fecha == ahora.date() and clase.hora_inicio <= ahora.time() < clase.hora_fin


def sesion_finalizada(clase, ahora=None):
    ahora = ahora or timezone.localtime()
    return clase.fecha < ahora.date() or (
        clase.fecha == ahora.date() and ahora.time() >= clase.hora_fin
    )


def sesion_realizada(clase):
    """Protección histórica y de propagación; no impide la edición activa controlada."""
    return (
        sesion_finalizada(clase)
        or Registro.objects.filter(clase=clase).exists()
        or Asistencia.objects.filter(clase=clase).exists()
    )


def alumnos_protegidos(clase):
    return set(Asistencia.objects.filter(clase=clase).values_list('alumno_id', flat=True)) | set(
        Registro.objects.filter(clase=clase, persona_id__isnull=False).values_list('persona_id', flat=True)
    )


def estado_lista(clase):
    lista = ListaPersonalizadaClase.objects.filter(clase=clase).first()
    alumnos = list(alumnos_clase(clase).select_related('grupo', 'carrera'))
    protegidos = alumnos_protegidos(clase)
    firma = (
        str(clase.programacion_id), clase.fecha.isoformat(), str(clase.hora_inicio),
        str(clase.hora_fin), clase.grupo_id, carrera_clase(clase),
        lista.actualizada.isoformat() if lista else None,
        tuple(alumno.pk for alumno in alumnos), tuple(sorted(protegidos)),
    )
    return {
        'alumnos': alumnos, 'personalizada': lista is not None,
        'revision': sha256(repr(firma).encode()).hexdigest(), 'protegidos': protegidos,
    }


def bloquear_sesion(clase):
    programacion_id = clase.programacion_id
    if programacion_id:
        ProgramacionClase.objects.select_for_update().filter(pk=programacion_id).first()
    actual = Clase.objects.select_for_update().select_related('materia', 'grupo', 'docente').filter(pk=clase.pk).first()
    if actual is None or actual.programacion_id != programacion_id:
        raise ValidationError('La sesión cambió. Recarga antes de guardar.')
    return actual


def validar_integrantes(ids, *, clase=None, carrera_id=None):
    if not isinstance(ids, list) or any(type(pk) is not int or pk <= 0 for pk in ids):
        raise ValidationError('Envía identificadores de alumnos válidos.')
    if not ids:
        raise ValidationError('Agrega al menos un alumno con perfil Alumno para guardar la lista.')
    if len(ids) != len(set(ids)):
        raise ValidationError('La lista contiene alumnos duplicados.')
    carrera = carrera_clase(clase) if clase is not None else carrera_id
    alumnos = {p.pk: p for p in alumnos_compatibles(carrera).filter(pk__in=ids)}
    if len(alumnos) != len(ids):
        raise ValidationError('Todos los integrantes deben tener perfil Alumno y una carrera compatible comprobable.')
    return alumnos


def escribir_lista(clase, ids):
    lista, _ = ListaPersonalizadaClase.objects.get_or_create(clase=clase)
    lista.alumnos.set(ids)
    lista.save(update_fields=['actualizada'])
    # Sólo una preparación explícita incorpora sesiones al cierre nuevo.
    Clase.objects.filter(pk=clase.pk).update(cierre_asistencia_habilitado=True)
    return lista


def guardar_listas_iniciales(clases, ids):
    """El creador mantiene la transacción que inserta las sesiones nuevas."""
    if not clases:
        raise ValidationError('Selecciona al menos una fecha para la clase.')
    for clase in clases:
        validar_integrantes(ids, clase=clase)
        if ListaPersonalizadaClase.objects.filter(clase=clase).exists() or alumnos_protegidos(clase):
            raise ValidationError('La preparación inicial no puede sobrescribir una sesión existente.')
    programacion = clases[0].programacion_id
    if programacion:
        if any(clase.programacion_id != programacion for clase in clases):
            raise ValidationError('Las fechas no pertenecen a la misma programación.')
        regla = ReglaListaProgramacion.objects.create(
            programacion_id=programacion, vigente_desde=min(clase.fecha for clase in clases),
        )
        regla.alumnos.set(ids)
    for clase in clases:
        escribir_lista(clase, ids)


@transaction.atomic
def guardar_lista(clase, ids, alcance='sesion', revision=None, autorizar=None):
    clase = bloquear_sesion(clase)
    if autorizar is not None and not autorizar(clase):
        raise ValidationError('Confirma la autorización de esta sesión.', code='autorizacion_requerida')
    activa = sesion_activa(clase)
    if sesion_finalizada(clase) or (sesion_realizada(clase) and not activa):
        raise ValidationError('Esta sesión está finalizada o protegida; su lista se conserva.')
    if revision != estado_lista(clase)['revision']:
        raise ValidationError('La lista o sus entradas cambiaron. Recarga antes de guardar.')
    if alcance not in ('sesion', 'siguientes'):
        raise ValidationError('Selecciona un alcance válido.')
    if activa and alcance != 'sesion':
        raise ValidationError('Durante una clase activa los cambios afectan sólo a esta sesión.')
    validar_integrantes(ids, clase=clase)
    if alumnos_protegidos(clase) - set(ids):
        raise ValidationError('No puedes retirar a un alumno que ya tiene una entrada o asistencia.')
    sesiones = [clase]
    if alcance == 'siguientes':
        if not clase.programacion_id:
            raise ValidationError('Esta clase no tiene una programación identificada.')
        sesiones = list(Clase.objects.select_for_update().filter(
            programacion_id=clase.programacion_id, fecha__gte=clase.fecha,
        ).select_related('materia', 'grupo').order_by('fecha', 'pk'))
        sesiones = [destino for destino in sesiones if not sesion_realizada(destino)]
        for destino in sesiones:
            if autorizar is not None and not autorizar(destino):
                raise ValidationError('No estás autorizado para todas las sesiones alcanzadas.', code='autorizacion_requerida')
            validar_integrantes(ids, clase=destino)
        ReglaListaProgramacion.objects.filter(
            programacion_id=clase.programacion_id, vigente_desde__gte=clase.fecha,
        ).delete()
        regla = ReglaListaProgramacion.objects.create(
            programacion_id=clase.programacion_id, vigente_desde=clase.fecha,
        )
        regla.alumnos.set(ids)
    for destino in sesiones:
        escribir_lista(destino, ids)
    return len(sesiones)


@transaction.atomic
def incorporar_alumno_a_sesion(clase, cuenta):
    """Incorpora la cuenta que se identificó a sí misma, sólo a esta sesión activa."""
    clase = bloquear_sesion(clase)
    if not sesion_activa(clase):
        raise ValidationError('La clase no está activa; no se puede modificar la lista.', code='conflicto')
    if len(cuenta) != 7 or not cuenta.isascii() or not cuenta.isdigit():
        raise ValidationError('El número de cuenta del alumno debe tener exactamente 7 dígitos.')

    carrera = carrera_clase(clase)
    alumno = alumnos_compatibles(carrera).filter(matricula=cuenta).first()
    if alumno is None:
        raise ValidationError('No se encontró un alumno de la misma carrera para esta cuenta.')

    ids_actuales = [persona.pk for persona in alumnos_clase(clase)]
    if alumno.pk in ids_actuales:
        raise ValidationError('El alumno ya está incorporado a la lista.', code='conflicto')

    # La relación es específica de esta clase; no se cambia el grupo académico,
    # ni se crean registros de asistencia o asignaciones de equipo.
    lista, _ = ListaPersonalizadaClase.objects.get_or_create(clase=clase)
    lista.alumnos.add(*ids_actuales, alumno)
    lista.save(update_fields=['actualizada'])
    return alumno


@transaction.atomic
def heredar_lista_programacion(clase):
    clase = bloquear_sesion(clase)
    if not clase.programacion_id or sesion_realizada(clase) or ListaPersonalizadaClase.objects.filter(clase=clase).exists():
        return
    regla = ReglaListaProgramacion.objects.filter(
        programacion_id=clase.programacion_id, vigente_desde__lte=clase.fecha,
    ).order_by('-vigente_desde').first()
    if regla is not None:
        ids = list(alumnos_compatibles(carrera_clase(clase)).filter(
            reglas_lista_programacion=regla,
        ).values_list('pk', flat=True))
        validar_integrantes(ids, clase=clase)
        escribir_lista(clase, ids)
    else:
        # Nueva fecha de una programación anterior sin regla: congelar su grupo inicial.
        ids = list(alumnos_compatibles(carrera_clase(clase)).filter(
            grupo_id=clase.grupo_id,
        ).values_list('pk', flat=True))
        validar_integrantes(ids, clase=clase)
        escribir_lista(clase, ids)

"""Consulta de participantes de clases para el registro de Sala."""

from hashlib import sha256

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from inicio.models import (
    Asistencia, Clase, ListaPersonalizadaClase, Persona,
    ProgramacionClase, Registro, ReglaListaProgramacion,
)


def alumnos_clase(clase):
    """Usa la lista guardada sin sustituirla; sin lista, usa el grupo."""
    alumnos = Persona.objects.con_perfiles('Alumno')
    if ListaPersonalizadaClase.objects.filter(clase_id=clase.pk).exists():
        alumnos = alumnos.filter(listas_personalizadas_clase__clase_id=clase.pk)
    else:
        alumnos = alumnos.filter(grupo_id=clase.grupo_id)
    return alumnos.order_by('apellidos', 'nombre')


def sesion_realizada(clase):
    ahora = timezone.localtime()
    return (
        clase.fecha < ahora.date()
        or (clase.fecha == ahora.date() and clase.hora_fin < ahora.time())
        or Registro.objects.filter(clase=clase).exists()
        or Asistencia.objects.filter(clase=clase).exists()
    )


def estado_lista(clase):
    lista = ListaPersonalizadaClase.objects.filter(clase=clase).first()
    alumnos = list(alumnos_clase(clase).select_related('grupo', 'carrera'))
    firma = (
        str(clase.programacion_id),
        clase.fecha.isoformat(),
        str(clase.hora_inicio),
        str(clase.hora_fin),
        clase.grupo_id,
        lista.actualizada.isoformat() if lista else None,
        tuple(alumno.pk for alumno in alumnos),
    )
    return {
        'alumnos': alumnos,
        'personalizada': lista is not None,
        'revision': sha256(repr(firma).encode()).hexdigest(),
    }


def bloquear_sesion(clase):
    programacion_id = clase.programacion_id
    if programacion_id:
        ProgramacionClase.objects.select_for_update().filter(
            pk=programacion_id,
        ).first()
    actual = Clase.objects.select_for_update().filter(pk=clase.pk).first()
    if actual is None or actual.programacion_id != programacion_id:
        raise ValidationError('La sesión cambió. Recarga antes de guardar.')
    return actual


def escribir_lista(clase, ids):
    lista, _ = ListaPersonalizadaClase.objects.get_or_create(clase=clase)
    lista.alumnos.set(ids)
    lista.save(update_fields=['actualizada'])
    return lista


def validar_integrantes(ids):
    """Valida la composición antes de escribir listas o crear una clase manual."""
    if not isinstance(ids, list) or any(
        type(pk) is not int or pk <= 0 for pk in ids
    ):
        raise ValidationError('Envía identificadores de alumnos válidos.')
    if not ids:
        raise ValidationError(
            'Agrega al menos un alumno con perfil Alumno para guardar la lista.'
        )
    if len(ids) != len(set(ids)):
        raise ValidationError('La lista contiene alumnos duplicados.')
    alumnos = {
        alumno.pk: alumno
        for alumno in Persona.objects.con_perfiles('Alumno').filter(pk__in=ids)
    }
    if len(alumnos) != len(ids):
        raise ValidationError('Solo se permiten personas con perfil Alumno.')
    return alumnos


@transaction.atomic
def guardar_lista(clase, ids, alcance='sesion', revision=None):
    clase = bloquear_sesion(clase)
    if sesion_realizada(clase):
        raise ValidationError(
            'Esta sesión ya terminó o tiene registros; su lista se conserva.'
        )
    if revision != estado_lista(clase)['revision']:
        raise ValidationError('La lista cambió. Recarga antes de guardar.')
    if alcance not in ('sesion', 'siguientes'):
        raise ValidationError('Selecciona un alcance válido.')
    validar_integrantes(ids)

    sesiones = [clase]
    if alcance == 'siguientes':
        if not clase.programacion_id:
            raise ValidationError(
                'Esta clase no tiene una programación identificada.'
            )
        sesiones = list(Clase.objects.select_for_update().filter(
            programacion_id=clase.programacion_id,
            fecha__gte=clase.fecha,
        ).order_by('fecha', 'pk'))

        ReglaListaProgramacion.objects.filter(
            programacion_id=clase.programacion_id,
            vigente_desde__gte=clase.fecha,
        ).delete()
        regla = ReglaListaProgramacion.objects.create(
            programacion_id=clase.programacion_id,
            vigente_desde=clase.fecha,
        )
        regla.alumnos.set(ids)

    total = 0
    for destino in sesiones:
        if not sesion_realizada(destino):
            escribir_lista(destino, ids)
            total += 1
    return total


@transaction.atomic
def heredar_lista_programacion(clase):
    clase = bloquear_sesion(clase)
    if (
        not clase.programacion_id
        or sesion_realizada(clase)
        or ListaPersonalizadaClase.objects.filter(clase=clase).exists()
    ):
        return

    regla = ReglaListaProgramacion.objects.filter(
        programacion_id=clase.programacion_id,
        vigente_desde__lte=clase.fecha,
    ).order_by('-vigente_desde').first()
    if regla is not None:
        ids = list(Persona.objects.con_perfiles('Alumno').filter(
            reglas_lista_programacion=regla,
        ).values_list('pk', flat=True))
        if not ids:
            raise ValidationError(
                'No se puede heredar la lista: la regla vigente no contiene '
                'alumnos con perfil Alumno. Revisa los integrantes de la programación.'
            )
        escribir_lista(clase, ids)

"""Finalización idempotente de listas preparadas con el registro individual."""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from inicio.models import Asistencia, Registro
from .listas_clase import (
    alumnos_clase, bloquear_sesion, sesion_finalizada, validar_integrantes,
)


@transaction.atomic
def finalizar_asistencias(clase, ahora=None):
    ahora = ahora or timezone.localtime()
    clase = bloquear_sesion(clase)
    if not clase.cierre_asistencia_habilitado or not sesion_finalizada(clase, ahora):
        return 0
    if not hasattr(clase, 'lista_personalizada'):
        raise ValidationError('No se cierra una clase del flujo nuevo sin lista definitiva.')
    ids = list(alumnos_clase(clase).values_list('pk', flat=True))
    validar_integrantes(ids, clase=clase)
    registrados = set(Asistencia.objects.filter(clase=clase).values_list('alumno_id', flat=True))
    registrados.update(Registro.objects.filter(clase=clase).values_list('persona_id', flat=True))
    total = 0
    for alumno_id in ids:
        if alumno_id not in registrados:
            asistencia = Asistencia(clase=clase, alumno_id=alumno_id, estado='Falta')
            asistencia.save(force_insert=True, permitir_alumno_adicional_sala=True)
            total += 1
    return total

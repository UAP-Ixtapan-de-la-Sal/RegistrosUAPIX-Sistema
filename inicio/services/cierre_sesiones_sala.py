"""Cierre persistente e idempotente de entradas vencidas de Sala de Cómputo."""
from datetime import datetime, time as time_type

from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from simple_history.utils import bulk_update_with_history

from inicio.models import Clase, Equipo, EventoTallerConferencia, Registro


ACTIVIDADES = (
    ('Clase', 'clase', Clase),
    ('Evento', 'evento', EventoTallerConferencia),
)


@transaction.atomic
def _cerrar_sesion(sesiones, tipo, campo_actividad, modelo, candidato, ahora):
    registro_id, equipo_id, actividad_id = candidato
    actividad = modelo.objects.select_for_update().filter(pk=actividad_id).first()
    if actividad is None or datetime.combine(actividad.fecha, actividad.hora_fin) > ahora:
        return 0

    equipo = None
    if equipo_id is not None:
        equipo = Equipo.objects.select_for_update().filter(pk=equipo_id).first()

    registro = sesiones.select_for_update().filter(
        pk=registro_id,
        tipo_registro=tipo,
        fecha=actividad.fecha,
        hora_entrada__lt=actividad.hora_fin,
        equipo_id=equipo_id,
        **{campo_actividad: actividad_id},
    ).first()
    if registro is None:
        return 0

    registro.hora_salida = actividad.hora_fin
    cerradas = bulk_update_with_history(
        [registro], Registro, ['hora_salida'],
        default_change_reason='Cierre automático de Sala de Cómputo',
    )

    if equipo and equipo.lugar == 'Sala' and equipo.estado == 'Ocupado':
        quedan_sesiones_activas = Registro.objects.filter(
            equipo_id=equipo.pk,
            fecha=timezone.localdate(),
            hora_salida__isnull=True,
        ).exists()
        if not quedan_sesiones_activas:
            equipo.estado = 'Disponible'
            equipo.save(update_fields=['estado'])

    return cerradas


@transaction.atomic
def _cerrar_visita_anterior(sesiones, candidato):
    registro_id, equipo_id, fecha = candidato
    equipo = None
    if equipo_id is not None:
        equipo = Equipo.objects.select_for_update().filter(pk=equipo_id).first()

    registro = sesiones.select_for_update().filter(
        pk=registro_id,
        modulo='Sala_Computo',
        tipo_registro='Visita',
        fecha=fecha,
        hora_salida__isnull=True,
        equipo_id=equipo_id,
    ).first()
    if registro is None:
        return 0

    registro.hora_salida = time_type.max
    cerradas = bulk_update_with_history(
        [registro], Registro, ['hora_salida'],
        default_change_reason='Cierre automático de visita al terminar el día',
    )

    if equipo and equipo.estado == 'Ocupado':
        quedan_sesiones_activas = Registro.objects.filter(
            equipo_id=equipo.pk,
            hora_salida__isnull=True,
        ).exists()
        if not quedan_sesiones_activas:
            equipo.estado = 'Disponible'
            equipo.save(update_fields=['estado'])

    return cerradas


def cerrar_sesiones_vencidas(ahora=None):
    """Guarda el cierre de sesiones cuyo horario ya terminó.

    Se puede llamar desde la vista al iniciar el uso local o desde el comando
    periódico. Clases y eventos del día se cierran a su hora programada; todas
    las entradas que quedaron abiertas al pasar de fecha cierran a las 23:59:59.
    """
    ahora = (ahora or timezone.localtime()).replace(tzinfo=None)
    sesiones = Registro.objects.filter(
        modulo='Sala_Computo',
        hora_salida__isnull=True,
        fecha__lte=ahora.date(),
    )
    total = 0
    for tipo, relacion, modelo in ACTIVIDADES:
        campo_actividad = f'{relacion}_id'
        candidatos = list(sesiones.filter(
            Q(fecha__lt=ahora.date()) | Q(**{f'{relacion}__hora_fin__lte': ahora.time()}),
            tipo_registro=tipo,
            **{
                f'{relacion}__fecha': F('fecha'),
                f'{relacion}__hora_fin__gt': F('hora_entrada'),
            },
        ).order_by('pk').values_list('pk', 'equipo_id', campo_actividad))
        for candidato in candidatos:
            total += _cerrar_sesion(sesiones, tipo, campo_actividad, modelo, candidato, ahora)

    visitas_vencidas = list(sesiones.filter(
        tipo_registro='Visita',
        fecha__lt=ahora.date(),
    ).order_by('pk').values_list('pk', 'equipo_id', 'fecha'))
    for candidato in visitas_vencidas:
        total += _cerrar_visita_anterior(sesiones, candidato)
    return total

from datetime import datetime

from django.core.management.base import BaseCommand
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from simple_history.utils import bulk_update_with_history

from inicio.models import Clase, Equipo, EventoTallerConferencia, Registro
from inicio.services.asistencias_clase import finalizar_asistencias


ACTIVIDADES = (
    ('Clase', 'clase', Clase),
    ('Evento', 'evento', EventoTallerConferencia),
)


@transaction.atomic
def _cerrar_sesion(sesiones, tipo, campo_actividad, modelo, candidato, ahora):
    registro_id, equipo_id, actividad_id = candidato
    # Las entradas también bloquean primero la actividad y luego el equipo.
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
    # Registrar el cambio sin liberar incondicionalmente el equipo en Registro.save().
    cerradas = bulk_update_with_history(
        [registro],
        Registro,
        ['hora_salida'],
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


class Command(BaseCommand):
    help = 'Cierra las sesiones de clases y eventos de Sala de Cómputo al vencer su horario.'

    def handle(self, *args, **options):
        ahora = timezone.localtime().replace(tzinfo=None)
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

        self.stdout.write(self.style.SUCCESS(f'Se cerraron {total} sesiones de Sala de Cómputo.'))
        faltas = 0
        clases = Clase.objects.filter(cierre_asistencia_habilitado=True).filter(
            Q(fecha__lt=ahora.date()) | Q(fecha=ahora.date(), hora_fin__lte=ahora.time()),
        ).order_by('fecha', 'pk')
        # Incluye clases sin ninguna entrada; no incorpora clases históricas no preparadas.
        for clase in clases.iterator():
            try:
                faltas += finalizar_asistencias(clase)
            except ValidationError as error:
                self.stderr.write(f'Clase {clase.pk}: ' + '; '.join(error.messages))
        self.stdout.write(self.style.SUCCESS(f'Se generaron {faltas} faltas pendientes de clases preparadas.'))

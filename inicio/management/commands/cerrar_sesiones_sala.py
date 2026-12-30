from django.core.management.base import BaseCommand
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from inicio.models import Clase
from inicio.services.asistencias_clase import finalizar_asistencias
from inicio.services.cierre_sesiones_sala import cerrar_sesiones_vencidas


class Command(BaseCommand):
    help = 'Cierra las visitas al terminar el día y las clases o eventos al vencer su horario.'

    def handle(self, *args, **options):
        ahora = timezone.localtime().replace(tzinfo=None)
        total = cerrar_sesiones_vencidas(ahora)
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

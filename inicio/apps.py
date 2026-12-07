from django.apps import AppConfig
from django.core.management.base import CommandError
from django.db import connections
from django.db.models.signals import pre_migrate
from inicio.migration_preparation import legacy_preparation_enabled


MIGRACION_PROGRAMACION_UUID = '0013_programacionclase_and_more'


def preparar_programacion_legacy_antes_de_migrar(sender, using, plan, **kwargs):
    """Preserve the integer schedule table before migration 0013 creates its UUID table."""
    if not legacy_preparation_enabled.get():
        return
    if sender.label != 'inicio':
        return
    if not any(
        migration.app_label == 'inicio'
        and migration.name == MIGRACION_PROGRAMACION_UUID
        and not backwards
        for migration, backwards in plan
    ):
        return

    connection = connections[using]
    tablas = set(connection.introspection.table_names())
    if 'inicio_clase' not in tablas:
        # Fresh installations have no legacy class table to inspect.
        return
    if connection.vendor != 'mysql':
        if 'inicio_programacionclase' in tablas:
            raise CommandError(
                'El esquema legado de programaciones requiere MariaDB/MySQL antes de aplicar 0013.'
            )
        return

    from inicio.management.commands.preparar_migracion_programaciones import Command

    command = Command()
    command.alias = using
    command.connection = connection
    estado = command.inspeccionar()
    if estado['modo'] != 'legacy':
        return

    command.preparar(estado)
    final = command.inspeccionar()
    if (
        final['modo'] != 'preparada'
        or final['programaciones'] != estado['programaciones']
        or final['sesiones'] != estado['sesiones']
    ):
        raise CommandError(
            'No se pudo verificar la preservación de la programación heredada; se detuvo migrate.'
        )


class InicioConfig(AppConfig):
    name = 'inicio'

    def ready(self):
        pre_migrate.connect(
            preparar_programacion_legacy_antes_de_migrar,
            sender=self,
            dispatch_uid='inicio.prepare_legacy_programacion_before_0013',
        )

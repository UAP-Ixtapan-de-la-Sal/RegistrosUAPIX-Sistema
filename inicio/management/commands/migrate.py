"""Run Django's migration command with a bounded legacy-schema preparation context."""

from django.core.management.commands.migrate import Command as DjangoMigrateCommand

from inicio.migration_preparation import legacy_preparation_enabled


class Command(DjangoMigrateCommand):
    def handle(self, *args, **options):
        enabled = not any(
            options.get(option, False)
            for option in ('fake', 'plan', 'check_unapplied', 'prune')
        )
        token = legacy_preparation_enabled.set(enabled)
        try:
            return super().handle(*args, **options)
        finally:
            legacy_preparation_enabled.reset(token)

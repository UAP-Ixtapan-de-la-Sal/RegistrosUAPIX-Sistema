from django.db import migrations


def impedir_eliminacion_con_datos(apps, schema_editor):
    ResultadoUsoEquipoClase = apps.get_model('inicio', 'ResultadoUsoEquipoClase')
    alias = schema_editor.connection.alias
    if ResultadoUsoEquipoClase.objects.using(alias).exists():
        raise RuntimeError(
            'No se puede eliminar ResultadoUsoEquipoClase: la tabla contiene registros.'
        )


class Migration(migrations.Migration):

    dependencies = [
        ('inicio', '0015_alter_resultadousoequipoclase_registro'),
    ]

    operations = [
        migrations.RunPython(impedir_eliminacion_con_datos, migrations.RunPython.noop),
        migrations.DeleteModel(name='ResultadoUsoEquipoClase'),
    ]

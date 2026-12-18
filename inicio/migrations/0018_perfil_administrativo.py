from django.db import migrations, models


PERFILES = [('Administrativo', 'Administrativo'), ('Docente', 'Docente'), ('Alumno', 'Alumno')]


def comprobar_colisiones(apps, schema_editor):
    perfil = apps.get_model('inicio', 'PersonaPerfil')
    alias = schema_editor.connection.alias
    anteriores = perfil.objects.using(alias).filter(perfil='Administrador').values('persona_id')
    if perfil.objects.using(alias).filter(perfil='Administrativo', persona_id__in=anteriores).exists():
        raise RuntimeError('Hay perfiles institucionales duplicados tras el cambio de nomenclatura; no se eliminarán identificadores.')


def convertir(apps, schema_editor, anterior, nuevo):
    alias = schema_editor.connection.alias
    persona = apps.get_model('inicio', 'Persona')
    perfil = apps.get_model('inicio', 'PersonaPerfil')
    historico = apps.get_model('inicio', 'HistoricalPersonaPerfil')
    persona.objects.using(alias).filter(perfil=anterior).update(perfil=nuevo)
    perfil.objects.using(alias).filter(perfil=anterior).update(perfil=nuevo)
    historico.objects.using(alias).filter(perfil=anterior).update(perfil=nuevo)
    for pk in persona.objects.using(alias).filter(perfil=nuevo).values_list('pk', flat=True).iterator():
        perfil.objects.using(alias).get_or_create(persona_id=pk, perfil=nuevo)


def adelante(apps, schema_editor):
    convertir(apps, schema_editor, 'Administrador', 'Administrativo')


def atras(apps, schema_editor):
    convertir(apps, schema_editor, 'Administrativo', 'Administrador')


class Migration(migrations.Migration):
    dependencies = [('inicio', '0017_reglalistaprogramacion')]
    operations = [
        migrations.RunPython(comprobar_colisiones, migrations.RunPython.noop),
        migrations.RemoveConstraint(model_name='personaperfil', name='inicio_persona_perfil_valido'),
        migrations.RunPython(adelante, atras, atomic=True),
        migrations.AlterField(model_name='persona', name='perfil', field=models.CharField(max_length=50, choices=PERFILES)),
        migrations.AlterField(model_name='personaperfil', name='perfil', field=models.CharField(max_length=50, choices=PERFILES)),
        migrations.AlterField(model_name='historicalpersonaperfil', name='perfil', field=models.CharField(max_length=50, choices=PERFILES)),
        migrations.AddConstraint(model_name='personaperfil', constraint=models.CheckConstraint(
            condition=models.Q(perfil__in=[p for p, _ in PERFILES]), name='inicio_persona_perfil_valido',
        )),
    ]

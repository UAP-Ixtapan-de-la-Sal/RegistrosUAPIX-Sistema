import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('inicio', '0016_eliminar_resultadousoequipoclase'),
    ]

    operations = [
        migrations.CreateModel(
            name='ReglaListaProgramacion',
            fields=[
                ('id', models.BigAutoField(
                    auto_created=True, primary_key=True,
                    serialize=False, verbose_name='ID',
                )),
                ('vigente_desde', models.DateField()),
                ('programacion', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='reglas_lista',
                    to='inicio.programacionclase',
                )),
                ('alumnos', models.ManyToManyField(
                    blank=True,
                    related_name='reglas_lista_programacion',
                    to='inicio.persona',
                )),
            ],
            options={
                'constraints': [
                    models.UniqueConstraint(
                        fields=('programacion', 'vigente_desde'),
                        name='inicio_regla_lista_fecha_unica',
                    ),
                ],
            },
        ),
    ]

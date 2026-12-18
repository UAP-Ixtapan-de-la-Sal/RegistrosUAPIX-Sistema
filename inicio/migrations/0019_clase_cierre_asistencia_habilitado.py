from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('inicio', '0018_perfil_administrativo')]
    operations = [
        migrations.AddField(
            model_name='clase', name='cierre_asistencia_habilitado',
            field=models.BooleanField(default=False, editable=False),
        ),
        migrations.AddField(
            model_name='clase', name='origen_manual',
            field=models.BooleanField(default=False, editable=False),
        ),
    ]

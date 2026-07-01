from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('deliveries', '0001_initial')]
    operations = [
        migrations.AddField(model_name='delivery', name='confirmation_attempts', field=models.PositiveSmallIntegerField(default=0)),
        migrations.AddField(model_name='delivery', name='confirmation_sent_at', field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='delivery', name='last_confirmation_attempt_at', field=models.DateTimeField(blank=True, null=True)),
    ]

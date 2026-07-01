from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('commerce', '0006_paymentpushrequest_notification_token_and_more')]

    operations = [
        migrations.AlterField(
            model_name='paymentpushrequest',
            name='provider',
            field=models.CharField(
                choices=[
                    ('MVOLA', 'MVola'),
                    ('ORANGE_MONEY', 'Orange Money'),
                    ('AIRTEL_MONEY', 'Airtel Money'),
                    ('PAPI_LINK', 'Lien de paiement Papi'),
                ],
                max_length=30,
            ),
        ),
    ]

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('commerce', '0007_alter_paymentpushrequest_provider'),
    ]

    operations = [
        migrations.AlterField(
            model_name='order',
            name='status',
            field=models.CharField(
                choices=[
                    ('DRAFT', 'Brouillon à valider'),
                    ('SENT_TO_CASHIER', 'Envoyée à la caisse'),
                    ('AWAITING_PAYMENT', 'En attente de paiement'),
                    ('PUSH_PENDING', 'Validation mobile en cours'),
                    ('PARTIAL', 'Partiellement payée'),
                    ('PAID', 'Payée'),
                    ('READY', 'Prête'),
                    ('DELIVERED', 'Livrée'),
                    ('DELIVERED_AWAITING_REMITTANCE', 'Livrée, remise caisse en attente'),
                    ('CANCELLED', 'Annulée'),
                    ('REFUNDED', 'Remboursée'),
                ],
                default='DRAFT',
                max_length=40,
            ),
        ),
    ]

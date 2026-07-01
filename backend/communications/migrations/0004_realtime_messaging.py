from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('communications', '0003_alter_message_options_and_more')]

    operations = [
        migrations.AddField(model_name='channelintegration', name='last_checked_at', field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='channelintegration', name='last_error', field=models.TextField(blank=True)),
        migrations.AddField(model_name='conversation', name='automation_error', field=models.TextField(blank=True)),
        migrations.AddField(model_name='conversation', name='context', field=models.JSONField(blank=True, default=dict)),
        migrations.AddField(model_name='conversation', name='last_inbound_at', field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='conversation', name='last_outbound_at', field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='message', name='content_type', field=models.CharField(default='TEXT', max_length=30)),
        migrations.AddField(model_name='message', name='delivered_at', field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='message', name='error_code', field=models.CharField(blank=True, max_length=80)),
        migrations.AddField(model_name='message', name='error_message', field=models.TextField(blank=True)),
        migrations.AddField(model_name='message', name='failed_at', field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='message', name='is_read', field=models.BooleanField(default=False)),
        migrations.AddField(model_name='message', name='media_mime_type', field=models.CharField(blank=True, max_length=120)),
        migrations.AddField(model_name='message', name='media_url', field=models.URLField(blank=True)),
        migrations.AddField(model_name='message', name='read_at', field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='message', name='sent_at', field=models.DateTimeField(blank=True, null=True)),
        migrations.AddIndex(model_name='conversation', index=models.Index(fields=['company', 'channel', 'external_thread_id'], name='communicati_company_c62bf8_idx')),
        migrations.AddIndex(model_name='conversation', index=models.Index(fields=['company', '-last_message_at'], name='communicati_company_4cf2b6_idx')),
        migrations.AddIndex(model_name='message', index=models.Index(fields=['conversation', 'direction', 'is_read'], name='communicati_convers_2aab89_idx')),
        migrations.AddIndex(model_name='message', index=models.Index(fields=['company', 'external_id'], name='communicati_company_9e7aaa_idx')),
        migrations.AddConstraint(model_name='channelintegration', constraint=models.UniqueConstraint(condition=models.Q(('external_id', ''), _negated=True), fields=('company', 'channel', 'external_id'), name='unique_company_channel_external_id')),
    ]

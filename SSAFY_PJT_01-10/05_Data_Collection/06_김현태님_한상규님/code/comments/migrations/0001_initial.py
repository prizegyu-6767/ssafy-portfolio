from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name='CrawlResult',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('query_company', models.CharField(max_length=100)),
                ('actual_company_name', models.CharField(max_length=100)),
                ('stock_code', models.CharField(blank=True, max_length=30)),
                ('raw_comments', models.JSONField(default=list)),
                ('cleaned_comments', models.JSONField(default=list)),
                ('augmented_comments', models.JSONField(default=list)),
                ('integrated_records', models.JSONField(default=list)),
                ('removed_inappropriate', models.JSONField(default=list)),
                ('iqr_info', models.JSONField(default=dict)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={'ordering': ['-created_at']},
        ),
    ]

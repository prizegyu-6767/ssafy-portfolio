from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('comments', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='crawlresult',
            name='summary_text',
            field=models.TextField(blank=True),
        ),
    ]

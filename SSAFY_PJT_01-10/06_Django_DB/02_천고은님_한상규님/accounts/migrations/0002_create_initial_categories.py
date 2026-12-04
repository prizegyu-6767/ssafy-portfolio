from django.db import migrations

INITIAL_CATEGORIES = [
    '소설/시/희곡',
    '경제/경영',
    '자기계발',
    '인문/교양',
    '취미/실용',
    '어린이/청소년',
    '과학',
]

def create_categories(apps, schema_editor):
    Category = apps.get_model('accounts', 'Category')
    for cat_name in INITIAL_CATEGORIES:
        Category.objects.get_or_create(name=cat_name)

def reverse_categories(apps, schema_editor):
    Category = apps.get_model('accounts', 'Category')
    Category.objects.filter(name__in=INITIAL_CATEGORIES).delete()

class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(create_categories, reverse_categories),
    ]

from django.db import migrations


INCLUDE = '  {% include "projudi/_conclusao_certidao.html" %}\n'


def remover(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    template = DocumentTemplate.objects.filter(
        name='Certidão de Trânsito em Julgado').first()
    if template:
        html = (template.html_template or '').replace(INCLUDE, '')
        template.html_template = html
        template.save(update_fields=['html_template'])


def reverter(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('processes', '0048_conclusao_certidoes'),
    ]

    operations = [
        migrations.RunPython(remover, reverter),
    ]

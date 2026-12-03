from django.db import migrations


NOME = 'Certidão de Trânsito em Julgado'


def atualizar(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    template = DocumentTemplate.objects.filter(name=NOME).first()
    if template is None:
        return
    html = template.html_template or ''
    html = html.replace('{{ intro }}', '{{ intro_html|safe }}', 1)
    template.html_template = html
    template.save(update_fields=['html_template'])


def reverter(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    template = DocumentTemplate.objects.filter(name=NOME).first()
    if template:
        template.html_template = (
            template.html_template or ''
        ).replace('{{ intro_html|safe }}', '{{ intro }}', 1)
        template.save(update_fields=['html_template'])


class Migration(migrations.Migration):

    dependencies = [
        ('processes', '0050_transito_partes_cabecalho'),
    ]

    operations = [
        migrations.RunPython(atualizar, reverter),
    ]

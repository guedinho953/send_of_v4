from django.db import migrations


NOMES = (
    'Certidão de Tempestividade dos Embargos à Execução',
    'Certidão de Intempestividade dos Embargos à Execução',
)
ANTIGO = '<strong>PARTE</strong> - {{ parte }}'
NOVO = '<strong>EMBARGANTE</strong> - {{ parte }}'


def atualizar(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    for nome in NOMES:
        template = DocumentTemplate.objects.filter(name=nome).first()
        if template is None:
            continue
        html = template.html_template or ''
        if ANTIGO in html:
            template.html_template = html.replace(ANTIGO, NOVO)
            template.save(update_fields=['html_template'])


def reverter(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    for nome in NOMES:
        template = DocumentTemplate.objects.filter(name=nome).first()
        if template is None:
            continue
        html = template.html_template or ''
        if NOVO in html:
            template.html_template = html.replace(NOVO, ANTIGO)
            template.save(update_fields=['html_template'])


class Migration(migrations.Migration):

    dependencies = [
        ('processes', '0051_transito_apenas_partes'),
    ]

    operations = [
        migrations.RunPython(atualizar, reverter),
    ]

from django.db import migrations


NOME_TEMPLATE = 'Ofício CIAP — Solicitação de Informações sobre Cumprimento'


def atualizar(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    RAGExample = apps.get_model('processes', 'RAGExample')

    template = DocumentTemplate.objects.filter(
        name=NOME_TEMPLATE, active=True
    ).first()
    if template is None:
        return

    rags = (
        RAGExample.objects
        .filter(despacho_ato__icontains='OFICIO CIAP')
        .filter(despacho_ato__icontains='INFORMA')
    )
    rags.update(
        sequencia_cumprimento=[
            {'tipo': 'oficio', 'template_id': template.id},
        ],
        active=True,
    )


class Migration(migrations.Migration):

    dependencies = [
        ('processes', '0053_oficio_ciap_cumprimento_transacao'),
    ]

    operations = [
        migrations.RunPython(atualizar, migrations.RunPython.noop),
    ]

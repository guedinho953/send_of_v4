from django.db import migrations


INCLUDE = (
    '\n  {% include "projudi/_conclusao_certidao.html" %}\n'
)


def inserir(html, marcador):
    if not html or INCLUDE.strip() in html:
        return html
    if marcador not in html:
        return html
    return html.replace(marcador, marcador + INCLUDE, 1)


def atualizar(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    mudancas = {
        'Certidão de Trânsito em Julgado': (
            '    {{ titulo_certidao }}\n  </div>',
        ),
        'Certidão de Tempestividade dos Embargos à Execução': ('</h2>',),
        'Certidão de Intempestividade dos Embargos à Execução': ('</h2>',),
        'Certidão de Decurso de Prazo — Penhora': (
            '    CERTIDÃO DE DECURSO DE PRAZO — PENHORA\n  </div>',
        ),
        'Certidão de Decurso do Prazo sobre Pedido de Adjudicação': (
            '    CERTIDÃO DE DECURSO DE PRAZO SOBRE PEDIDO DE ADJUDICAÇÃO\n  </div>',
        ),
    }
    for nome, marcadores in mudancas.items():
        template = DocumentTemplate.objects.filter(name=nome).first()
        if template is None:
            continue
        html = template.html_template or ''
        for marcador in marcadores:
            html = inserir(html, marcador)
        template.html_template = html
        template.save(update_fields=['html_template'])


def reverter(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    for template in DocumentTemplate.objects.all():
        html = template.html_template or ''
        if INCLUDE.strip() in html:
            template.html_template = html.replace(INCLUDE, '')
            template.save(update_fields=['html_template'])


class Migration(migrations.Migration):

    dependencies = [
        ('processes', '0047_certidao_transito_julgado'),
    ]

    operations = [
        migrations.RunPython(atualizar, reverter),
    ]

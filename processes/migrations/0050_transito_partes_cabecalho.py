from django.db import migrations


NOME = 'Certidão de Trânsito em Julgado'


def atualizar(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    template = DocumentTemplate.objects.filter(name=NOME).first()
    if template is None:
        return
    html = template.html_template or ''
    antigo = '''  <div style="font-size:13pt; font-family:'Courier New',monospace; line-height:1.5; margin-bottom:14px;">
    <strong>PROCESSO N.º</strong> - {{ processo }}
  </div>

  <div style="font-size:13pt; font-family:'Courier New',monospace; margin:0 0 16px; text-align:justify; line-height:1.5;">
    {{ intro }}
  </div>
'''
    novo = '''  <div style="font-size:13pt; font-family:'Courier New',monospace; line-height:1.5; margin-bottom:10px;">
    <strong>PROCESSO N.º</strong> - {{ processo }}<br>
    {% if promoventes %}<strong>PROMOVENTE(S)/EXEQUENTE(S)</strong> - {{ promoventes }}<br>{% endif %}
    {% if promovidos %}<strong>PROMOVIDO(S)/EXECUTADO(S)</strong> - {{ promovidos }}<br>{% endif %}
    {% if outras_partes %}<strong>OUTRA(S) PARTE(S)</strong> - {{ outras_partes }}{% endif %}
  </div>

  <div style="font-size:13pt; font-family:'Courier New',monospace; margin:0 0 16px; text-align:justify; line-height:1.5;">
    {{ intro }}
  </div>

  <div style="font-size:11pt; font-family:'Courier New',monospace; margin:0 0 6px; font-weight:bold;">
    Partes consideradas para o trânsito em julgado:
  </div>
'''
    if antigo in html:
        html = html.replace(antigo, novo, 1)
    template.html_template = html
    template.save(update_fields=['html_template'])


def reverter(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('processes', '0049_transito_sem_conclusao'),
    ]

    operations = [
        migrations.RunPython(atualizar, reverter),
    ]

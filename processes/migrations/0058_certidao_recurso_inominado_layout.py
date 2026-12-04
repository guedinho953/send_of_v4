from django.db import migrations


NOME = 'Certidão de Recurso Inominado'

HTML = """
<div style="font-family:'Times New Roman',serif; font-size:12pt; max-width:750px; margin:0 auto;">
  <div style="text-align:center; margin-bottom:6px;">
    <img src="https://projudi.tjba.jus.br/projudi/imagens/brasaoPetroBranco.jpg" alt="Brasão TJBA" style="width:80px; margin-bottom:4px;">
    <div style="font-size:11pt; font-weight:bold; text-transform:uppercase;">Poder Judiciário do Estado da Bahia</div>
    <div style="font-size:11pt; font-weight:bold;">Tribunal de Justiça do Estado da Bahia</div>
    <div style="font-size:10pt; font-weight:bold;">2ª Vara do Sistema dos Juizados Especiais</div>
    <div style="font-size:10pt; font-weight:bold;">Paulo Afonso</div>
  </div>

  <hr style="border:0.5px solid #000; margin:4px 0;">

  <div style="font-size:9pt; text-align:center; margin:2px 0; line-height:1.2;">
    Rua das Caraibeiras, 420, Quadra 04 - 1º Andar, General Dutra - PAULO AFONSO<br>
    <strong>pafonso-2vsj@tjba.jus.br</strong> | Funcionamento: 13:00 às 19:00 | Tel.: (75)3281-8372
  </div>

  <hr style="border:0.5px solid #000; margin:4px 0;">

  <div style="font-size:14pt; font-weight:bold; text-align:center; margin:22px 0 22px; letter-spacing:0.4px;">
    CERTIDÃO DE RECURSO INOMINADO
  </div>

  <div style="border:1px solid #cbd5e1; border-left:4px solid #1e3a5f; border-radius:6px; background:#f8fafc; padding:10px 14px; margin:0 0 24px; font-family:'Courier New',monospace; font-size:11pt; line-height:1.6;">
    <div><strong>PROCESSO N.º</strong>&nbsp;&nbsp;{{ processo }}</div>
    {% if recorrente %}<div style="margin-top:3px;"><strong>RECORRENTE</strong>&nbsp;&nbsp;{{ recorrente }}</div>{% endif %}
  </div>

  <div style="font-size:11pt; font-family:'Courier New',monospace; text-align:justify; text-indent:80px; line-height:1.55;">
    {{ texto_certidao }}
  </div>

  <div style="font-size:11pt; font-family:'Courier New',monospace; margin-top:18px; text-align:justify; text-indent:80px;">
    O referido é verdade,<br>Dou fé.
  </div>

  <div style="font-size:11pt; font-family:'Courier New',monospace; margin:30px 0 6px; text-align:center;">
    <div style="margin-bottom:16px;">Paulo Afonso-BA, {{ data }}.</div>
    <strong>{{ servidor }}</strong><br>
    {{ servidor_cargo }}<br>
    Documento Assinado Eletronicamente<sup>1</sup>
  </div>

  <div style="font-size:8pt; font-family:'Courier New',monospace; margin:10px 0 0; text-align:justify; line-height:1.2;">
    <sup>1</sup> Documento assinado eletronicamente conforme arts. 1º e 2º da Lei nº. 11.419/06, que dispõe sobre a informatização do processo digital. O documento pode ser acessado no endereço eletrônico https://projudi.tjba.jus.br/projudi/ sob o número acima epigrafado.
  </div>

  <div style="font-size:8pt; font-family:'Courier New',monospace; text-align:right; margin-top:16px; margin-bottom:24px;">
    {{ processo }}
  </div>
</div>
"""


def atualizar(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')
    template = DocumentTemplate.objects.filter(name=NOME).first()
    if template is None:
        return
    template.html_template = HTML
    template.save(update_fields=['html_template'])


def reverter(apps, schema_editor):
    # Mantém o layout novo; não há conteúdo anterior seguro para restaurar.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('processes', '0057_oficio_carta_precatoria_informacoes'),
    ]

    operations = [
        migrations.RunPython(atualizar, reverter),
    ]

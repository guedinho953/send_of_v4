from django.db import migrations


NOME_DEVOLUCAO = 'Ofício — Carta Precatória'
NOME_INFORMACOES = 'Ofício — Carta Precatória — Solicitação de Informações'

HTML_DEVOLUCAO = """
<div style="font-family:'Times New Roman',serif; font-size:12pt; max-width:750px; margin:0 auto;">
  <div style="text-align:center; margin-bottom:6px;">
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

  <div style="text-align:right; font-size:10pt; font-family:'Courier New',monospace; margin:8px 0;">
    <strong>Ofício nº {{ numero_documento }} - SEC</strong>
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:4px 0;">
    <strong>Ref. ao Proc. nº {{ processo }}</strong>
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:12px 0; text-align:left; line-height:1.4;">
    Excelentíssimo Senhor<br>
    <strong>{{ destinatario_cargo|default:"Juiz de Direito" }}</strong><br>
    {{ destinatario_nome }}<br>
    E-mail: <strong>{{ destinatario_email }}</strong>
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:16px 0; text-align:justify; text-indent:80px;">
    Senhor(a) Juiz(a),
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:12px 0; text-align:justify; text-indent:80px; line-height:1.4;">
    De ordem do Excelentíssimo Juiz de Direito designado para a 2ª Vara do Sistema dos Juizados Especiais da Comarca de Paulo Afonso, <strong>Dr. {{ despacho_autor|default:"MARTINHO FERRAZ DA NOBREGA JUNIOR" }}</strong>, sirvo-me do presente expediente para devolver a Carta Precatória de nº. <strong>{{ carta_precatoria_numero|default:processo }}</strong> (nosso), referente ao processo de nº. <strong>{{ processo_vosso|default:"não informado" }}</strong> (vosso), devidamente cumprida{% if evento_cumprimento %}, conforme certidão exarada pelo(a) oficial(a) de justiça no evento n. <strong>{{ evento_cumprimento }}</strong>{% endif %}.
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:24px 0 6px; text-align:left;">
    Atenciosamente,
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:24px 0 6px; text-align:center;">
    <strong>{{ assinante_nome }}</strong><br>
    <strong>{{ assinante_cargo }}</strong>
  </div>

  <div style="font-size:7pt; font-family:'Courier New',monospace; text-align:center; margin:2px 0;">
    Documento assinado eletronicamente
  </div>

  <div style="font-size:7pt; font-family:'Courier New',monospace; margin:10px 0 0; text-align:justify; line-height:1.2;">
    <sup>1</sup> Documento assinado eletronicamente conforme arts. 1º e 2º da Lei nº. 11.419/06, que dispõe sobre a informatização do processo digital. O documento pode ser acessado no endereço eletrônico https://projudi.tjba.jus.br/projudi sob o número acima epigrafado.
  </div>

  <div style="font-size:7pt; font-family:'Courier New',monospace; text-align:right; margin-top:2px;">
    {{ processo }}
  </div>

  <div style="border:1px solid #000; padding:8px; margin-top:18px; font-size:9pt; font-family:'Courier New',monospace; line-height:1.5;">
    <strong>DESTINATÁRIO:</strong><br>
    {{ destinatario_nome }}<br>
    {{ destinatario_endereco|linebreaksbr }}
  </div>
</div>
"""

HTML_INFORMACOES = """
<div style="font-family:'Times New Roman',serif; font-size:12pt; max-width:750px; margin:0 auto;">
  <div style="text-align:center; margin-bottom:6px;">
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

  <div style="text-align:right; font-size:10pt; font-family:'Courier New',monospace; margin:8px 0;">
    <strong>Ofício nº {{ numero_documento }} - SEC</strong>
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:4px 0;">
    <strong>Ref. ao Proc. nº {{ processo }}</strong>
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:12px 0; text-align:left; line-height:1.4;">
    Excelentíssimo Senhor<br>
    <strong>{{ destinatario_cargo|default:"Juiz de Direito" }}</strong><br>
    {{ destinatario_nome }}<br>
    E-mail: <strong>{{ destinatario_email }}</strong>
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:16px 0; text-align:justify; text-indent:80px;">
    Senhor(a) Juiz(a),
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:12px 0; text-align:justify; text-indent:80px; line-height:1.4;">
    sirvo-me do presente expediente para solicitar a Vossa Excelência, no prazo de <strong>{{ prazo_precatoria|default:"5" }} (cinco) dias</strong>, informações acerca da movimentação da Carta Precatória de nº. <strong>{{ carta_precatoria_numero|default:processo }}</strong> (nosso), referente ao processo de nº. <strong>{{ processo_vosso|default:"não informado" }}</strong> (vosso), expedida para intimação do(a) <strong>{{ parte_papel|default:"autor(a) do fato" }} {{ parte_nome }}</strong>{% if evento_cumprimento %}, cuja devolução negativa ocorreu no evento n. <strong>{{ evento_cumprimento }}</strong>{% endif %}.

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:24px 0 6px; text-align:left;">
    Atenciosamente,
  </div>

  <div style="font-size:10pt; font-family:'Courier New',monospace; margin:24px 0 6px; text-align:center;">
    <strong>{{ assinante_nome }}</strong><br>
    <strong>{{ assinante_cargo }}</strong>
  </div>

  <div style="font-size:7pt; font-family:'Courier New',monospace; text-align:center; margin:2px 0;">
    Documento assinado eletronicamente
  </div>

  <div style="font-size:7pt; font-family:'Courier New',monospace; margin:10px 0 0; text-align:justify; line-height:1.2;">
    <sup>1</sup> Documento assinado eletronicamente conforme arts. 1º e 2º da Lei nº. 11.419/06, que dispõe sobre a informatização do processo digital. O documento pode ser acessado no endereço eletrônico https://projudi.tjba.jus.br/projudi sob o número acima epigrafado.
  </div>

  <div style="font-size:7pt; font-family:'Courier New',monospace; text-align:right; margin-top:2px;">
    {{ processo }}
  </div>

  <div style="border:1px solid #000; padding:8px; margin-top:18px; font-size:9pt; font-family:'Courier New',monospace; line-height:1.5;">
    <strong>DESTINATÁRIO:</strong><br>
    {{ destinatario_nome }}<br>
    {{ destinatario_endereco|linebreaksbr }}
  </div>
</div>
"""


def atualizar(apps, schema_editor):
    DocumentTemplate = apps.get_model('processes', 'DocumentTemplate')

    devolucao = DocumentTemplate.objects.filter(name=NOME_DEVOLUCAO).first()
    if devolucao is not None:
        devolucao.html_template = HTML_DEVOLUCAO
        devolucao.description = (
            'Ofício de devolução de Carta Precatória cumprida, com '
            'destinatário, e-mail, endereço e evento da certidão.'
        )
        devolucao.save(update_fields=['html_template', 'description'])

    DocumentTemplate.objects.update_or_create(
        name=NOME_INFORMACOES,
        defaults={
            'template_type': 'oficio',
            'description': (
                'Ofício ao Juízo deprecado solicitando informações sobre a '
                'movimentação/cumprimento de Carta Precatória.'
            ),
            'html_template': HTML_INFORMACOES,
            'active': True,
        },
    )


class Migration(migrations.Migration):

    dependencies = [
        ('processes', '0056_oficio_carta_precatoria_modalidades'),
    ]

    operations = [
        migrations.RunPython(atualizar, migrations.RunPython.noop),
    ]

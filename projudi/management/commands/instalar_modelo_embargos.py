"""Instala o modelo único de certidão de embargos à execução."""

from django.core.management.base import BaseCommand

from processes.models import DocumentTemplate

NOME = 'Certidão de Embargos à Execução'

HTML = """<div style="font-family:'Times New Roman',serif; font-size:12pt; max-width:780px; margin:0 auto;">
  <div style="text-align:center; margin-bottom:6px;">
    <img src="https://projudi.tjba.jus.br/projudi/imagens/brasaoPetroBranco.jpg" style="width:80px; margin-bottom:4px;">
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

  {% if tempestivo %}
  <h2 style="font-size:12pt; font-weight:bold; text-align:center; margin:24px 0 26px;">
    CERTIDÃO DE TEMPESTIVIDADE DOS EMBARGOS À EXECUÇÃO
  </h2>
  {% else %}
  <h2 style="font-size:12pt; font-weight:bold; text-align:center; margin:24px 0 26px;">
    CERTIDÃO DE INTEMPESTIVIDADE DOS EMBARGOS À EXECUÇÃO
  </h2>
  {% endif %}

  <div style="font-size:10pt; font-family:'Courier New',monospace; line-height:1.5; margin-bottom:18px;">
    <strong>PROCESSO N.º</strong> - {{ processo }}<br>
    {% if parte %}<strong>PARTE</strong> - {{ parte }}<br>{% endif %}
    <strong>EVENTO DA IMPUGNAÇÃO/EMBARGOS</strong> - {{ evento_impugnacao|default:"não informado" }}<br>
    <strong>EVENTO DA INTIMAÇÃO</strong> - {{ evento_intimacao|default:"não informado" }}<br>
    <strong>DATA DO PROTOCOLO</strong> - {{ data_protocolo|default:"não informada" }}<br>
    <strong>PUBLICAÇÃO</strong> - {{ data_publicacao }}<br>
    <strong>INÍCIO DO PRAZO</strong> - {{ data_inicio_contagem }}<br>
    <strong>TERMO FINAL</strong> - {{ ultimo_dia }}<br>
    <strong>DECURSO</strong> - {{ data_decurso }}
  </div>

  <div style="font-size:11pt; text-align:justify; text-indent:80px; line-height:1.55;">
    {{ observacao_prazo|safe }}
  </div>

  <div style="font-size:11pt; font-family:'Courier New',monospace; margin-top:18px; text-align:justify; text-indent:80px;">
    O referido é verdade. Dou fé.
  </div>
  <div style="font-size:11pt; font-family:'Courier New',monospace; margin:30px 0 6px; text-align:center;">
    <div style="margin-bottom:16px;">Paulo Afonso-BA, {{ data }}.</div>
    <strong>{{ servidor|upper }}</strong><br>
    {{ servidor_cargo }}<br>
    Documento Assinado Eletronicamente
  </div>
</div>"""


class Command(BaseCommand):
    help = 'Cria/atualiza o modelo único de certidão de embargos.'

    def handle(self, *args, **options):
        modelo, criado = DocumentTemplate.objects.update_or_create(
            name=NOME,
            defaults={
                'template_type': 'certidao',
                'description': (
                    'Modelo único para embargos tempestivos e intempestivos; '
                    'o título e o corpo usam o contrato de resultado.'
                ),
                'html_template': HTML,
                'active': True,
            },
        )
        estado = 'criado' if criado else 'atualizado'
        self.stdout.write(self.style.SUCCESS(
            f'Modelo "{modelo.name}" {estado} (id={modelo.pk}).'))

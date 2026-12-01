"""Gera a prévia da Certidão de Crédito a partir do processo local.

Não acessa o Projudi e não movimenta nada. Lê ``Process`` e ``Party``,
renderiza o modelo de certidão e grava um HTML em ``var/``.
"""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.template import Context, Template

from base.utils import normalize_process_number
from processes.models import DocumentTemplate, Process
from projudi.arquivo_texto import escrever_certidao
from projudi.certidao_credito import contexto_certidao_credito

NOME_MODELO = 'Certidão de Crédito — Execução Arquivada'


class Command(BaseCommand):
    help = 'Gera a prévia local da certidão de crédito de uma execução.'

    def add_arguments(self, parser):
        parser.add_argument('--processo', required=True, help='Número CNJ')
        parser.add_argument(
            '--template-id', type=int, default=None,
            help='ID do modelo de certidão (opcional).')
        parser.add_argument(
            '--saida', default='',
            help='Arquivo HTML de saída (opcional).')
        parser.add_argument(
            '--servidor', default='IVAN GUEDES DA SILVA',
            help='Nome de quem assina a certidão.')
        parser.add_argument(
            '--servidor-cargo', default='Secretário em Substituição',
            help='Cargo de quem assina a certidão.')
        parser.add_argument(
            '--data', default='',
            help='Data da certidão no formato DD/MM/AAAA (opcional).')
        parser.add_argument(
            '--valor-total', default='',
            help='Valor total manual (opcional).')
        parser.add_argument(
            '--valor-principal', default='',
            help='Valor do principal, se já apurado (opcional).')
        parser.add_argument(
            '--honorarios', default='',
            help='Valor dos honorários, se já apurado (opcional).')
        parser.add_argument(
            '--usar-contadoria', action='store_true',
            help='Indica que o valor será apurado pela contadoria.')
        parser.add_argument(
            '--evento-contadoria', default='',
            help='Evento do cálculo da contadoria (opcional).')
        parser.add_argument(
            '--incluir-transito', action='store_true',
            help='Inclui a certidão do trânsito em julgado.')
        parser.add_argument(
            '--evento-transito', default='848',
            help='Evento do trânsito em julgado (default 848).')

    def handle(self, *args, **options):
        numero = normalize_process_number(options['processo'])
        process = (
            Process.objects
            .filter(number_normalized=numero)
            .order_by('id')
            .first()
        )
        if process is None:
            raise CommandError(
                'Processo não encontrado no banco local: '
                f'{options["processo"]}')

        template = None
        if options.get('template_id'):
            template = DocumentTemplate.objects.filter(
                pk=options['template_id'],
                template_type='certidao',
                active=True,
            ).first()
            if template is None:
                raise CommandError(
                    'Modelo de certidão não encontrado ou inativo: '
                    f'#{options["template_id"]}')
        if template is None:
            template = DocumentTemplate.objects.filter(
                name=NOME_MODELO,
                template_type='certidao',
                active=True,
            ).first()
        if template is None:
            raise CommandError(
                f'Modelo "{NOME_MODELO}" não encontrado. '
                'Crie/atualize o modelo antes de gerar a certidão.')

        ctx = contexto_certidao_credito(
            process,
            servidor=options.get('servidor') or '',
            servidor_cargo=options.get('servidor_cargo') or '',
            data_emissao=options.get('data') or None,
            valor_total=options.get('valor_total') or '',
            valor_principal=options.get('valor_principal') or '',
            honorarios=options.get('honorarios') or '',
            usar_contadoria=bool(options.get('usar_contadoria')),
            incluir_transito=bool(options.get('incluir_transito')),
            evento_transito=options.get('evento_transito') or '848',
            evento_contadoria=options.get('evento_contadoria') or '',
        )
        html = Template(template.html_template).render(Context(ctx))

        pasta = Path(settings.BASE_DIR) / 'var'
        pasta.mkdir(parents=True, exist_ok=True)
        if options.get('saida'):
            saida = Path(options['saida'])
        else:
            digitos = ''.join(c for c in process.number if c.isdigit())
            saida = pasta / f'certidao_credito_{digitos}.html'
        saida.parent.mkdir(parents=True, exist_ok=True)
        escrever_certidao(saida, html)

        self.stdout.write(self.style.SUCCESS(f'Prévia: {saida}'))
        self.stdout.write(f'Modelo: {template.name}')
        self.stdout.write(f'Processo: {process.number}')
        if not ctx.get('exequente_nome'):
            self.stdout.write(self.style.WARNING(
                '⚠️ Exequente não cadastrado no processo local.'))
        if not ctx.get('executado_nome'):
            self.stdout.write(self.style.WARNING(
                '⚠️ Executado não cadastrado no processo local.'))
        if not ctx.get('valor_total'):
            self.stdout.write(self.style.WARNING(
                '⚠️ Valor da causa não cadastrado no processo local.'))

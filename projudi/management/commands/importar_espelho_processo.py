"""Importa um processo já baixado do Projudi (PDF e/ou HTML), sem acessar o site.

Uso:
    python manage.py importar_espelho_processo ^
      --pdf "H:\\...\\0000522-65.2016.8.05.0191.pdf" ^
      --html "H:\\...\\DadosProcesso pagina completa.htm" ^
      --saida var\\processos\\0000522-65.2016.8.05.0191
"""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from projudi.processo_snapshot import montar_snapshot, salvar_snapshot


class Command(BaseCommand):
    help = 'Importa PDF/HTML do processo baixado, sem acessar o Projudi.'

    def add_arguments(self, parser):
        parser.add_argument('--pdf', default='', help='PDF completo do processo')
        parser.add_argument(
            '--html', default='',
            help='HTML da página DadosProcesso (com a lista de movimentações)')
        parser.add_argument(
            '--saida', default='',
            help='Pasta de saída. Padrão: var/processos/<CNJ>')

    def handle(self, *args, **options):
        pdf = Path(options['pdf']) if options['pdf'] else None
        html = Path(options['html']) if options['html'] else None
        if pdf and not pdf.is_file():
            raise CommandError(f'PDF não encontrado: {pdf}')
        if html and not html.is_file():
            raise CommandError(f'HTML não encontrado: {html}')
        if not pdf and not html:
            raise CommandError('Informe --pdf e/ou --html.')

        dados = montar_snapshot(pdf=pdf, html=html)
        if not dados.get('processo'):
            raise CommandError(
                'Não encontrei o número do processo no PDF/HTML.')
        pasta = Path(options['saida']) if options['saida'] else (
            Path(settings.BASE_DIR) / 'var' / 'processos' /
            dados['processo']
        )
        caminhos = salvar_snapshot(dados, pasta)

        self.stdout.write(self.style.SUCCESS(
            f'Processo importado: {dados["processo"]}'))
        self.stdout.write(
            f'  Páginas do PDF ....: {dados.get("paginas_pdf") or 0}')
        self.stdout.write(
            f'  Eventos ............: {len(dados.get("eventos") or [])}')
        self.stdout.write(
            f'  Documentos .........: {len(dados.get("documentos") or [])}')
        self.stdout.write(f'  Snapshot ...........: {caminhos["snapshot"]}')
        self.stdout.write(f'  Texto ..............: {caminhos["texto"]}')
        self.stdout.write(f'  Eventos CSV ........: {caminhos["eventos"]}')

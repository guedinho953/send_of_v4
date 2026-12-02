"""Configura uma RAG de movimentação simples para intimação eletrônica.

O fluxo gravado é o mesmo do recurso inominado (MovimentarProcesso genérico):
581 + Tipo de Documento = Intimação + painel Autoras/Rés + Concluir.

Exemplos:

    python manage.py configurar_rag_intimacao_simples --rag-id 37 --dry-run
    python manage.py configurar_rag_intimacao_simples --rag-id 37
    python manage.py configurar_rag_intimacao_simples `
        --processo 0002522-86.2026.8.05.0191

O comando substitui a sequência da RAG por UM passo de intimação. Use
--dry-run primeiro para conferir. O padrão é intimar TODOS OS POLOS;
use --polo autores/res quando quiser restringir.
"""
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from processes.models import RAGExample


class Command(BaseCommand):
    help = (
        'Configura uma RAG de movimentação simples para intimação eletrônica '
        'no fluxo do recurso inominado (581 + Tipo Documento Intimação).'
    )

    def add_arguments(self, parser):
        parser.add_argument('--rag-id', type=int, default=None)
        parser.add_argument(
            '--processo', default='',
            help='Número CNJ do processo da RAG (busca parcial).')
        parser.add_argument(
            '--polo', default='todos',
            help=(
                'Polo da intimação. O padrão é "todos" para que a RAG '
                'intime todos os polos.'
            ))
        parser.add_argument('--prazo', default='4', help='Código do prazo: 4=15 dias.')
        parser.add_argument('--motivo', default='3')
        parser.add_argument(
            '--fluxo', default='movimentar', choices=['movimentar', 'analisar'])
        parser.add_argument(
            '--fluxo-fallback', action='store_true',
            help=(
                "Se o fluxo 'analisar' não tiver codAnalise, cai para o "
                "fluxo genérico 'movimentar'."
            ))
        parser.add_argument('--codigo-mov', default='581')
        parser.add_argument('--descricao', default='Intimação')
        parser.add_argument('--tipo-intimacao', default='geral')
        parser.add_argument(
            '--observacao', default=None,
            help=('Texto da observação da intimação. Se omitido, preserva '
                  'a observação atual da RAG.'))
        parser.add_argument(
            '--observacao-arquivo', default='',
            help=('Arquivo .txt com a observação (melhor para textos longos '
                  'ou com muitos acentos).'))
        parser.add_argument(
            '--sem-individual', action='store_true',
            help='Não marcar intimacao_individual (marca o polo inteiro).')
        parser.add_argument(
            '--parte-nome', default='',
            help=(
                'Com intimação individual, seleciona somente a parte cujo '
                'nome contém este texto (ex.: "BANCO BRADESCO").'
            ))
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **options):
        if options['rag_id']:
            qs = RAGExample.objects.filter(id=options['rag_id'])
        elif options['processo']:
            qs = RAGExample.objects.filter(
                process__number__icontains=options['processo'])
        else:
            raise CommandError('Informe --rag-id ou --processo.')

        rag = qs.first()
        if not rag:
            raise CommandError('RAG não encontrada.')

        if options['observacao_arquivo']:
            caminho = Path(options['observacao_arquivo']).expanduser()
            if not caminho.is_file():
                raise CommandError(f'Arquivo não encontrado: {caminho}')
            try:
                observacao = caminho.read_text(encoding='utf-8')
            except UnicodeDecodeError:
                observacao = caminho.read_text(encoding='latin-1')
        elif options['observacao'] is not None:
            observacao = options['observacao']
        else:
            observacao = ''
            for passo in rag.sequencia_cumprimento or []:
                if isinstance(passo, dict) and passo.get('observacao'):
                    observacao = str(passo['observacao'])
                    break
            if not observacao:
                observacao = rag.despacho_observacao or ''

        passo = {
            'tipo': 'intimacao_eletronica',
            'fluxo': options['fluxo'],
            'observacao': observacao,
            'codigo_mov': str(options['codigo_mov']),
            'descricao_mov': options['descricao'],
            'polo': options['polo'],
            'prazo_intimacao': str(options['prazo']),
            'motivo_intimacao': str(options['motivo']),
            'tipo_intimacao': options['tipo_intimacao'],
        }
        if not options['sem_individual']:
            passo['intimacao_individual'] = True
        if options['fluxo_fallback']:
            passo['fluxo_fallback'] = True
        if options['parte_nome']:
            passo['parte_nome'] = options['parte_nome']

        if options['dry_run']:
            self.stdout.write(json.dumps(
                {'rag_id': rag.id, 'sequencia_cumprimento': [passo]},
                ensure_ascii=False, indent=2))
            return

        rag.sequencia_cumprimento = [passo]
        rag.save(update_fields=['sequencia_cumprimento'])
        self.stdout.write(self.style.SUCCESS(
            f'RAG #{rag.id} configurada: {passo["tipo"]}, '
            f'fluxo={passo["fluxo"]}, polo={passo["polo"]}, '
            f'prazo={passo["prazo_intimacao"]}, '
            f'motivo={passo["motivo_intimacao"]}'))

"""Classifica e desativa (opcionalmente) RAGs complexas de movimentação.

Uso:
    python manage.py classificar_rags_movimentacao
    python manage.py classificar_rags_movimentacao --aplicar

Por padrão apenas mostra o relatório. Com --aplicar:
  - faz backup JSON em var/backups/
  - marca active=False nas RAGs complexas de movimentação
  - NÃO desativa RAGs de certidão, bloqueio, ofício ou mandado.
"""
import json
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand

from processes.models import RAGExample
from processes.rag_movimentacao import rag_movimentacao_simples


FLAGS_CERTIDAO = (
    'flag_certidao',
    'expede_certidao_prazo',
    'decurso_prazo',
    'exigir_intimacao_penhora',
)


def _certificado(rag):
    if (rag.tipo_certidao or '').strip():
        return True
    for passo in rag.sequencia_cumprimento or []:
        if not isinstance(passo, dict):
            continue
        if any(passo.get(chave) for chave in FLAGS_CERTIDAO):
            return True
    return rag.suggested_templates.filter(
        template_type='certidao').exists()


def _bloqueio(rag):
    return bool(rag.frases_bloqueio)


def _classificar(rag):
    if _bloqueio(rag):
        return 'bloqueio'
    if _certificado(rag):
        return 'certidao'
    if rag_movimentacao_simples(rag):
        return 'simples'
    return 'complexa'


class Command(BaseCommand):
    help = 'Relata/desativa RAGs complexas de movimentação, preservando certidões.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--aplicar', action='store_true',
            help='Aplica a desativação (padrão: somente relatório).')
        parser.add_argument(
            '--limite', type=int, default=200,
            help='Máximo de RAGs a listar no relatório.')

    def handle(self, *args, **options):
        rags = list(RAGExample.objects.all().order_by('id'))
        grupos = {'simples': [], 'certidao': [], 'bloqueio': [], 'complexa': []}
        for rag in rags:
            grupos[_classificar(rag)].append(rag)

        self.stdout.write(
            f'RAGs: {len(rags)} | '
            f'simples={len(grupos["simples"])} | '
            f'certidão={len(grupos["certidao"])} | '
            f'bloqueio={len(grupos["bloqueio"])} | '
            f'complexas={len(grupos["complexa"])}'
        )
        ativas_complexas = [r for r in grupos['complexa'] if r.active]
        self.stdout.write(
            f'Complexas de movimentação ativas: {len(ativas_complexas)}'
        )
        for rag in ativas_complexas[:options['limite']]:
            self.stdout.write(
                f'  #{rag.id} — {rag.despacho_ato[:100]} '
                f'| passos={len(rag.sequencia_cumprimento or [])}'
            )
        if len(ativas_complexas) > options['limite']:
            self.stdout.write(
                f'  ... +{len(ativas_complexas) - options["limite"]}'
            )

        if not options['aplicar']:
            self.stdout.write(self.style.WARNING(
                'Somente relatório. Use --aplicar para desativar.'
            ))
            return

        if not ativas_complexas:
            self.stdout.write(self.style.SUCCESS(
                'Nenhuma RAG complexa ativa para desativar.'
            ))
            return

        pasta = Path(settings.BASE_DIR) / 'var' / 'backups'
        pasta.mkdir(parents=True, exist_ok=True)
        backup = pasta / (
            'rags_antes_desativacao_'
            + datetime.now().strftime('%Y%m%d_%H%M%S') + '.json'
        )
        call_command(
            'dumpdata', 'processes.RAGExample',
            indent=2, output=str(backup),
        )
        self.stdout.write(f'Backup: {backup}')

        ids = [rag.id for rag in ativas_complexas]
        atualizadas = RAGExample.objects.filter(id__in=ids).update(
            active=False
        )
        self.stdout.write(self.style.SUCCESS(
            f'{atualizadas} RAG(s) complexa(s) desativada(s); '
            'certidões, bloqueios, ofícios e mandados preservados.'
        ))

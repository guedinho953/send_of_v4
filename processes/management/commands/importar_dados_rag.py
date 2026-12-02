"""Importa RAGs, modelos e bens exportados por exportar_dados_rag.

Uso:
    python manage.py importar_dados_rag --arquivo E:\\dados_rag.json
    python manage.py importar_dados_rag --arquivo ... --dry-run
"""
import json

from django.core.management.base import BaseCommand
from django.db import transaction

from base.utils import normalize_process_number
from processes.models import DocumentTemplate, Process, RAGExample
from projudi.models import BensEventoAdjudicacao


class Command(BaseCommand):
    help = 'Importa RAGs, modelos e bens de adjudicação de um JSON.'

    def add_arguments(self, parser):
        parser.add_argument('--arquivo', required=True)
        parser.add_argument('--tenant-id', type=int, default=1)
        parser.add_argument('--dry-run', action='store_true')
        parser.add_argument(
            '--somente-certidoes', action='store_true',
            help='Importa apenas RAGs com tipo_certidao preenchido.',
        )
        parser.add_argument(
            '--somente-novos', action='store_true',
            help='Importa apenas RAGs cujo import_key ainda não existe.',
        )
        parser.add_argument(
            '--somente-bloqueios', action='store_true',
            help=(
                'Importa apenas RAGs ativas sem tipo de certidão e sem '
                'sequência de cumprimento (RAGs de bloqueio).'
            ),
        )
        parser.add_argument(
            '--excluir-import-key', action='append', default=[],
            help=(
                'Não importa a RAG com esta import_key. Pode ser repetido.'
            ),
        )

    def handle(self, *args, **options):
        with open(options['arquivo'], encoding='utf-8') as f:
            payload = json.load(f)

        tenant_id = options['tenant_id']
        dry = options['dry_run']

        templates = payload.get('templates') or []
        rags = payload.get('rags') or []
        bens = payload.get('bens_eventos') or []

        if options['somente_certidoes']:
            rags = [
                r for r in rags
                if (r.get('tipo_certidao') or '').strip()
            ]

        if options['somente_bloqueios']:
            rags = [
                r for r in rags
                if not (r.get('tipo_certidao') or '').strip()
                and not (r.get('sequencia_cumprimento') or [])
            ]

        excluidas = {
            str(chave).strip()
            for chave in options.get('excluir_import_key') or []
            if str(chave).strip()
        }
        if excluidas:
            rags = [
                r for r in rags
                if (r.get('import_key') or '') not in excluidas
            ]

        if options['somente_novos']:
            existentes = set(
                RAGExample.objects.exclude(import_key='')
                .values_list('import_key', flat=True)
            )
            rags = [
                r for r in rags
                if (r.get('import_key') or '') not in existentes
            ]

        self.stdout.write(
            f'Importando modelos={len(templates)}, RAGs={len(rags)}, '
            f'bens={len(bens)} (tenant={tenant_id})')

        if dry:
            self.stdout.write('Modelos que já existem (serão preservados):')
            for t in templates:
                nome = (t.get('name') or '').strip()
                existe = DocumentTemplate.objects.filter(name=nome).exists()
                if existe:
                    self.stdout.write(
                        f'  [preservar] {nome}')
            self.stdout.write('Modelos novos:')
            for t in templates:
                nome = (t.get('name') or '').strip()
                if not DocumentTemplate.objects.filter(name=nome).exists():
                    self.stdout.write(f'  [criar]     {nome}')
            self.stdout.write(f'RAGs selecionadas: {len(rags)}')
            for r in rags:
                self.stdout.write(
                    f'  RAG: {r.get("import_key") or "-"} — '
                    f'{r.get("processo")} — '
                    f'{r.get("tipo_certidao") or "-"} — '
                    f'{(r.get("despacho_ato") or "")[:60]}')
            self.stdout.write(self.style.WARNING(
                'DRY-RUN: nada foi gravado.'))
            return

        with transaction.atomic():
            from accounts.models import Tenant

            Tenant.objects.get_or_create(
                id=tenant_id,
                defaults={
                    'name': f'Send of v4 (tenant {tenant_id})',
                    'cnpj': f'{tenant_id:014d}',
                    'role': 'cartorio',
                },
            )

            templates_por_nome = {}
            criados_modelos = 0
            preservados_modelos = 0
            for dados in templates:
                nome = (dados.get('name') or '').strip()
                if not nome:
                    continue
                existente = DocumentTemplate.objects.filter(
                    name=nome,
                ).first()
                if existente is not None:
                    # O banco local é a fonte de verdade dos modelos.
                    # Não sobrescrever conteúdo, fonte ou rodapé já
                    # ajustados localmente apenas porque o win tem um
                    # modelo com o mesmo nome.
                    templates_por_nome[nome] = existente
                    preservados_modelos += 1
                    continue
                tpl = DocumentTemplate.objects.create(
                    name=nome,
                    template_type=dados.get('template_type') or 'outro',
                    description=dados.get('description') or '',
                    html_template=dados.get('html_template') or '',
                    active=bool(dados.get('active', True)),
                )
                templates_por_nome[nome] = tpl
                criados_modelos += 1

            importados_rag = 0
            for dados in rags:
                numero = (dados.pop('processo', '') or '').strip()
                import_key = (dados.pop('import_key', '') or '').strip()
                nomes_tpl = dados.pop('suggested_templates', []) or []
                if not numero:
                    continue
                proc = Process.objects.filter(
                    number=numero, tenant_id=tenant_id).first()
                if proc is None:
                    proc = Process.objects.filter(number=numero).first()
                if proc is None:
                    proc = Process.objects.create(
                        number=numero,
                        number_normalized=normalize_process_number(numero),
                        tenant_id=tenant_id,
                    )
                if not proc.number_normalized:
                    proc.number_normalized = normalize_process_number(
                        numero)
                    proc.save(update_fields=['number_normalized'])

                rag = None
                if import_key:
                    rag = RAGExample.objects.filter(
                        import_key=import_key).first()

                # JSON antigo/sem chave: tenta achar pelo conteúdo.
                if rag is None and not import_key:
                    candidatos = list(RAGExample.objects.filter(
                        process=proc,
                        despacho_ato=dados.get('despacho_ato') or '',
                        despacho_data=dados.get('despacho_data') or '',
                    ))
                    for cand in candidatos:
                        if (
                            (cand.despacho_observacao or '')
                            == (dados.get('despacho_observacao') or '')
                            and cand.sequencia_cumprimento
                            == dados.get('sequencia_cumprimento')
                            and cand.cumprimentos
                            == dados.get('cumprimentos')
                        ):
                            rag = cand
                            break

                if rag is None:
                    rag = RAGExample(
                        process=proc,
                        tenant_id=tenant_id,
                    )
                for campo, valor in dados.items():
                    setattr(rag, campo, valor)
                if import_key:
                    rag.import_key = import_key
                rag.tenant_id = tenant_id
                rag.save()
                tpls = [
                    templates_por_nome[n]
                    for n in nomes_tpl
                    if n in templates_por_nome
                ]
                if tpls:
                    rag.suggested_templates.set(tpls)
                importados_rag += 1

            from accounts.models import User

            user = User.objects.filter(tenant_id=tenant_id).first()
            importados_bens = 0
            for dados in bens:
                processo = (dados.get('processo') or '').strip()
                evento = str(dados.get('evento') or '').strip()
                if not processo or not evento:
                    continue
                BensEventoAdjudicacao.objects.update_or_create(
                    processo=processo,
                    evento=evento,
                    pagina=int(dados.get('pagina') or 1),
                    defaults={
                        'bens_texto': dados.get('bens_texto') or '',
                        'valor_total': dados.get('valor_total') or '',
                        'valor_extenso': dados.get('valor_extenso') or '',
                        'user': user,
                    },
                )
                importados_bens += 1

        self.stdout.write(self.style.SUCCESS(
            f'✅ Importados: {criados_modelos} modelos novos, '
            f'{preservados_modelos} modelos locais preservados, '
            f'{importados_rag} RAGs, {importados_bens} bens.'))

"""Importa RAGs de movimentação simples de um banco SQLite do master.

Uso no PC que tem o banco do master:

    python manage.py importar_rags_movimentacao \
        --sqlite C:\\caminho\\db.sqlite3 --tenant-id 1 --dry-run

Ou usando o JSON exportado no outro PC:

    python manage.py importar_rags_movimentacao \
        --json rags_movimentacao.json --tenant-id 1 --dry-run

Depois, sem --dry-run, para gravar.

Filtro aplicado:
- a RAG precisa ter sequência de cumprimento;
- todos os passos precisam ser de movimentação simples (581/11383)
  ou localizador (`localizar`), sem certidão, mandado, ofício,
  solicitação/expedição ou AR;
- RAGs com tipo de certidão ou templates de mandado/ofício/certidão
  são ignoradas;
- a sequência não pode estar vazia (RAG de bloqueio não entra).

O comando não copia IDs. Ele cria/atualiza Process e RAGExample no banco
local. O vínculo com templates e o processo original são descartados.
"""
import json
import re
import sqlite3
import unicodedata
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from base.utils import normalize_process_number
from accounts.models import Tenant
from processes.models import Process, RAGExample
from processes.rag_movimentacao import (
    sequencia_movimentacao_simples as _filtro_movimentacao_simples,
)


def _json(valor, padrao):
    if isinstance(valor, (list, dict)):
        return valor
    if not valor:
        return padrao
    try:
        return json.loads(valor)
    except Exception:
        return padrao


def _rag_simples(sequencia, incluir_intimacao=False):
    return _filtro_movimentacao_simples(
        sequencia, incluir_intimacao=incluir_intimacao)


def _norm_nome(texto):
    texto = unicodedata.normalize('NFKD', str(texto or ''))
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    texto = texto.upper()
    return re.sub(r'[^A-Z0-9]+', ' ', texto).strip()


def _parte_eletronica(parte):
    """Parte recebe intimação eletrônica (DJEN/domicílio/advogado)."""
    return bool(
        parte.get('receives_email_intimation')
        or parte.get('has_domicilio_cnj')
        or parte.get('has_lawyer')
    )


def _polo_da_parte(parte):
    papel = _norm_nome(parte.get('role') or parte.get('papel') or '')
    if any(k in papel for k in ('AUTOR', 'EXEQUENTE', 'PROMOVENTE')):
        return 'autores'
    if any(k in papel for k in (
            'REU', 'EXECUTADO', 'PROMOVIDO')):
        return 'res'
    return ''


def _alvo_intimacao_eletronica(passo, partes):
    """True se a parte/polo destinatário do passo é eletrônico.

    Exemplo: intimação para o réu; se o réu recebe por meio eletrônico,
    pode entrar mesmo que o autor não receba.
    """
    if not partes:
        return False
    nome = str(
        passo.get('parte') or passo.get('parte_nome') or '').strip()
    if nome:
        alvo = _norm_nome(nome)
        candidatos = [
            p for p in partes
            if alvo and (
                alvo in _norm_nome(p.get('name'))
                or _norm_nome(p.get('name')) in alvo)
        ]
        return bool(candidatos) and all(
            _parte_eletronica(p) for p in candidatos)

    polo = _norm_nome(
        passo.get('polo')
        or passo.get('polo_intimacao')
        or ''
    )
    if polo:
        if any(k in polo for k in ('TODOS', 'AMBOS', 'TODAS')):
            candidatos = list(partes)
        elif any(k in polo for k in (
                'AUTOR', 'EXEQUENTE', 'PROMOVENTE')):
            candidatos = [
                p for p in partes if _polo_da_parte(p) == 'autores']
        elif any(k in polo for k in (
                'REU', 'RES', 'EXECUTADO', 'PROMOVIDO')):
            candidatos = [
                p for p in partes if _polo_da_parte(p) == 'res']
        else:
            candidatos = list(partes)
        return bool(candidatos) and all(
            _parte_eletronica(p) for p in candidatos)

    # Sem alvo declarado: só inclui se todas as partes forem eletrônicas.
    return all(_parte_eletronica(p) for p in partes)


def _intimacoes_alvo_eletronicas(sequencia, partes):
    passos = [
        p for p in (sequencia or [])
        if str(p.get('tipo') or '').lower() == 'intimacao_eletronica'
    ]
    return all(
        _alvo_intimacao_eletronica(passo, partes)
        for passo in passos
    )


class Command(BaseCommand):
    help = 'Importa RAGs de movimentação simples do banco do master.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--sqlite',
            help='Caminho do db.sqlite3 do master.')
        parser.add_argument(
            '--json', dest='json_path',
            help='JSON gerado por exportar_rags_movimentacao_json.py.')
        parser.add_argument(
            '--tenant-id', type=int, default=None,
            help='ID do tenant local. Default: primeiro tenant cadastrado.')
        parser.add_argument(
            '--dry-run', action='store_true',
            help='Só mostra o que seria importado, sem gravar.')
        parser.add_argument(
            '--atualizar', action='store_true',
            help='Atualiza RAGs já existentes com o mesmo processo/ato/texto.')
        parser.add_argument(
            '--incluir-intimacao-eletronica', action='store_true',
            help='Inclui passos de intimação eletrônica, desde que sem '
                 'AR/mandado/ofício/certidão.')
        parser.add_argument(
            '--limite', type=int, default=0,
            help='Limita a quantidade de RAGs lidas (0 = todas).')
        parser.add_argument(
            '--mostrar', type=int, default=20,
            help='Quantas RAGs mostrar no resumo (default 20).')

    def handle(self, *args, **options):
        origem_sqlite = options.get('sqlite')
        origem_json = options.get('json_path')
        if not origem_sqlite and not origem_json:
            raise CommandError(
                'Informe --sqlite (banco do master) ou --json '
                '(exportação do master).')
        if origem_sqlite and origem_json:
            raise CommandError(
                'Use apenas um: --sqlite ou --json.')

        tenant = self._tenant(options.get('tenant_id'))
        caminho = None
        if origem_json:
            caminho_json = Path(origem_json).expanduser()
            if not caminho_json.is_file():
                raise CommandError(f'JSON não encontrado: {caminho_json}')
            try:
                payload = json.loads(
                    caminho_json.read_text(encoding='utf-8'))
            except Exception as exc:
                raise CommandError(f'JSON inválido: {exc}')
            itens = (
                payload.get('rags')
                if isinstance(payload, dict) else payload
            ) or []
            rows = []
            for item in itens:
                dados = dict(item.get('rag') or item)
                proc = dict(item.get('process') or {})
                proc['partes'] = (
                    item.get('parties')
                    or proc.get('partes')
                    or []
                )
                dados['_proc_info'] = proc
                rows.append(dados)
        else:
            caminho = Path(origem_sqlite).expanduser()
            if not caminho.is_file():
                raise CommandError(f'Banco não encontrado: {caminho}')
            conn = sqlite3.connect(
                f'file:{caminho.as_posix()}?mode=ro', uri=True)
            conn.row_factory = sqlite3.Row
            try:
                cols = {
                    row['name'] for row in conn.execute(
                        'PRAGMA table_info(processes_ragexample)')
                }
                if not cols:
                    raise CommandError(
                        'A tabela processes_ragexample não existe nesse '
                        'banco.')
                rows = list(conn.execute(
                    'SELECT * FROM processes_ragexample ORDER BY id'))
            finally:
                conn.close()

        if options.get('limite'):
            rows = rows[:options['limite']]

        total = len(rows)
        importadas = 0
        atualizadas = 0
        ignoradas = 0
        ignoradas_intimacao = 0
        exemplos = []
        with transaction.atomic():
            for row in rows:
                dados = dict(row)
                seq = _json(
                    dados.get('sequencia_cumprimento'),
                    [],
                )
                if not _rag_simples(
                        seq,
                        incluir_intimacao=options[
                            'incluir_intimacao_eletronica']):
                    ignoradas += 1
                    continue
                if (dados.get('tipo_certidao') or '').strip():
                    ignoradas += 1
                    continue

                proc_info = dados.get('_proc_info')
                if not proc_info and caminho:
                    proc_info = self._processo_master(
                        caminho, dados.get('process_id'))
                if not proc_info:
                    ignoradas += 1
                    continue

                tem_intimacao = any(
                    str(p.get('tipo') or '').lower()
                    == 'intimacao_eletronica'
                    for p in seq
                )
                if (options['incluir_intimacao_eletronica']
                        and tem_intimacao
                        and not _intimacoes_alvo_eletronicas(
                            seq, proc_info.get('partes') or [])):
                    ignoradas += 1
                    ignoradas_intimacao += 1
                    continue

                proc = self._processo_local(
                    proc_info, tenant, criar=not options['dry_run'])
                existente = RAGExample.objects.filter(
                    process=proc,
                    despacho_ato=(dados.get('despacho_ato') or '')[:200],
                    despacho_observacao=(
                        dados.get('despacho_observacao') or ''),
                ).first()

                if existente and not options['atualizar']:
                    ignoradas += 1
                    continue

                campos = {
                    'despacho_ato': (
                        dados.get('despacho_ato') or 'Movimentação')[:200],
                    'despacho_observacao': (
                        dados.get('despacho_observacao') or ''),
                    'despacho_data': dados.get('despacho_data') or '',
                    'despacho_autor': dados.get('despacho_autor') or '',
                    'evento_despacho': dados.get('evento_despacho') or '',
                    'evento_peticao': dados.get('evento_peticao') or '',
                    'evento_intimacao': dados.get('evento_intimacao') or '',
                    'intimacoes': _json(dados.get('intimacoes'), []),
                    'tipo_certidao': '',
                    'tipo_localizador': dados.get('tipo_localizador') or '',
                    'localizador': dados.get('localizador') or '',
                    'tipo_conclusao': dados.get('tipo_conclusao') or '',
                    'juiz_conclusao': dados.get('juiz_conclusao') or '',
                    'seguranca_juizo': dados.get('seguranca_juizo') or '',
                    'similaridade_minima': dados.get('similaridade_minima'),
                    'cumprimentos': _json(dados.get('cumprimentos'), []),
                    'documentos': _json(dados.get('documentos'), []),
                    'frases_bloqueio': _json(dados.get('frases_bloqueio'), []),
                    'exigir_todas_frases': bool(
                        dados.get('exigir_todas_frases')),
                    'sequencia_cumprimento': seq,
                    'acoes_fluxo': [],
                    'active': True,
                }
                if existente:
                    for campo, valor in campos.items():
                        setattr(existente, campo, valor)
                    if not options['dry_run']:
                        existente.save()
                    atualizadas += 1
                else:
                    if not options['dry_run']:
                        RAGExample.objects.create(
                            process=proc, tenant=tenant, **campos)
                    importadas += 1
                if len(exemplos) < options['mostrar']:
                    exemplos.append(
                        f'  {campos["despacho_ato"][:60]} — '
                        f'{len(seq)} passo(s)')

        modo = 'SIMULAÇÃO' if options['dry_run'] else 'IMPORTAÇÃO'
        self.stdout.write(self.style.SUCCESS(
            f'{modo}: {total} lidas, {importadas} novas, '
            f'{atualizadas} atualizadas, {ignoradas} ignoradas.'))
        if ignoradas_intimacao:
            self.stdout.write(
                f'  ({ignoradas_intimacao} ignoradas porque a parte/polo '
                'da intimação não recebe por meio eletrônico)')
        if exemplos:
            self.stdout.write('Amostra:')
            self.stdout.write('\n'.join(exemplos))
        if options['dry_run']:
            self.stdout.write(
                'Nada foi gravado. Rode sem --dry-run para importar.')

    def _tenant(self, tenant_id):
        if tenant_id:
            tenant = Tenant.objects.filter(id=tenant_id).first()
            if not tenant:
                raise CommandError(f'Tenant {tenant_id} não encontrado.')
            return tenant
        tenant = Tenant.objects.first()
        if not tenant:
            raise CommandError(
                'Nenhum tenant cadastrado. Rode o seed/crie um tenant.')
        return tenant

    def _processo_master(self, caminho, process_id):
        if not process_id:
            return None
        conn = sqlite3.connect(f'file:{caminho.as_posix()}?mode=ro', uri=True)
        conn.row_factory = sqlite3.Row
        try:
            cols = {
                row['name'] for row in conn.execute(
                    'PRAGMA table_info(processes_process)')
            }
            if not cols:
                return None
            row = conn.execute(
                'SELECT * FROM processes_process WHERE id = ?',
                (process_id,),
            ).fetchone()
            if not row:
                return None
            dados = dict(row)
            return {
                'number': dados.get('number') or '',
                'number_normalized': dados.get('number_normalized') or '',
                'projudi_url': dados.get('projudi_url') or '',
                'partes': self._partes_master(caminho, process_id),
            }
        finally:
            conn.close()

    def _partes_master(self, caminho, process_id):
        conn = sqlite3.connect(f'file:{caminho.as_posix()}?mode=ro', uri=True)
        conn.row_factory = sqlite3.Row
        try:
            cols = {
                row['name'] for row in conn.execute(
                    'PRAGMA table_info(processes_party)')
            }
            if not cols:
                return []
            return [
                dict(row) for row in conn.execute(
                    'SELECT * FROM processes_party WHERE process_id = ?',
                    (process_id,),
                )
            ]
        finally:
            conn.close()

    def _processo_local(self, info, tenant, criar=True):
        numero = (info.get('number') or '').strip()
        normalizado = (
            info.get('number_normalized')
            or normalize_process_number(numero)
        )
        proc = Process.objects.filter(
            number_normalized=normalizado).first()
        if proc or not criar:
            return proc
        return Process.objects.create(
            number=numero or normalizado,
            number_normalized=normalizado,
            tenant=tenant,
            status='analyzing',
            projudi_url=info.get('projudi_url') or '',
        )

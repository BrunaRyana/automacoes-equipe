"""Banco de Teses da Rayana Advocacia.

Teses extraídas das peças do próprio escritório (escritório atual e acervo antigo) e curadas por área.
Ficam em juridico/teses/teses_<area>.json, uma lista de objetos:

  id, area, materia, titulo, enunciado, polo (autor|reu|ambos), pecas (onde cabe), quando_usar,
  argumentacao (texto-base no padrão do DNA), fundamentos_legais [], sumulas_temas [],
  jurisprudencia_citada [] (como aparece nas peças; CONFERIR antes de usar), pedidos_tipicos [],
  provas_necessarias [], riscos_contra_argumentos [], palavras_chave [], frequencia,
  ultima_utilizacao, fontes [] (caminhos das peças de origem), status (ativa|revisar|superada)

Avisos: teses_avisos.json (ao lado deste arquivo) traz fatos novos por ID, sem alterar o banco. "efeito": "superada"
tira a tese da consulta; "alerta" aparece junto dela. Sem esse arquivo a consulta para com erro, de propósito.

Uso no motor: agentes.montar_sistema() chama bloco_teses(info, dados_caso) e anexa as teses mais
pertinentes ao caso. Teses com status "superada" nunca entram no prompt.

  python -m app.juridico.teses --conferir           valida os arquivos
  python -m app.juridico.teses --buscar trabalhista "horas extras motorista"
  python -m app.juridico.teses --consultar trabalhista TRAB_REPLICA "horas extras motorista" --polo autor
                                                    as 6 melhores em JSON (agentes de .claude/agents)
  python -m app.juridico.teses --ver TRAB-020 TRAB-001   texto completo das teses (superada é recusada)

Os agentes chamam pelo caminho do arquivo, na raiz do projeto (única forma liberada no atalho do iPhone):
  .venv/bin/python SISTEMA/backend/app/juridico/teses.py --consultar ...
"""
import json
import os
import re
import sys
import unicodedata
from functools import lru_cache
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DIR_TESES = Path(os.getenv('ESC_TESES_DIR') or (AQUI / 'teses'))
ARQ_AVISOS = Path(os.getenv('ESC_TESES_AVISOS') or (AQUI / 'teses_avisos.json'))
MAX_TESES_PROMPT = int(os.getenv('ESC_MAX_TESES_PROMPT') or 6)
MIN_TESES = 400  # abaixo disso o banco está incompleto (pasta errada ou cópia pela metade)


class BancoIncompleto(ValueError):
    pass

# agente do sistema -> bancos de teses que ele consulta
BANCOS_POR_AGENTE = {
    'previdenciario': ['previdenciario'],
    'trabalhista': ['trabalhista'],
    'civel': ['civel', 'consumidor', 'familia_sucessoes'],
    'criminal': ['criminal'],
}
CAMPOS_OBRIGATORIOS = ('id', 'area', 'titulo', 'enunciado', 'argumentacao')
_STOP = set('a o as os de da do das dos e em no na nos nas por para ao aos que com se sua seu um uma ou nao '
            'mais pelo pela como ser foi sao the'.split())


def _norm(s):
    s = unicodedata.normalize('NFKD', (s or '').lower())
    return ''.join(c for c in s if not unicodedata.combining(c))


def _palavras(s):
    return {w for w in re.findall(r'[a-z0-9]{3,}', _norm(s)) if w not in _STOP}


@lru_cache(maxsize=None)
def _carregar(area, _mtime):
    p = DIR_TESES / f'teses_{area}.json'
    try:
        dados = json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    return dados.get('teses', dados) if isinstance(dados, dict) else dados


def carregar(area):
    p = DIR_TESES / f'teses_{area}.json'
    return _carregar(area, p.stat().st_mtime if p.exists() else 0)


def todas():
    out = []
    for p in sorted(DIR_TESES.glob('teses_*.json')):
        out += carregar(p.stem[len('teses_'):])
    return out


@lru_cache(maxsize=None)
def _ler_avisos(caminho, _mtime):
    av = json.loads(Path(caminho).read_text(encoding='utf-8'))['avisos']
    for i, a in av.items():
        if a['efeito'] not in ('superada', 'alerta') or not a['aviso'] or (a['efeito'] == 'alerta' and not a['marca']):
            raise ValueError(f'aviso {i} incompleto')
    return av


def avisos():
    """{id: aviso}. Arquivo ausente ou com defeito é erro: sem ele, tese superada por fato novo voltaria à consulta."""
    try:
        return _ler_avisos(str(ARQ_AVISOS), ARQ_AVISOS.stat().st_mtime)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise ValueError(f'avisos das teses não lidos ({ARQ_AVISOS.name}): {e}') from e


def superada(t):
    """Superada no próprio banco ou por fato novo registrado nos avisos."""
    return t.get('status') == 'superada' or avisos().get(t.get('id'), {}).get('efeito') == 'superada'


def alerta(t):
    """Texto do alerta da tese, com a fonte e a marca a escrever na peça. Vazio se não houver."""
    a = avisos().get(t.get('id'))
    if not a or a['efeito'] != 'alerta':
        return ''
    return f"{a['aviso']} Na peça, escreva este ponto com {a['marca']}. Fonte: {' ; '.join(a['fontes'])}"


def exigir_banco():
    """Para com erro se o banco de teses não foi achado ou está incompleto: sem ele, nenhuma peça deve ser redigida."""
    n = len(todas()) if DIR_TESES.is_dir() else 0
    if n < MIN_TESES:
        raise BancoIncompleto(f'Banco de teses não encontrado ou incompleto: {n} teses. Não redija peça sem consultar '
                              'as teses. Configure ESC_TESES_DIR.')
    return n


def _texto_busca(t):
    return ' '.join([t.get('titulo', ''), t.get('materia', ''), t.get('enunciado', ''), t.get('quando_usar', ''),
                     ' '.join(t.get('palavras_chave') or []), ' '.join(t.get('pecas') or [])])


def buscar(area_ou_agente, consulta, peca='', limite=MAX_TESES_PROMPT, polo=None):
    """Teses mais pertinentes à consulta (dados do caso). Pontua por palavras em comum, com peso extra para
    título/palavras-chave e para a peça solicitada."""
    bancos = BANCOS_POR_AGENTE.get(area_ou_agente, [area_ou_agente])
    q = _palavras(consulta)
    if not q:
        return []
    pn = _norm(peca)
    res = []
    for b in bancos:
        for t in carregar(b):
            if superada(t):
                continue
            if polo and t.get('polo') not in (None, 'ambos', polo):
                continue
            forte = _palavras(t.get('titulo', '') + ' ' + ' '.join(t.get('palavras_chave') or []))
            fraco = _palavras(_texto_busca(t))
            pts = 3 * len(q & forte) + len(q & fraco)
            if pts == 0:
                continue
            if pn and any(_norm(x) in pn or pn in _norm(x) for x in t.get('pecas') or []):
                pts += 2
            pts += min(3, int(t.get('frequencia') or 0) // 5)
            res.append((pts, t))
    res.sort(key=lambda x: -x[0])
    return [t for _, t in res[:limite]]


ACERVO_EXTERNO = 'escritorio parceiro/'  # pasta do acervo externo; a pasta do escritório anterior termina com espaço


def origem_externa(t):
    """'unica' se todas as fontes são do acervo escritório parceiro, 'parcial' se só parte delas, '' se nenhuma."""
    do_acervo = [ACERVO_EXTERNO in _norm(f) for f in t.get('fontes') or []]
    return '' if not any(do_acervo) else 'unica' if all(do_acervo) else 'parcial'


def retida(t):
    """Tese só do acervo externo fica fora da consulta até a Dra. liberar (MANTER ATIVA na planilha de revisão)."""
    return origem_externa(t) == 'unica' and not (t.get('revisado_por_dra') and t.get('status') == 'ativa')


CAMPOS_CONSULTA = ('id', 'titulo', 'status', 'fontes', 'sumulas_temas', 'jurisprudencia_citada')


def consultar(area, tipo_peca, palavras_chave, limite=6, polo=None):
    """As `limite` melhores teses para os agentes de .claude/agents, só com os campos de CAMPOS_CONSULTA.

    Usa buscar() sem mexer na pontuação; "superada" nunca entra e "revisar" entra com o status à vista.
    Superada por fato novo (teses_avisos.json) também não entra; tese com alerta traz o campo "alerta".
    Tese só do acervo escritório parceiro não entra (ver retida()); a que tem também outra fonte entra com "aviso".
    area: previdenciario | trabalhista | civel | criminal, ou um banco específico (consumidor, familia_sucessoes).
    tipo_peca: nome ("Petição inicial") ou chave da lista fechada ("PREV_INICIAL:bpc_loas").
    palavras_chave: texto ou lista. polo: 'autor' ou 'reu' (as teses de 'ambos' entram sempre).
    """
    exigir_banco()
    a = re.sub(r'[^a-z]+', '_', _norm(area)).strip('_')
    if a not in BANCOS_POR_AGENTE and not (DIR_TESES / f'teses_{a}.json').exists():
        raise ValueError(f'área "{area}" não tem banco de teses')
    if polo not in (None, 'autor', 'reu'):
        raise ValueError('polo deve ser "autor" ou "reu"')
    consulta = palavras_chave if isinstance(palavras_chave, str) else ' '.join(palavras_chave or [])
    if not _palavras(consulta):
        raise ValueError('informe as palavras-chave do caso')
    peca = tipo_peca or ''
    try:
        from .agentes import resolver
        peca = resolver(tipo_peca=peca)['peca_nome']
    except ValueError:  # nome livre, fora da lista fechada: usa como veio
        pass
    achadas = [t for t in buscar(a, consulta, peca=peca, limite=None, polo=polo) if not retida(t)][:limite]
    res = []
    for t in achadas:
        r = {c: t.get(c) for c in CAMPOS_CONSULTA}
        if origem_externa(t):
            r['aviso'] = 'Parte das fontes é do acervo escritório parceiro (outro escritório): não copiar texto.'
        if alerta(t):
            r['alerta'] = alerta(t)
        res.append(r)
    return res


def _fmt(t):
    linhas = [f"■ {t['titulo']}  [{t['id']}]",
              f"Enunciado: {t['enunciado']}"]
    if alerta(t):
        linhas.insert(1, f'ALERTA (não copiar para a peça): {alerta(t)}')
    if t.get('quando_usar'):
        linhas.append(f"Quando usar: {t['quando_usar']}")
    if t.get('fundamentos_legais'):
        linhas.append('Fundamentos legais: ' + '; '.join(t['fundamentos_legais']))
    if t.get('sumulas_temas'):
        linhas.append('Súmulas/Temas: ' + '; '.join(t['sumulas_temas']))
    if t.get('jurisprudencia_citada'):
        linhas.append('Jurisprudência já usada pelo escritório (CONFERIR na fonte antes de citar): '
                      + '; '.join(t['jurisprudencia_citada'][:4]))
    linhas.append('Argumentação-base:\n' + t['argumentacao'])
    if t.get('pedidos_tipicos'):
        linhas.append('Pedidos típicos: ' + '; '.join(t['pedidos_tipicos']))
    if t.get('provas_necessarias'):
        linhas.append('Provas necessárias: ' + '; '.join(t['provas_necessarias']))
    if t.get('riscos_contra_argumentos'):
        linhas.append('Riscos / o que a parte contrária alega: ' + '; '.join(t['riscos_contra_argumentos']))
    if t.get('status') == 'revisar':
        linhas.append('[ATENÇÃO DRA. BRUNA: tese marcada para revisão — confirmar se segue válida]')
    return '\n'.join(linhas)


def bloco_teses(info, dados_caso='', limite=MAX_TESES_PROMPT):
    """Bloco para o prompt de sistema do agente. String vazia se nada pertinente."""
    agente = (info or {}).get('area') or (info or {}).get('agente') or ''
    peca = ' '.join(x for x in [(info or {}).get('peca_nome'), (info or {}).get('variante_nome')] if x)
    achadas = [t for t in buscar(agente, ' '.join([dados_caso or '', peca]), peca=peca, limite=None)
               if not retida(t)][:limite]
    if not achadas:
        return ''
    return ('===== BANCO DE TESES DO ESCRITÓRIO =====\n'
            'Teses que o escritório já usou em casos parecidos. Use as que servem a ESTE caso, adaptando aos fatos; '
            'não copie mecanicamente. Lei, súmula e tema: conferir vigência. Jurisprudência: só cite se também '
            'vier no bloco de JURISPRUDÊNCIA VERIFICADA ou se a Dra. confirmar; caso contrário marque '
            '[CONFERIR JURISPRUDÊNCIA].\n\n' + '\n\n'.join(_fmt(t) for t in achadas))


def conferir():
    prob, ids = [], set()
    if not DIR_TESES.exists():
        return [f'pasta {DIR_TESES} não existe']
    for p in sorted(DIR_TESES.glob('teses_*.json')):
        try:
            dados = json.loads(p.read_text(encoding='utf-8'))
        except ValueError as e:
            prob.append(f'{p.name}: JSON inválido ({e})')
            continue
        lst = dados.get('teses', dados) if isinstance(dados, dict) else dados
        for i, t in enumerate(lst):
            for c in CAMPOS_OBRIGATORIOS:
                if not t.get(c):
                    prob.append(f'{p.name}[{i}] sem "{c}"')
            if t.get('id') in ids:
                prob.append(f'{p.name}: id repetido {t.get("id")}')
            ids.add(t.get('id'))
    try:
        prob += [f'{ARQ_AVISOS.name}: aviso para tese inexistente {i}' for i in avisos() if i not in ids]
    except ValueError as e:
        prob.append(str(e))
    return prob


if __name__ == '__main__':
    if not __package__:  # chamado pelo caminho do arquivo: .venv/bin/python SISTEMA/backend/app/juridico/teses.py ...
        sys.path.insert(0, str(AQUI.parents[1]))
        __package__ = 'app.juridico'
    if any(x in sys.argv for x in ('--conferir', '--buscar', '--consultar', '--ver')):
        try:
            exigir_banco()
        except BancoIncompleto as e:
            sys.exit(str(e))
    if '--conferir' in sys.argv:
        pr = conferir()
        print('\n'.join(pr) if pr else f'ok — {len(todas())} teses')
        sys.exit(1 if pr else 0)
    if len(sys.argv) >= 4 and sys.argv[1] == '--buscar':
        for t in buscar(sys.argv[2], ' '.join(sys.argv[3:])):
            print(f"{t['id']}  {t['titulo']}")
    if len(sys.argv) >= 5 and sys.argv[1] == '--consultar':
        args, polo = sys.argv[2:], None
        if '--polo' in args:
            i = args.index('--polo')
            polo = args[i + 1] if i + 1 < len(args) else ''
            del args[i:i + 2]
        try:
            print(json.dumps(consultar(args[0], args[1], ' '.join(args[2:]), polo=polo), ensure_ascii=False, indent=1))
        except ValueError as e:
            sys.exit(f'erro: {e}')
    if len(sys.argv) >= 3 and sys.argv[1] == '--ver':
        try:
            avisos()
        except ValueError as e:
            sys.exit(f'erro: {e}')
        por_id = {t['id']: t for t in todas()}
        for i in sys.argv[2:]:
            t = por_id.get(i.upper())
            if not t:
                print(f'{i}: tese não encontrada\n')
            elif superada(t):
                motivo = avisos().get(t['id'], {}).get('aviso') or t.get('observacao_status', '')
                print(f"{i}: SUPERADA, não usar. {motivo}\n")
            elif retida(t):
                print(f'{i}: RETIDA, não usar. Só tem fonte do acervo escritório parceiro; aguarda decisão da Dra.\n')
            else:
                obs = t.get('observacao_status')
                print(_fmt(t) + (f'\nObservação interna (não vai para a peça): {obs}' if obs else '') + '\n')

# -*- coding: utf-8 -*-
"""Teste offline da controladoria (motor de prazos e leitura). Processos e nomes fictícios; rede bloqueada.

    python automacoes/testes/teste_controladoria.py
"""
import os
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
for p in (RAIZ / 'SISTEMA' / 'backend', RAIZ / 'automacoes' / 'controladoria'):
    sys.path.insert(0, str(p))
sys.dont_write_bytecode = True
os.environ.update({'ESCRITORIO_TESTE': '1', 'ESC_CIDADE_ESCRITORIO': 'Extrema', 'PRAZOS_OABS': '000000/MG'})

import requests  # noqa: E402


def _sem_rede(*a, **k):
    raise AssertionError('chamada de rede no teste offline')


requests.request = requests.get = requests.post = requests.put = _sem_rede
requests.Session.request = _sem_rede

from app.controladoria_motor import prazos_tribunal as PT  # noqa: E402
from app.controladoria_motor import prazos_djen as PD  # noqa: E402
import ler_prazos as LP  # noqa: E402

FALHAS, CASOS = [], [0]


def ok(cond, nome, extra=''):
    CASOS[0] += 1
    if not cond:
        FALHAS.append(nome)
    print('  [%s] %s%s' % ('ok' if cond else 'FALHA', nome, ('  -> ' + str(extra)) if (extra and not cond) else ''))


def item(i, trib, orgao, classe, tipo, proc, texto, parte, polo='A', data='2026-11-25'):
    return {'id': i, 'data_disponibilizacao': data, 'siglaTribunal': trib, 'nomeOrgao': orgao, 'nomeClasse': classe,
            'tipoDocumento': tipo, 'tipoComunicacao': 'Intimacao', 'numeroprocessocommascara': proc, 'texto': texto,
            'link': 'https://exemplo.invalido/publicacao/%d' % i, 'meio': 'D',
            'destinatarios': [{'nome': parte, 'polo': polo}],
            'destinatarioadvogados': [{'advogado': {'nome': 'ADVOGADA FICTICIA', 'numero_oab': '000000', 'uf_oab': 'MG'}}]}


P_CIVEL = '5000001-11.2026.8.13.0251'
P_TRAB = '0010001-22.2026.5.03.0075'
P_JEF = '1000001-33.2026.4.06.3810'
P_CIENCIA = '5000002-44.2026.8.13.0251'
FIXTURE = [
    item(900001, 'TJMG', 'Vara Unica da Comarca de Extrema', 'PROCEDIMENTO COMUM CIVEL', 'Despacho', P_CIVEL,
         'Intime-se a parte autora para apresentar replica a contestacao, no prazo de 15 (quinze) dias.',
         'FULANA DE TESTE'),
    item(900002, 'TRT3', '3a Vara do Trabalho de Pouso Alegre', 'ACAO TRABALHISTA - RITO ORDINARIO', 'Sentenca', P_TRAB,
         'PODER JUDICIARIO JUSTICA DO TRABALHO 3a VARA DO TRABALHO DE POUSO ALEGRE ATOrd ' + P_TRAB +
         ' RECLAMANTE: CICLANO DE TESTE RECLAMADO: EMPRESA FICTICIA LTDA SENTENCA. Julgo PROCEDENTES EM PARTE os '
         'pedidos e condeno a reclamada ao pagamento de horas extras.', 'CICLANO DE TESTE'),
    item(900003, 'TRF6', '02a Vara Civel e JEF Adjunto de Pouso Alegre', 'PROCEDIMENTO DO JUIZADO ESPECIAL CIVEL',
         'Sentenca', P_JEF, 'SENTENCA. Ante o exposto, JULGO PROCEDENTE o pedido para condenar o INSS a conceder o '
         'beneficio de aposentadoria. Sem custas e honorarios nesta instancia.', 'BELTRANA DE TESTE'),
    item(900004, 'TJMG', 'Vara Unica da Comarca de Extrema', 'PROCEDIMENTO COMUM CIVEL', 'Certidao', P_CIENCIA,
         'Certifico que os autos foram redistribuidos. Nada mais.', 'FULANA DE TESTE'),
]
# a mesma comunicacao repetida (veio por duas OABs) nao pode virar dois cards
FIXTURE.append(dict(FIXTURE[0]))


# =====================================================================================================
print('\n1) Calendario e contagem (conferidos a mao)')
# =====================================================================================================
c = PT.calcular('2026-11-25', 8, 'TRT3', '3a Vara do Trabalho de Pouso Alegre', hoje='2026-11-25')
ok(c['publicacao'] == '2026-11-26' and c['inicio_contagem'] == '2026-11-27', 'DJEN: publicacao D+1 util, inicio D+2 util')
ok(c['termo_final'] == '2026-12-09', 'TRT3 8 dias uteis pula 08/12 (Dia da Justica)', c['termo_final'])
ok(c['vencimento_interno'] == '2026-12-07', 'interno = 2 dias antes do termo', c['vencimento_interno'])
ok('CLT art. 775' in c['fundamento'], 'fundamento trabalhista = CLT art. 775')
c = PT.calcular('2026-11-25', 15, 'TJMG', 'Vara Unica da Comarca de Extrema', hoje='2026-11-25')
ok(c['termo_final'] == '2027-01-21', 'TJMG 15 dias: 07/12 e 08/12 sem expediente + suspensao 20/12-20/01', c['termo_final'])
ok(c['vencimento_interno'] == '2027-01-19', 'TJMG interno 19/01/2027', c['vencimento_interno'])
ok('CPC art. 219' in c['fundamento'], 'fundamento civel = CPC art. 219')
ok(any('2027' in a for a in c['avisos']), 'aviso: calendario 2027 do TJMG ainda nao cadastrado')
c = PT.calcular('2026-02-12', 5, 'TJMG', 'Vara Unica da Comarca de Extrema', hoje='2026-02-12')
ok(c['inicio_contagem'] == '2026-02-19' and c['termo_final'] == '2026-02-25',
   'TJMG Carnaval + Cinzas 2026 (PC 1.798/2026) fora da contagem', (c['inicio_contagem'], c['termo_final']))
c1 = PT.calcular('2026-09-15', 5, 'TJMG', 'Vara Unica da Comarca de Extrema', hoje='2026-09-15')
c2 = PT.calcular('2026-09-15', 5, 'TJMG', '1a Vara Civel da Comarca de Pouso Alegre', hoje='2026-09-15')
ok(c1['termo_final'] == '2026-09-24' and c2['termo_final'] == '2026-09-23',
   'feriado municipal de Extrema (18/09) so vale na comarca de Extrema', (c1['termo_final'], c2['termo_final']))
c = PT.calcular('2026-11-25', 10, 'TRF6', '02a Vara Civel e JEF Adjunto de Pouso Alegre',
                'PROCEDIMENTO DO JUIZADO ESPECIAL CIVEL', hoje='2026-11-25')
ok(c['ramo'] == 'jef' and 'Lei 9.099/1995 art. 12-A' in c['fundamento'], 'JEF: Lei 9.099 art. 12-A')
ok(c['termo_final'] == '2026-12-11', 'TRF6 10 dias pula 08/12 (Lei 5.010/66, art. 62, IV)', c['termo_final'])
ok(PT.dia_util('2026-04-01', 'TRF6') is False and PT.dia_util('2026-03-31', 'TRF6') is True,
   'TRF6: quarta-feira santa e feriado (Lei 5.010/66, art. 62, II)')
ok(str(PT.vencimento_interno('2026-12-14', 'TJMG', 'pouso alegre')) == '2026-12-11',
   'interno cai no sabado -> recua para sexta')
ok(str(PT.vencimento_interno('2026-11-04', 'TRT3', 'pouso alegre')) == '2026-10-29',
   'interno cai em Finados -> recua; 30/10 tambem e feriado no TRT3 -> 29/10')
ok(str(PT.vencimento_interno('2026-09-21', 'TRT3', 'pouso alegre')) == '2026-09-17',
   'interno no aniversario de Extrema (cidade do escritorio) -> recua para 17/09')
ok(PT.calcular('2026-11-25', 5, 'TJSP', 'Foro de Teste', hoje='2026-11-25')['avisos'][0].startswith('Tribunal TJSP sem calendario'),
   'tribunal sem calendario cadastrado gera aviso (nao chuta feriado)')

# =====================================================================================================
print('\n2) Analise das publicacoes ficticias')
# =====================================================================================================
an = {it['id']: PD.analisar(it, '2026-11-25') for it in FIXTURE[:4]}
ok(an[900001]['situacao'] == 'prazo' and an[900001]['prazos'][0]['dias'] == 15, 'despacho civel: prazo de 15 dias lido do texto')
trab = {p['ato']: p for p in an[900002]['prazos']}
ok(set(trab) == {'RECURSO ORDINARIO', 'EMBARGOS DE DECLARACAO'}, 'sentenca trabalhista abre RO (8) e ED (5)', list(trab))
ok(trab['RECURSO ORDINARIO']['termo_final'] == '2026-12-09' and trab['EMBARGOS DE DECLARACAO']['termo_final'] == '2026-12-03',
   'termos do RO (09/12) e dos ED (03/12)')
jef = {p['ato']: p for p in an[900003]['prazos']}
ok('RECURSO INOMINADO' in jef and jef['RECURSO INOMINADO']['dias'] == 10, 'JEF: apelacao vira recurso inominado de 10 dias')
ok(an[900004]['situacao'] == 'ciencia' and not an[900004]['prazos'], 'certidao sem prazo = ciencia (sem card)')

print('\n3) Leitura para a equipe')
antes = {p for p in RAIZ.rglob('*') if '.git' not in p.parts and '.venv' not in p.parts}
txt = LP.relatorio(FIXTURE, date(2026, 11, 25))
ok(P_TRAB in txt and '09/12/2026' in txt and '07/12/2026' in txt, 'mostra processo, termo final e vencimento interno')
ok('4 publicacao(oes)' in txt, 'publicacao repetida conta uma vez')
ok('nada foi lançado' in txt and 'para conferencia' in txt.lower(), 'marcado para conferencia e sem lancamento')
ok({p for p in RAIZ.rglob('*') if '.git' not in p.parts and '.venv' not in p.parts} == antes, 'a leitura nao grava arquivo')

print('\n%d verificacoes. %s' % (CASOS[0], 'TUDO OK' if not FALHAS else 'FALHAS: ' + '; '.join(FALHAS)))
sys.exit(1 if FALHAS else 0)

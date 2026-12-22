# -*- coding: utf-8 -*-
"""Leitura dos prazos do DJEN para a equipe: consulta, calcula e mostra na tela. NÃO grava e NÃO lança nada.

  python automacoes/controladoria/ler_prazos.py --dias 3
  python automacoes/controladoria/ler_prazos.py --fixture publicacoes.json --hoje 2026-11-25    (sem internet)

Todo prazo sai PARA CONFERÊNCIA: a responsabilidade técnica é da advogada. Lançar prazo é com a Dra. Bruna.
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
for p in (RAIZ / 'automacoes', RAIZ / 'automacoes' / 'controladoria', RAIZ / 'SISTEMA' / 'backend'):
    sys.path.insert(0, str(p))

from comum import config  # noqa: E402  (carrega config/.env)
import djen_comunica as DJ  # noqa: E402
from app.controladoria_motor import prazos_djen as PD  # noqa: E402


def relatorio(itens, hoje):
    vistos, analises = set(), []
    for it in itens:
        if it.get('id') not in vistos:
            vistos.add(it.get('id'))
            analises.append(PD.analisar(it, hoje))
    texto = PD.texto_resumo({'dia': hoje.isoformat(), 'analises': analises}, DJ.oabs_monitoradas())
    return texto.replace('PRAZOS LANCADOS', 'PRAZOS ENCONTRADOS (nada foi lançado)')


def main():
    config.utf8_stdout()
    ap = argparse.ArgumentParser(description='Prazos do DJEN, só leitura')
    ap.add_argument('--dias', type=int, default=3)
    ap.add_argument('--hoje', help='AAAA-MM-DD (teste)')
    ap.add_argument('--fixture', help='JSON com a lista de publicações, para testar sem internet')
    a = ap.parse_args()
    hoje = date.fromisoformat(a.hoje) if a.hoje else date.today()
    itens = json.loads(Path(a.fixture).read_text('utf-8')) if a.fixture else DJ.capturar(a.dias, hoje)
    print(relatorio(itens, hoje))


if __name__ == '__main__':
    main()

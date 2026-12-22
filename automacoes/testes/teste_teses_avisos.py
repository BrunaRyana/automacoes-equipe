# -*- coding: utf-8 -*-
"""Teste offline da consulta de teses com a camada de avisos (SISTEMA/backend/app/juridico/teses_avisos.json).

Usa o banco real das 447 teses, so leitura. Com a pasta de um backup do banco, confere tambem o hash:
  .venv/bin/python automacoes/testes/teste_teses_avisos.py [pasta do backup com teses_*.json]
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "SISTEMA" / "backend"))
sys.path.insert(0, str(RAIZ / "automacoes" / "pecas"))
sys.dont_write_bytecode = True
from app.juridico import teses as T  # noqa: E402
import conferir_padrao as cp  # noqa: E402

SUPERADAS = set("CIV-006 CIV-033 CIV-087 CONS-015 CONS-049 CRIM-009 FAM-048 FAM-080 PREV-074 TRAB-076 TRAB-077 TRAB-078".split())
RETIDAS = set("CIV-041 CIV-065 CIV-067 CIV-074 CONS-002 CONS-007 CONS-008 CONS-009 CONS-013 CONS-047 CONS-050 CONS-051 "
              "CONS-052 CONS-053 CONS-055 CRIM-055 FAM-038 FAM-067 TRAB-074".split())
FATO_NOVO = {"PREV-041"}
# tese -> o que o alerta tem de citar
ALERTAS = {"TRAB-055": ["ADC 80"], "TRAB-072": ["ADC 80"], "PREV-011": ["ADC 80"], "CIV-030": ["ADC 80"], "FAM-076": ["ADC 80"],
           "TRAB-021": ["Tema 122", "EC 141/2026"], "TRAB-020": ["EC 141/2026"], "PREV-069": ["ADI 6.309"],
           "PREV-087": ["Tema 1.162"], "PREV-067": ["Tema 1.090"], "PREV-063": ["Tema 301"], "PREV-046": ["Tema 274"],
           "TRAB-062": ["Tema 215"], "PREV-050": ["Tema 187", "miserabilidade"],
           "TRAB-014": ["Lei 12.690/2012", "EC 141/2026"]}
CLI = [sys.executable, "-B", str(RAIZ / "SISTEMA/backend/app/juridico/teses.py")]
FALHAS = []


def chk(nome, cond, det=""):
    print(f"  [{'ok' if cond else 'FALHA'}] {nome}{(' - ' + str(det)[:400]) if det and not cond else ''}")
    if not cond:
        FALHAS.append(nome)


def cli(*args, **env):
    r = subprocess.run(CLI + list(args), capture_output=True, text=True, cwd=RAIZ, env={**os.environ, **env})
    return r.returncode, r.stdout + r.stderr


if __name__ == "__main__":
    todas = {t["id"]: t for t in T.todas()}
    if not todas:
        sys.exit(f"SEM TESES em {T.DIR_TESES}: baixe do Drive e aponte ESC_TESES_DIR (docs/INSTALAR_EM_OUTRA_MAQUINA.md)")
    print("\n# banco e avisos")
    chk("447 teses lidas", len(todas) == 447, len(todas))
    chk("teses.py --conferir sem problema", T.conferir() == [], T.conferir())
    chk("superadas do banco sao as 12 conhecidas", {i for i, t in todas.items() if t["status"] == "superada"} == SUPERADAS)
    chk("retidas em uso sao as 19 conhecidas", {i for i, t in todas.items() if T.retida(t) and not T.superada(t)} == RETIDAS)
    chk("avisos: so os 15 alertas e a PREV-041", set(T.avisos()) == set(ALERTAS) | FATO_NOVO, sorted(T.avisos()))

    print("\n# varredura da consulta: cada tese buscada pelo proprio titulo, sem limite, em todos os bancos e polos")
    vistas, com_alerta, errado, n = set(), {}, [], 0
    for agente, bancos in T.BANCOS_POR_AGENTE.items():
        for t in (x for b in bancos for x in T.carregar(b)):
            for polo in (None, "autor", "reu"):
                n += 1
                for r in T.consultar(agente, "", t["titulo"], limite=None, polo=polo):
                    vistas.add(r["id"])
                    if "alerta" in r:
                        com_alerta[r["id"]] = r["alerta"]
                    if ("alerta" in r) != (r["id"] in ALERTAS):
                        errado.append(r["id"])
    proibidas = SUPERADAS | RETIDAS | FATO_NOVO
    print(f"  ({n} consultas, {len(vistas)} teses diferentes devolvidas)")
    chk("nenhuma das 12 superadas aparece", not vistas & SUPERADAS, vistas & SUPERADAS)
    chk("nenhuma das 19 retidas aparece", not vistas & RETIDAS, vistas & RETIDAS)
    chk("PREV-041 nao aparece", "PREV-041" not in vistas)
    chk("todas as outras 415 aparecem", vistas == set(todas) - proibidas, sorted(set(todas) - proibidas - vistas))
    chk("alerta so e sempre nas 15 teses certas", not errado and set(com_alerta) == set(ALERTAS), sorted(set(errado)))
    for i, termos in ALERTAS.items():
        a = com_alerta.get(i, "")
        chk(f"{i}: alerta cita {', '.join(termos)}, a marca e a fonte",
            all(x in a for x in termos) and "[A CONFIRMAR:" in a and "Fonte: https://" in a and "\n" not in a, a)

    print("\n# pelo comando que os agentes usam")
    cod, s = cli("--consultar", "trabalhista", "TRAB_RECLAMACAO:verbas", "jornada empregado doméstico sem registro de horário", "--polo", "autor")
    achou = {r["id"]: r for r in json.loads(s)} if cod == 0 else {}
    chk("--consultar devolve no maximo 6 e a TRAB-021 com alerta", 0 < len(achou) <= 6 and "Tema 122" in achou.get("TRAB-021", {}).get("alerta", ""), s)
    cod, s = cli("--consultar", "previdenciario", "PREV_INICIAL:apos_incapacidade", "coeficiente 60% aposentadoria incapacidade permanente inconstitucionalidade")
    chk("--consultar com as palavras da PREV-041 nao a devolve", cod == 0 and "PREV-041" not in s, s)
    cod, s = cli("--ver", "PREV-041")
    chk("--ver PREV-041 recusa e diz o motivo", "SUPERADA" in s and "1.300" in s and "Argumentação" not in s, s)
    cod, s = cli("--ver", *sorted(ALERTAS))
    chk("--ver mostra o alerta nas 15", s.count("ALERTA (não copiar para a peça)") == len(ALERTAS), s.count("ALERTA"))
    cod, s = cli("--ver", "CIV-001")
    chk("--ver de tese sem aviso nao mostra alerta", cod == 0 and "ALERTA" not in s, s)
    b = T.bloco_teses({"area": "previdenciario", "peca_nome": "", "variante_nome": ""}, todas["PREV-041"]["titulo"], limite=None)
    chk("prompt do sistema tambem exclui a PREV-041 e leva alerta", "[PREV-041]" not in b and "ALERTA" in b)

    print("\n# arquivo de avisos ausente ou com defeito")
    with tempfile.TemporaryDirectory() as d:
        ruim = Path(d) / "ruim.json"
        ruim.write_text('{"avisos": {"PREV-041": {"efeito": "superado", "aviso": "x"}}}', "utf-8")
        for nome, arq in (("ausente", Path(d) / "nao_existe.json"), ("com defeito", ruim)):
            for args in (("--consultar", "previdenciario", "", "aposentadoria"), ("--ver", "PREV-041")):
                cod, s = cli(*args, ESC_TESES_AVISOS=str(arq))
                chk(f"{nome}: {args[0]} para com erro", cod != 0 and "avisos das teses não lidos" in s and "Traceback" not in s, s)

    print("\n# trava: banco ausente ou incompleto")
    msg = "Banco de teses não encontrado ou incompleto"
    with tempfile.TemporaryDirectory() as d:
        cod, s = cli("--consultar", "trabalhista", "", "horas extras", ESC_TESES_DIR=d)
        chk("pasta sem teses: --consultar para com o erro e 0 teses", cod != 0 and msg in s and ": 0 teses" in s and "Traceback" not in s, s)
        um = Path(d) / "teses_trabalhista.json"
        um.write_text(json.dumps({"teses": [todas["TRAB-001"]]}, ensure_ascii=False), "utf-8")
        cod, s = cli("--ver", "TRAB-001", ESC_TESES_DIR=d)
        chk("banco com 1 tese: --ver tambem para (1 teses)", cod != 0 and msg in s and ": 1 teses" in s and "Argumentação" not in s, s)
    chk("banco real passa a trava", T.MIN_TESES == 400 and T.exigir_banco() == 447)

    print("\n# DNA e conferidor")
    dna = " ".join(cp.DNA.read_text("utf-8").split())
    chk("DNA mantem a Sumula 463 (I) e traz o alerta", "463 (I) do TST [Alerta 17/12/2026: a ADC 80 do STF alterou o critério de "
        "gratuidade; conferir o acórdão antes de citar]" in dna)
    dna2 = " ".join((RAIZ / "SISTEMA/backend/app/juridico/DNA_ESCRITORIO.md").read_text("utf-8").split())
    nota = "463 (I) do TST [Alerta 17/12/2026: a ADC 80 do STF alterou o critério de gratuidade; conferir o acórdão antes de citar]"
    chk("DNA do SISTEMA traz a mesma nota, sem remover a sumula", nota in dna2 and nota in dna)
    con = cp.precedentes_do_dna()
    chk("precedentes depois do alerta continuam na lista", {("Súmula", "463"), ("OJ", "82"), ("OJ", "415"), ("Tema", "70"), ("ADC", "59")} <= con, con)
    chk("ADC 80 nao vira precedente conhecido", ("ADC", "80") not in con)
    from docx import Document
    with tempfile.TemporaryDirectory() as d:
        def conf(txt, tabela=""):
            doc = Document(); doc.add_paragraph(txt)
            if tabela:
                doc.add_table(1, 1).cell(0, 0).text = tabela
            doc.save(Path(d) / "x.docx")
            return [a for a in cp.Conferencia(Path(d) / "x.docx").rodar() if "ADC 80" in a["regra"]]
        for txt in ("Aplica-se a Súmula 463, I, do TST.", "Súmula nº 463 (I) do TST", "conforme as Súmulas 338 e 463 do TST",
                    "as Súmulas 244 (I), 338, III, 427 e 463 (I) do TST"):
            a = conf(txt)
            chk(f"conferidor pede conferencia: {txt}", len(a) == 1 and a[0]["nivel"] == "CONFERIR", a)
        chk("conferidor pega tambem em tabela", len(conf("texto", "Súmula 463, I, do TST")) == 1)
        chk("outra sumula nao dispara o alerta", not conf("Súmula 338, III, do TST, e artigo 463 da CLT"))
    for nome in ("peca-previdenciario", "peca-trabalhista", "peca-civel", "revisor-pecas"):
        x = (RAIZ / ".claude/agents" / f"{nome}.md").read_text("utf-8")
        chk(f"{nome}: linha da gratuidade", x.count("[A CONFIRMAR: conferir ADC 80 do STF]") == 1)

    if len(sys.argv) > 1:
        print("\n# teses identicas ao backup (SHA-256)")
        h = lambda p: {a.name: hashlib.sha256(a.read_bytes()).hexdigest() for a in Path(p).glob("teses_*.json")}
        atual, bk = h(T.DIR_TESES), h(sys.argv[1])
        for nome in sorted(atual | bk):
            print(f"    {nome}  {atual.get(nome, 'AUSENTE')[:16]}  backup {bk.get(nome, 'AUSENTE')[:16]}")
        chk("6 arquivos, 447 teses, iguais ao backup", len(atual) == 6 and atual == bk)
    print(f"\n{'TUDO OK' if not FALHAS else str(len(FALHAS)) + ' FALHA(S): ' + '; '.join(FALHAS)}")
    sys.exit(1 if FALHAS else 0)

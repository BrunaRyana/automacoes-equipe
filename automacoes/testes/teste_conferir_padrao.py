# -*- coding: utf-8 -*-
"""Teste offline do conferidor de padrao de pecas: uma peca ficticia correta e uma com defeitos conhecidos."""
from __future__ import annotations

import sys
import tempfile
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH as AL
from docx.shared import Cm, Pt

AUT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AUT / "pecas"))
import conferir_padrao as cp  # noqa: E402

FALHAS = []


def chk(nome, cond, det=""):
    print(f"  [{'ok' if cond else 'FALHA'}] {nome}{(' - ' + str(det)) if det and not cond else ''}")
    if not cond:
        FALHAS.append(nome)


LONGO = ("O Autor ficticio trabalhou no campo por mais de vinte anos, em regime de economia familiar, conforme os "
         "documentos juntados (DOC01 e DOC02), e a conclusao do INSS nao enfrenta esses elementos essenciais da prova. ")


def par(doc, texto, bold=False, al=AL.JUSTIFY, recuo=1.25, esp=1.5, fonte="Verdana", tam=12):
    p = doc.add_paragraph()
    r = p.add_run(texto)
    r.bold, r.font.name, r.font.size = bold, fonte, Pt(tam)
    p.alignment = al
    p.paragraph_format.line_spacing = esp
    p.paragraph_format.first_line_indent = Cm(recuo) if recuo else None
    return p


def base(margem_sup=3.0):
    d = Document()
    s = d.sections[0]
    s.top_margin, s.left_margin, s.right_margin, s.bottom_margin = Cm(margem_sup), Cm(3), Cm(2), Cm(2.5)
    return d


def peca_boa(caminho):
    d = base()
    for t in ["EXCELENTISSIMO SENHOR JUIZ FEDERAL DO JUIZADO ESPECIAL FEDERAL DE POUSO ALEGRE/MG"] + ["x" * 5] * 0:
        par(d, t, True, AL.LEFT, 0)
    for i in range(8):
        par(d, f"Linha de cabecalho {i}", False, AL.LEFT, 0)
    par(d, "I — DA GRATUIDADE DA JUSTIÇA", True, AL.LEFT, 0)
    par(d, LONGO * 2 + "Conforme decidido pelo Supremo Tribunal Federal no Tema 350 da repercussão geral, e a Súmula 47 da TNU.")
    par(d, "III.1 — Do histórico profissional", True, AL.LEFT, 0)
    par(d, LONGO * 2 + "Nos termos do artigo 59 da Lei nº 8.213/1991.")
    par(d, "Requer que as intimações sejam feitas exclusivamente em nome de BRUNA RAYANA PEREIRA NASCIMENTO DO COUTO, "
           "OAB/MG 199.975, sob pena de nulidade (artigo 272, § 5º, do CPC).")
    par(d, "Termos em que, pede deferimento.", False, AL.LEFT, 0)
    par(d, "Extrema/MG, 8 de dezembro de 2026.", False, AL.RIGHT, 0)
    par(d, "BRUNA RAYANA PEREIRA NASCIMENTO DO COUTO", True, AL.CENTER, 0)
    par(d, "OAB/MG 199.975", False, AL.CENTER, 0)
    d.save(caminho)


def peca_ruim(caminho):
    d = base(margem_sup=2.5)
    for i in range(8):
        par(d, f"Linha de cabecalho {i}", False, AL.LEFT, 0)
    par(d, "I. SÍNTESE DA CONTESTAÇÃO", True, AL.LEFT, 0)
    par(d, LONGO * 2 + "Conforme o Tema 862 do STJ e o art. 5º da Constituição.", esp=1.0, fonte="Arial", recuo=2.0, al=AL.LEFT)
    d.add_paragraph("")
    par(d, "V.1 – DAS DESPESAS ORDINÁRIAS DO AUTOR", True, AL.LEFT, 0)
    par(d, LONGO + "A Autora, por suas advogadas, vem requerer [PREENCHER: numero do beneficio] e a prova.")
    par(d, "Nestes termos, pede deferimento", False, AL.LEFT, 0)
    par(d, "Brasília/DF, 9 de dezembro de 2026.", False, AL.LEFT, 0)
    par(d, "Dra. Fulana", False, AL.CENTER, 0)
    d.save(caminho)


def rodar(caminho, **kw):
    return cp.Conferencia(caminho, **kw).rodar()


if __name__ == "__main__":
    tmp = Path(tempfile.mkdtemp(prefix="conferir_"))
    boa, ruim = tmp / "boa.docx", tmp / "ruim.docx"
    peca_boa(boa); peca_ruim(ruim)
    print("\n# peca correta")
    a = rodar(boa, protocolo=date(2026, 12, 8))
    chk("peca correta nao tem BLOQUEIA nem AJUSTAR", not [x for x in a if x["nivel"] in ("BLOQUEIA", "AJUSTAR")], a)
    chk("precedentes da lista do DNA nao geram CONFERIR", not [x for x in a if "precedente" in x["regra"]], a)
    print("\n# peca com defeitos")
    a = rodar(ruim, protocolo=date(2026, 12, 8))
    regras = " | ".join(f"{x['nivel']}: {x['regra']}" for x in a)
    for nome, trecho in [("marcador aberto bloqueia", "BLOQUEIA: marcador aberto"),
                         ("plural bloqueia", "BLOQUEIA: escritorio fala no singular"),
                         ("fecho fora do padrao", "AJUSTAR: fecho fora do padrao"),
                         ("assinatura ausente bloqueia", "BLOQUEIA: assinatura ausente"),
                         ("data posterior ao protocolo bloqueia", "BLOQUEIA: data da peca"),
                         ("data fora do padrao (Extrema/MG)", "local da data deve ser Extrema/MG"),
                         ("data a esquerda", "data deve ficar alinhada a direita"),
                         ("titulo com ponto", "titulo deve usar algarismo romano"),
                         ("subtitulo em maiusculas", "subtitulo so com a inicial"),
                         ("espacamento", "espacamento diferente de 1.5"),
                         ("fonte", "fonte diferente de Verdana"),
                         ("recuo", "recuo da primeira linha"),
                         ("justificado", "corpo nao justificado"),
                         ("margem", "margens fora do padrao"),
                         ("linha em branco", "linha(s) em branco"),
                         ("intimacao exclusiva", "falta o pedido padrao"),
                         ("precedente fora da lista", "precedente(s) fora da lista"),
                         ("art. abreviado", '"art." abreviado')]:
        chk(nome, trecho in regras, regras[:200] if trecho not in regras else "")
    chk("Tema 862 aparece na lista a conferir", any("Tema 862" in x["trecho"] for x in a))
    chk("Tema 350 (da lista) nao e apontado", not any("Tema 350" in x["trecho"] for x in a))
    a2 = rodar(ruim, protocolo=date(2026, 12, 8), exige_intimacao=False)
    chk("--sem-intimacao desliga o pedido de intimacao", not any("falta o pedido padrao" in x["regra"] for x in a2))
    print("\n# alarmes falsos corrigidos")
    d = base()
    for i in range(8):
        par(d, f"Linha de cabecalho {i}", False, AL.LEFT, 0)
    par(d, LONGO + "A Reclamada afirma, por seus advogados, que nada deve. Conforme o Tema 1.030 do STJ.")
    d.add_paragraph().add_run().add_picture(str(tmp / "img.png")) if (tmp / "img.png").exists() else None
    par(d, LONGO)
    par(d, "Termos em que, pede deferimento.", False, AL.LEFT, 0)
    par(d, "Extrema/MG, 8 de dezembro de 2026.", False, AL.RIGHT, 0)
    par(d, "BRUNA RAYANA PEREIRA NASCIMENTO DO COUTO", True, AL.CENTER, 0)
    par(d, "OAB/MG 199.975", False, AL.CENTER, 0)
    d.save(tmp / "fp.docx")
    a = rodar(tmp / "fp.docx", protocolo=date(2026, 12, 8), exige_intimacao=False)
    chk("plural da parte contraria nao bloqueia", not [x for x in a if x["nivel"] == "BLOQUEIA"], a)
    chk("plural da parte contraria vira CONFERIR", any("plural" in x["regra"] for x in a))
    chk("Tema 1.030 (com ponto) reconhecido como da lista", not any("1030" in x["trecho"] for x in a), a)
    print("\n# imagem e legenda (imagem real gerada no teste)")
    import struct, zlib
    def png(c):
        raw = b"\x00\xff\x00\x00"
        ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
        c.write_bytes(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + ch(b"IEND", b""))
    img = tmp / "img.png"; png(img)
    d = base()
    for i in range(8):
        par(d, f"Linha de cabecalho {i}", False, AL.LEFT, 0)
    par(d, LONGO)
    d.add_paragraph().add_run().add_picture(str(img))
    par(d, "Figura 1 - Print da conversa de WhatsApp juntado aos autos como prova do fato narrado nesta peca, folha 12", False, AL.CENTER, 0, tam=9)
    par(d, LONGO)
    par(d, "Termos em que, pede deferimento.", False, AL.LEFT, 0)
    par(d, "Extrema/MG, 8 de dezembro de 2026.", False, AL.RIGHT, 0)
    par(d, "BRUNA RAYANA PEREIRA NASCIMENTO DO COUTO", True, AL.CENTER, 0)
    par(d, "OAB/MG 199.975", False, AL.CENTER, 0)
    d.save(tmp / "img.docx")
    a = rodar(tmp / "img.docx", protocolo=date(2026, 12, 8), exige_intimacao=False)
    chk("legenda em corpo 9 colada a imagem nao gera 'tamanho diferente'", not any("tamanho" in x["regra"] for x in a), a)
    chk("imagem nao conta como linha em branco", not any("linha" in x["regra"] and "branco" in x["regra"] for x in a), a)
    print("\n# marcas dentro de tabela e [ATENCAO]")
    d = base()
    for i in range(8):
        par(d, f"Linha de cabecalho {i}", False, AL.LEFT, 0)
    par(d, LONGO + " [ATENCAO: conferir a data do ultimo contracheque antes de protocolar]")
    tb = d.add_table(rows=2, cols=2)
    tb.cell(0, 0).text = "Hora extra"
    tb.cell(0, 1).text = "R$ 1.000,00"
    tb.cell(1, 0).text = "Intervalo"
    tb.cell(1, 1).text = "[A CONFIRMAR: valor]"
    par(d, "Termos em que, pede deferimento.", False, AL.LEFT, 0)
    par(d, "Extrema/MG, 8 de dezembro de 2026.", False, AL.RIGHT, 0)
    par(d, "BRUNA RAYANA PEREIRA NASCIMENTO DO COUTO", True, AL.CENTER, 0)
    par(d, "OAB/MG 199.975", False, AL.CENTER, 0)
    d.save(tmp / "tab.docx")
    a = rodar(tmp / "tab.docx", protocolo=date(2026, 12, 8), exige_intimacao=False)
    chk("marca aberta dentro de tabela bloqueia", any("dentro de tabela" in x["regra"] for x in a), a)
    chk("[ATENCAO] no corpo bloqueia", any(x["nivel"] == "BLOQUEIA" and "ATEN" in x["trecho"].upper() for x in a), a)
    print(f"\n{'TUDO OK' if not FALHAS else str(len(FALHAS)) + ' FALHA(S): ' + '; '.join(FALHAS)}")
    sys.exit(1 if FALHAS else 0)

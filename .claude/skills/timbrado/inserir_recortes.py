# -*- coding: utf-8 -*-
"""Recorta trechos de PDFs (laudos, exames, documentos) e insere na peça .docx já montada no timbrado.

No texto da peça, coloque uma linha por imagem, no ponto em que ela deve aparecer:
    [[IMG:nome|Legenda da imagem]]
Monte a peça normalmente com montar_peca.py e depois rode:
    python .claude/skills/timbrado/inserir_recortes.py --docx PECA.docx --recortes recortes.json
recortes.json:
    {"nome": {"pdf": "caminho.pdf", "pagina": 1, "caixa": [x0, y0, x1, y1], "largura_cm": 14}}
caixa em frações da página (0 a 1), a partir do canto superior esquerdo. pagina começa em 1.
Em PDF com texto (peças dos autos), dá para recortar pelo texto, sem caixa:
    {"nome": {"pdf": "...", "pagina": 1, "de": "início do trecho", "ate": "fim do trecho"}}
Imagem (jpg/png) também serve como "pdf": o pymupdf abre como página única.
"""
import argparse
import io
import json
import re

import fitz  # pymupdf
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

MARCA = re.compile(r'^\s*\[\[IMG:([^|\]]+)\|?([^\]]*)\]\]\s*$')


def caixa_por_texto(p, de, ate, margem=4):
    """Caixa (frações) que vai do início do trecho `de` ao fim do trecho `ate` (PDF com camada de texto)."""
    r = p.rect
    a = p.search_for(de)
    b = p.search_for(ate) if ate else a
    if not a or not b:
        raise SystemExit('trecho não encontrado na página: %r / %r' % (de, ate))
    y0 = min(q.y0 for q in a[:1]) - margem
    y1 = max(q.y1 for q in b[-1:]) + margem
    return [0.015, max(0, y0 / r.height), 0.985, min(1, y1 / r.height)]


def recortar(pdf, pagina, caixa, dpi=170, de=None, ate=None):
    d = fitz.open(pdf)
    p = d[int(pagina) - 1]
    r = p.rect
    if caixa is None:
        caixa = caixa_por_texto(p, de, ate)
    x0, y0, x1, y1 = caixa
    clip = fitz.Rect(r.x0 + r.width * x0, r.y0 + r.height * y0, r.x0 + r.width * x1, r.y0 + r.height * y1)
    pix = p.get_pixmap(dpi=dpi, clip=clip)
    return pix.tobytes('jpeg', jpg_quality=80), pix.width, pix.height


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--docx', required=True)
    ap.add_argument('--recortes', required=True)
    ap.add_argument('--saida')
    a = ap.parse_args()
    cfg = json.load(open(a.recortes, encoding='utf-8'))
    doc = Document(a.docx)
    feitos, faltando = [], []
    for par in list(doc.paragraphs):
        m = MARCA.match(par.text or '')
        if not m:
            continue
        nome, legenda = m.group(1).strip(), m.group(2).strip()
        c = cfg.get(nome)
        if not c:
            faltando.append(nome)
            continue
        png, w, h = recortar(c['pdf'], c.get('pagina', 1), c.get('caixa'), de=c.get('de'), ate=c.get('ate'))
        largura = float(c.get('largura_cm', 14))
        altura = largura * h / w
        if altura > 18:  # não deixa a imagem passar de 18 cm de altura
            largura = largura * 18 / altura
        for r in list(par.runs):
            r._element.getparent().remove(r._element)
        par.paragraph_format.first_line_indent = Cm(0)
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        par.paragraph_format.space_after = Pt(2)
        par.add_run().add_picture(io.BytesIO(png), width=Cm(largura))
        if legenda:
            leg = par.insert_paragraph_before('')  # placeholder para manter a ordem
            leg._element.getparent().remove(leg._element)
            novo = par._element.addnext(leg._element) or leg
            leg.alignment = WD_ALIGN_PARAGRAPH.CENTER
            leg.paragraph_format.first_line_indent = Cm(0)
            leg.paragraph_format.space_after = Pt(10)
            run = leg.add_run(legenda)
            run.italic = True
            run.font.size = Pt(9)
        feitos.append(nome)
    doc.save(a.saida or a.docx)
    print('imagens inseridas:', len(feitos), feitos)
    if faltando:
        print('SEM RECORTE CONFIGURADO:', faltando)


if __name__ == '__main__':
    main()

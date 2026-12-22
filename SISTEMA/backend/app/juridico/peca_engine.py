# -*- coding: utf-8 -*-
"""Motor de peca da Rayana Advocacia: texto pela IA (agente da area + DNA + modelo da Dra.) e
formatacao no TIMBRADO.docx.

Usado por routers/peca.py (Gerar Peca e Analise de Documentos), por juridico/intake_escritorio.py
(ficha do cliente) e pela skill .claude/skills/timbrado/montar_peca.py (formatar_no_timbrado).

- gerar_texto_peca(): com area/peca/variante (ou tipo_peca='PREV_INICIAL:bpc_loas') usa o AGENTE da
  area, com a lista fechada de juridico/agentes_pecas.json; sem isso, cai no modo generico (base +
  DNA), que atende a tela antiga.
- formatar_no_timbrado(): abre juridico/modelos/TIMBRADO.docx (folha timbrada inteira no cabecalho,
  atras do texto) e escreve o corpo no padrao dos modelos da Dra.: Verdana 12, espacamento 1,5,
  justificado, recuo de 1,25 cm na primeira linha, titulos "I — DA ..." em negrito, alineas com
  recuo de 1,25 cm, DOC01 em negrito e azul, [PREENCHER] em amarelo, data a direita e assinatura
  centralizada (nome em negrito, OAB embaixo).
"""
import os
import re
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DNA = AQUI / 'DNA_ESCRITORIO.md'
TIMBRADO = Path(os.getenv('ESC_TIMBRADO_DOCX') or (AQUI / 'modelos' / 'TIMBRADO.docx'))
MODELO = os.getenv('ESC_MODELO_PECA', 'claude-opus-5-5')
FONTE = os.getenv('ESC_FONTE_PECA', 'Verdana')
TAMANHO = float(os.getenv('ESC_TAMANHO_PECA', '12'))
ENTRELINHA = float(os.getenv('ESC_ENTRELINHA_PECA', '1.5'))
RECUO_CM = float(os.getenv('ESC_RECUO_PECA_CM', '1.25'))
# margens dos modelos da Dra. (3/3/2), com a inferior em 2,5 cm para nao invadir o rodape do timbrado
MARGENS_CM = {k: float(os.getenv('ESC_MARGEM_%s_CM' % k.upper(), v))
              for k, v in (('sup', '3'), ('inf', '2.5'), ('esq', '3'), ('dir', '2'))}
ADVOGADA = os.getenv('ESC_ADVOGADA_NOME', 'BRUNA RAYANA PEREIRA NASCIMENTO DO COUTO')
OAB = os.getenv('ESC_ADVOGADA_OAB', 'OAB/MG 199.975')
AZUL_DOC = '0070C0'


def ler_dna():
    return DNA.read_text(encoding='utf-8') if DNA.exists() else ''


def _chave_anthropic():
    try:
        from dotenv import dotenv_values
        from ..config import ENV_CENTRAL
        v = dotenv_values(str(ENV_CENTRAL)) if ENV_CENTRAL.exists() else {}
    except Exception:
        v = {}
    return (v.get('ANTHROPIC_API_KEY') or os.environ.get('ANTHROPIC_API_KEY') or '').strip()


def montar_prompt(dados_caso, tipo_peca, esqueleto='', jurisprudencia=''):
    partes = ['PEÇA PEDIDA: %s' % (tipo_peca or ''), '', 'DADOS DO CASO E DOS AUTOS:', dados_caso or '']
    if esqueleto:
        partes += ['', 'ESQUELETO / ORIENTAÇÃO DA ADVOGADA (siga a ordem dos tópicos):', esqueleto]
    if jurisprudencia:
        partes += ['', 'JURISPRUDÊNCIA VERIFICADA (use só esta):', jurisprudencia]
    from datetime import date
    partes += ['', 'Data de hoje: %s.' % data_extenso(date.today())]
    return '\n'.join(partes)


def montar_sistema_peca(dados_caso='', tipo_peca='', area=None, peca=None, variante=None, modelo_ref=None,
                        incluir_amostras=True):
    """(sistema, info, modelo_usado). info=None no modo generico (tipo de peca fora da lista dos agentes)."""
    from . import agentes
    try:
        info = agentes.resolver(tipo_peca=tipo_peca, area=area, peca=peca, variante=variante)
    except ValueError:
        if area or peca or variante:
            raise
        return agentes.sistema_generico() if incluir_amostras else agentes.ler_prompt('base_redatora.md'), None, ''
    sistema, modelo_usado = agentes.montar_sistema(info, dados_caso, modelo_ref, incluir_dna=incluir_amostras)
    return sistema, info, modelo_usado


def gerar_texto_peca(dados_caso, tipo_peca, esqueleto='', jurisprudencia='', incluir_amostras=True,
                     max_tokens=16000, area=None, peca=None, variante=None, modelo_ref=None):
    """Devolve o texto puro da peca (um paragrafo por linha)."""
    sistema, info, _ = montar_sistema_peca(dados_caso, tipo_peca, area, peca, variante, modelo_ref, incluir_amostras)
    nome = info['rotulo'] if info else tipo_peca
    msg = montar_prompt(dados_caso, nome, esqueleto, jurisprudencia)
    return limpar(chamar_ia(sistema, msg, max_tokens=max_tokens))


def chamar_ia(sistema, msg, max_tokens=16000):
    """Assinatura (claude -p) ou API Anthropic; se falhar, IA de reserva. Devolve o texto bruto."""
    chave = _chave_anthropic()
    erro = None
    modo = (os.getenv('ESC_IA_PECA') or ('api' if chave else 'cli')).lower()
    if modo == 'cli':  # Claude Code da assinatura do escritorio (sem credito de API)
        try:
            return _via_cli(sistema, msg)
        except Exception as e:
            erro = e
    if chave and modo != 'cli':
        try:
            import anthropic
            cli = anthropic.Anthropic(api_key=chave)
            r = cli.messages.create(model=MODELO, max_tokens=max_tokens, system=sistema,
                                    messages=[{'role': 'user', 'content': msg}])
            return ''.join(b.text for b in r.content if getattr(b, 'type', '') == 'text')
        except Exception as e:  # sem credito, fora do ar: tenta a reserva
            erro = e
    try:
        from .. import ia_reserva
        if ia_reserva.disponivel():
            return ia_reserva.texto(sistema, [{'role': 'user', 'content': msg}], max_tokens=max_tokens,
                                    modelo=ia_reserva.MODELO_PRO)
    except Exception as e:
        erro = erro or e
    raise RuntimeError('Nenhuma IA disponivel (%s)' % (erro or 'sem ANTHROPIC_API_KEY/GEMINI_API_KEY'))


def _via_cli(sistema, msg, timeout=None):
    """claude -p com o prompt de sistema; usa a assinatura logada na maquina (CLAUDE_CODE_OAUTH_TOKEN no servidor)."""
    import shutil
    import subprocess
    exe = os.getenv('ESC_CLAUDE_BIN') or shutil.which('claude') or '/usr/local/bin/claude'
    env = dict(os.environ)
    env.pop('ANTHROPIC_API_KEY', None)
    r = subprocess.run([exe, '-p', '--model', os.getenv('ESC_MODELO_PECA_CLI', 'opus'), '--append-system-prompt',
                        sistema], input=msg, capture_output=True, text=True, encoding='utf-8',
                       env=env, timeout=timeout or int(os.getenv('ESC_TIMEOUT_PECA', '900')))
    if r.returncode or not r.stdout.strip():
        raise RuntimeError('claude -p falhou (%s): %s' % (r.returncode, (r.stderr or r.stdout)[-400:]))
    return r.stdout


def limpar(texto):
    t = (texto or '').replace('\r\n', '\n')
    t = re.sub(r'^\s*#+\s*', '', t, flags=re.M)
    t = t.replace('**', '')
    t = re.sub(r'^```\w*\s*$', '', t, flags=re.M)
    return re.sub(r'\n{3,}', '\n\n', t).strip()


MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro',
         'novembro', 'dezembro']


def data_extenso(d):
    return '%d de %s de %d' % (d.day, MESES[d.month - 1], d.year)


# ---------------------------------------------------------------- formatacao
_ENDERECAMENTO = re.compile(r'^(EXCELENT[IÍ]SSIM|ILUSTR[IÍ]SSIM|AO\s|AOS\s|À\s|AS\s|EGR[EÉ]GI|COLEND|MERIT[IÍ]SSIM)', re.I)
_PROCESSO = re.compile(r'^(Processo|Autos)\s*(n[º°o.]|número)', re.I)
_TITULO = re.compile(r'^[IVXL]+\s*[—–-]\s+\S')
_SUBTITULO = re.compile(r'^[IVXL]+(\.\d+)+\s*[—–-]\s+\S')
_ALINEA = re.compile(r'^(\[[^\]]{0,6}\]|[a-z]{1,2})\)\s')
_NUMERADO = re.compile(r'^\d{1,2}\.\s')
_PARTES = re.compile(r'^(Cliente|Área|Data|Recorrentes?|Recorrid[oa]s?(\(a\))?|Apelantes?|Apelad[oa]s?(\(a\))?|Processo de origem|Origem|'
                     r'Agravantes?|Agravad[oa]s?|Embargantes?|Embargad[oa]s?|Segurad[oa]|NB|Benefício)\s*:', re.I)
_FECHO = re.compile(r'^(Termos em que|Nestes termos|Pede deferimento)', re.I)
_DATA_LOCAL = re.compile(r"^[A-ZÀ-Ú][\wÀ-ú .'/-]{1,40}, (\d{1,2}º?|\[[^\]]+\]) de ([a-zç]+|\[[^\]]+\]) de (\d{4}|\[[^\]]+\])\.?$")
_OAB_LINHA = re.compile(r'^OAB/[A-Z]{2}\s*(n[º°o.]\s*)?\d{1,3}(\.\d{3})*$', re.I)
_TABELA = re.compile(r'\S\s*\|\s*\S.*\|')
_DESTAQUES = re.compile(r'(?P<doc>\bDOC\s?\d{2,3}\b)|(?P<marca>\[(?:PREENCHER|CONFERIR|ATENÇÃO|ATENCAO)[^\]]*\])')
_CAIXA_ALTA = re.compile(r"(?<![\wÀ-ú])((?:[A-ZÀ-Ý0-9][A-ZÀ-Ý0-9ºª().'/&-]*)(?:[ ]+(?:[–—-][ ]+)?[A-ZÀ-Ý0-9][A-ZÀ-Ý0-9ºª().'/&-]*)+)")


def _so_caixa_alta(s):
    letras = re.sub(r'[^A-Za-zÀ-ú]', '', s)
    return len(letras) > 3 and s.upper() == s


def _eh_titulo(p):  # compat: usado por quem importava daqui
    s = p.strip()
    return 3 < len(s) <= 160 and _so_caixa_alta(s) and not s.endswith((';', ','))


def _eh_rotulo(s):
    return (len(s) <= 80 and not s.endswith(('.', ';', ':', ',', '?', '!')) and ':' not in s and not _so_caixa_alta(s)
            and not _ALINEA.match(s) and not _NUMERADO.match(s) and len(s.split()) <= 10)


def _ajustar_marca_dagua(doc):
    """A folha timbrada vem como imagem no cabecalho centralizada na MARGEM; com margens assimetricas ela
    sairia deslocada. Passa a posicao para a PAGINA (centralizada), em todos os cabecalhos."""
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    vml = '{urn:schemas-microsoft-com:vml}shape'
    w10 = '{urn:schemas-microsoft-com:office:word}wrap'
    for rel in doc.part.rels.values():
        if rel.reltype not in (RT.HEADER, RT.FOOTER):
            continue
        el = rel.target_part.element
        for sh in el.iter(vml):
            st = sh.get('style') or ''
            st = re.sub(r'mso-position-horizontal-relative:\s*margin', 'mso-position-horizontal-relative:page', st)
            st = re.sub(r'mso-position-vertical-relative:\s*margin', 'mso-position-vertical-relative:page', st)
            st = re.sub(r'margin-(left|top):[^;]*;?', '', st)
            sh.set('style', st)
        for wr in el.iter(w10):
            for k in ('anchorx', 'anchory'):
                if wr.get(k) == 'margin':
                    wr.set(k, 'page')


def formatar_no_timbrado(texto, out_path, modelo=None):
    """Grava `texto` no timbrado do escritorio, no padrao do DNA/modelos da Dra. Devolve o caminho."""
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    base = Path(modelo or TIMBRADO)
    doc = Document(str(base)) if base.exists() else Document()
    corpo = doc.element.body
    for el in list(corpo):  # mantem cabecalho/rodape (sectPr), limpa o corpo do modelo
        if el.tag != qn('w:sectPr'):
            corpo.remove(el)
    for s in doc.sections:
        s.top_margin, s.bottom_margin = Cm(MARGENS_CM['sup']), Cm(MARGENS_CM['inf'])
        s.left_margin, s.right_margin = Cm(MARGENS_CM['esq']), Cm(MARGENS_CM['dir'])
    _ajustar_marca_dagua(doc)
    try:
        normal = next(st for st in doc.styles if st.type == 1 and (st.name or '').lower() == 'normal')
        normal.font.name, normal.font.size = FONTE, Pt(TAMANHO)
        normal.paragraph_format.line_spacing = ENTRELINHA
    except Exception:
        pass
    doc.core_properties.author = 'Rayana Advocacia'
    doc.core_properties.last_modified_by = 'Rayana Advocacia'

    def fonte(r, tam=None):
        r.font.name = FONTE
        r.font.size = Pt(tam or TAMANHO)
        rpr = r._element.get_or_add_rPr()
        rf = rpr.find(qn('w:rFonts'))
        if rf is None:
            rf = rpr.makeelement(qn('w:rFonts'), {})
            rpr.insert(0, rf)
        for k in ('w:ascii', 'w:hAnsi', 'w:cs', 'w:eastAsia'):
            rf.set(qn(k), FONTE)

    def escrever(p, txt, negrito=False, caixa_alta_negrito=False, tam=None):
        """Quebra o texto em runs: DOC01 negrito azul, [PREENCHER..] amarelo, nomes em CAIXA ALTA em negrito."""
        spans = []  # (ini, fim, tipo)
        for m in _DESTAQUES.finditer(txt):
            spans.append((m.start(), m.end(), 'doc' if m.group('doc') else 'marca'))
        if caixa_alta_negrito:
            for m in _CAIXA_ALTA.finditer(txt):
                trecho = m.group(1).strip(' -–—')
                if len(re.sub(r'[^A-ZÀ-Ý]', '', trecho)) < 6 or ADVOGADA in trecho or trecho.startswith('OAB'):
                    continue
                ini = m.start(1) + m.group(1).find(trecho)
                if not any(a < ini + len(trecho) and ini < b for a, b, _ in spans):
                    spans.append((ini, ini + len(trecho), 'caixa'))
        spans.sort()
        pos = 0
        pedacos = []
        for a, b, tipo in spans:
            if a > pos:
                pedacos.append((txt[pos:a], None))
            pedacos.append((txt[a:b], tipo))
            pos = b
        if pos < len(txt):
            pedacos.append((txt[pos:], None))
        for trecho, tipo in pedacos:
            r = p.add_run(trecho)
            fonte(r, tam)
            r.bold = negrito or tipo in ('doc', 'caixa')
            if tipo == 'doc':
                r.font.color.rgb = RGBColor.from_string(AZUL_DOC)
            elif tipo == 'marca':
                r.font.highlight_color = WD_COLOR_INDEX.YELLOW

    def par(txt, negrito=False, recuo=True, esq=0.0, alin=WD_ALIGN_PARAGRAPH.JUSTIFY, antes=0, depois=6,
            manter=False, caixa_alta_negrito=False):
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.alignment = alin
        pf.first_line_indent = Cm(RECUO_CM) if recuo else Cm(0)
        pf.left_indent = Cm(esq)
        pf.line_spacing = ENTRELINHA
        pf.space_before = Pt(antes)
        pf.space_after = Pt(depois)
        if manter:
            pf.keep_with_next = True
        if txt:
            escrever(p, txt, negrito, caixa_alta_negrito)
        return p

    def tabela(linhas):
        rows = [[c.strip() for c in l.strip().strip('|').split('|')] for l in linhas]
        ncol = max(len(r) for r in rows)
        t = doc.add_table(rows=len(rows), cols=ncol)
        t.style = 'Table Grid' if 'Table Grid' in [s.name for s in doc.styles] else t.style
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, r in enumerate(rows):
            for j in range(ncol):
                cel = t.cell(i, j)
                cel.text = ''
                p = cel.paragraphs[0]
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.line_spacing = 1.0
                escrever(p, r[j] if j < len(r) else '', negrito=(i == 0 or r[0].upper().startswith('TOTAL')), tam=TAMANHO - 2)
        _bordas(t)
        par('', recuo=False, depois=0)

    linhas = [l.strip() for l in limpar(texto).split('\n')]
    linhas = [l for l in linhas if l]
    estado = 'inicio'  # inicio -> cabecalho (enderecamento/processo) -> corpo
    i = 0
    ultimo_vazio = False
    while i < len(linhas):
        s = linhas[i]
        if _TABELA.search(s):
            grupo = []
            while i < len(linhas) and _TABELA.search(linhas[i]):
                if not re.fullmatch(r'[\s|:\-–—]+', linhas[i]):
                    grupo.append(linhas[i])
                i += 1
            if grupo:
                tabela(grupo)
            continue
        i += 1
        if s.upper() == ADVOGADA.upper():
            if not ultimo_vazio:
                par('', recuo=False, depois=0)
            par(s, negrito=True, recuo=False, alin=WD_ALIGN_PARAGRAPH.CENTER, depois=0, manter=True)
        elif _OAB_LINHA.match(s):
            par(s, recuo=False, alin=WD_ALIGN_PARAGRAPH.CENTER, depois=12)
        elif _DATA_LOCAL.match(s):
            par(s, recuo=False, alin=WD_ALIGN_PARAGRAPH.RIGHT, depois=6, manter=True)
        elif estado == 'inicio' and _so_caixa_alta(s):
            # enderecamento: negrito, sem recuo, espaco grande antes da qualificacao
            par(s, negrito=True, recuo=False, depois=48 if _ENDERECAMENTO.match(s) else 12)
            estado = 'cabecalho'
        elif estado in ('inicio', 'cabecalho') and _PROCESSO.match(s):
            par(s, negrito=True, recuo=False, depois=12)
            estado = 'cabecalho'
        elif estado == 'cabecalho' and len(s) > 120:
            # qualificacao / abertura: sem recuo, partes e nome da acao em negrito
            par(s, recuo=False, antes=0, depois=6, caixa_alta_negrito=True)
            estado = 'corpo'
        elif _SUBTITULO.match(s):
            par(s, negrito=True, recuo=False, antes=10, depois=6, manter=True)
            estado = 'corpo'
        elif _TITULO.match(s):
            par(s, negrito=True, recuo=False, antes=18, depois=10, manter=True)
            estado = 'corpo'
        elif _so_caixa_alta(s) and len(s) <= 220 and not s.endswith((';', ',')):
            # nome da acao em linha propria, "RAZOES DO RECURSO...", "EGREGIO TRIBUNAL..., COLENDA TURMA"
            par(s, negrito=True, recuo=False, alin=WD_ALIGN_PARAGRAPH.CENTER, antes=12, depois=12, manter=True)
            estado = 'corpo'
        elif _PARTES.match(s):
            par(s, recuo=False, depois=4)
        elif _ALINEA.match(s) or _NUMERADO.match(s):
            par(s, recuo=False, esq=RECUO_CM)
        elif _FECHO.match(s):
            par(s, depois=6, manter=True)
        elif _eh_rotulo(s) and estado == 'corpo':
            par(s, negrito=True, recuo=False, antes=6, depois=6, manter=True)
        else:
            par(s, caixa_alta_negrito=(estado == 'cabecalho'))
            estado = 'corpo'
        ultimo_vazio = False
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))
    return str(out)


def _bordas(tabela):
    from docx.oxml.ns import qn
    tbl = tabela._tbl
    tblpr = tbl.tblPr
    b = tblpr.find(qn('w:tblBorders'))
    if b is None:
        b = tblpr.makeelement(qn('w:tblBorders'), {})
        tblpr.append(b)
    for lado in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        e = b.find(qn('w:' + lado))
        if e is None:
            e = b.makeelement(qn('w:' + lado), {})
            b.append(e)
        e.set(qn('w:val'), 'single')
        e.set(qn('w:sz'), '4')
        e.set(qn('w:color'), '7F7F7F')


EXEMPLO = """EXCELENTÍSSIMO(A) SENHOR(A) DOUTOR(A) JUIZ(A) FEDERAL DO JUIZADO ESPECIAL FEDERAL CÍVEL DA SUBSEÇÃO JUDICIÁRIA DE POUSO ALEGRE/MG
FULANA DE TAL, brasileira, solteira, auxiliar de produção, nascida em [PREENCHER: data de nascimento], inscrita no CPF sob nº 000.000.000-00, residente e domiciliada em Extrema/MG, por intermédio de sua advogada, BRUNA RAYANA PEREIRA NASCIMENTO DO COUTO, OAB/MG nº 199.975, com endereço profissional na Rua Bragança, nº 256, 1º andar, Extrema/MG, e endereço eletrônico rbrayanaadv@gmail.com, onde recebe intimações, vem, respeitosamente, à presença de Vossa Excelência (DOC01 e DOC02), propor a presente AÇÃO PREVIDENCIÁRIA DE CONCESSÃO DE AUXÍLIO POR INCAPACIDADE TEMPORÁRIA, com fundamento no artigo 59 da Lei nº 8.213/1991, em face do INSTITUTO NACIONAL DO SEGURO SOCIAL – INSS, autarquia federal, pelos fatos e fundamentos a seguir expostos.
I — DA GRATUIDADE DA JUSTIÇA
A Autora requer a gratuidade da justiça, conforme declaração anexa (DOC03).
II — DOS FATOS
II.1 — Do quadro clínico
A Autora é portadora de lombalgia crônica, CID M54.5, conforme relatório de 10/10/2026 (DOC07).
Quanto à atividade habitual
1. Qual a atividade habitual da periciada?
III — DOS PEDIDOS
Diante do exposto, requer:
a) a gratuidade da justiça;
b) que as intimações sejam feitas exclusivamente em nome de BRUNA RAYANA PEREIRA NASCIMENTO DO COUTO, OAB/MG 199.975.
IV — DO VALOR DA CAUSA
Item | Base | Valor
Parcelas vencidas | 5 x R$ 1.621,00 | R$ 8.105,00
TOTAL | – | R$ 27.557,00
Termos em que, pede deferimento.
Extrema/MG, 25 de novembro de 2026.
BRUNA RAYANA PEREIRA NASCIMENTO DO COUTO
OAB/MG 199.975"""


if __name__ == '__main__':  # teste offline: so formatacao, sem IA
    import sys
    import tempfile
    from docx import Document
    from docx.shared import Cm
    destino = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.gettempdir()) / 'teste_timbrado_rayana.docx'
    out = formatar_no_timbrado(EXEMPLO, destino)
    d = Document(out)
    ps = [p for p in d.paragraphs if p.text.strip()]
    sec = d.sections[0]
    assert ps[0].runs[0].bold and ps[0].paragraph_format.first_line_indent == 0
    assert all(r.font.name == FONTE and r.font.size.pt == TAMANHO for p in ps for r in p.runs if r.text.strip())
    assert all(p.paragraph_format.line_spacing == ENTRELINHA for p in ps)
    corpo = next(p for p in ps if p.text.startswith('A Autora requer'))
    assert abs(corpo.paragraph_format.first_line_indent.cm - RECUO_CM) < 0.01
    doc03 = next(r for r in corpo.runs if r.text == 'DOC03')
    assert doc03.bold and str(doc03.font.color.rgb) == AZUL_DOC
    titulo = next(p for p in ps if p.text.startswith('I — DA'))
    assert titulo.runs[0].bold
    nome = [p for p in ps if p.text == ADVOGADA][-1]
    assert nome.alignment == 1 and nome.runs[0].bold  # centralizado
    assert not [p for p in ps if p.text == OAB][0].runs[0].bold
    assert d.tables and len(d.tables[0].rows) == 3
    assert abs(sec.left_margin.cm - MARGENS_CM['esq']) < 0.01 and abs(sec.bottom_margin.cm - MARGENS_CM['inf']) < 0.01
    assert 'imagedata' in sec.header._element.xml or 'graphic' in sec.header._element.xml, 'timbrado sem imagem no cabecalho'
    print('ok', out, len(ps), 'paragrafos')

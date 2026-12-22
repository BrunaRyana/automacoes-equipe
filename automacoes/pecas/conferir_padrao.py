# -*- coding: utf-8 -*-
"""Conferidor automatico do padrao Rayana (juridico/DNA_ESCRITORIO.md) para pecas em .docx.

Roda ANTES da revisao da Dra. Bruna (e antes do protocolo). Nao reescreve nada e nao decide merito:
so aponta, com o local, o que foge do padrao. Tres niveis:
  BLOQUEIA  -> a peca nao pode ser protocolada assim (marcador aberto, plural, sem fecho/assinatura,
               data posterior ao protocolo);
  AJUSTAR   -> desvio de padrao da casa (fonte, espacamento, margens, recuo, linhas em branco,
               titulos, data, pedido de intimacao exclusiva);
  CONFERIR  -> precedente que NAO esta na lista do DNA (secao 7): nao quer dizer errado, quer dizer
               "ninguem registrou a conferencia na fonte oficial".
Uso:
  python automacoes/pecas/conferir_padrao.py peca.docx [--protocolo AAAA-MM-DD] [--sem-intimacao] [--json]
Codigo de saida: 1 se houver BLOQUEIA (serve de trava num fluxo automatico), senao 0.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DNA = AQUI.parents[1] / "juridico" / "DNA_ESCRITORIO.md"

FONTE, TAMANHO, ESPACO = "Verdana", 12.0, 1.5
MARGENS_CM = {"superior": 3.0, "esquerda": 3.0, "direita": 2.0, "inferior": 2.5}
RECUO_CM = 1.25
MESES = {m: i + 1 for i, m in enumerate(
    "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split())}
MARCADORES = re.compile(r"\[\s*(PREENCHER|A CONFIRMAR|CONFERIR PRECEDENTE|CONFERIR|ATEN\w+)[^\]]*\]|\{\{[^}]*\}\}|REQUISITOS E APONTAMENTOS", re.I)
PLURAL = re.compile(r"\b(seus advogados|suas advogadas|nossos advogados|nossas advogadas|por seus patronos|seus patronos)\b", re.I)
FECHO = "termos em que, pede deferimento."
PRECEDENTE = re.compile(r"\b(S[úu]mulas?|Temas?|OJs?|ADIs?|ADCs?|ADPFs?|RE|REsp)\s*(?:n[ºo.]*\s*)?(\d[\d\.]*)", re.I)

# Precedente da lista do DNA que teve fato novo: continua na lista, mas a peca sempre pede conferencia.
EM_ALERTA = [(re.compile(r"\bS[úu]mulas?\s*(?:n[ºo.]*s?\s*)?(?:\d+(?:\s*\([^)]*\)|,?\s*[IVX]+\b)*\s*(?:,|\be\b)\s*)*463\b", re.I),
              "Sumula 463 (I) do TST: a ADC 80 do STF alterou o criterio de gratuidade; conferir o acordao antes de citar")]


def _cm(v):
    return round(v.cm, 2) if v is not None else None


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t.replace("\u00a0", " ")).strip()


def precedentes_do_dna() -> set[tuple[str, str]]:
    """(tipo, numero) dos precedentes que o DNA (secao 7) ja lista como conhecidos do escritorio."""
    if not DNA.exists():
        return set()
    txt = DNA.read_text("utf-8")
    sec = txt.split("## 7.", 1)[1].split("## 8.", 1)[0] if "## 7." in txt else txt
    sec = re.sub(r"\[Alerta [^\]]*\]", "", sec)  # o que so aparece num alerta nao vira precedente conhecido
    ok = set()
    for m in re.finditer(r"(S[úu]mulas?|Temas?|OJs?|ADIs?|ADCs?|RE)\s+((?:\d[\d\.]*(?:\s*\([^)]*\))?(?:,\s*|\s+e\s+)?)+)", sec):
        tipo = _tipo(m.group(1))
        for n in re.findall(r"\d[\d\.]*", re.sub(r"\([^)]*\)", "", m.group(2))):
            ok.add((tipo, n.replace(".", "")))
    return ok


def _tipo(s: str) -> str:
    s = s.lower().rstrip("s")
    s = s.replace("ú", "u")
    return {"sumula": "Súmula", "tema": "Tema", "oj": "OJ", "adi": "ADI", "adc": "ADC", "adpf": "ADPF",
            "re": "RE", "resp": "REsp"}.get(s, s)


class Conferencia:
    def __init__(self, caminho, protocolo: date | None = None, exige_intimacao: bool = True):
        from docx import Document
        self.doc = Document(str(caminho))
        self.protocolo, self.exige_intimacao = protocolo, exige_intimacao
        self.achados: list[dict] = []
        self.pars = [(i, p, _norm(p.text)) for i, p in enumerate(self.doc.paragraphs)]
        self.visuais = {i for i, p, _ in self.pars if self._so_imagem(p)}
        self.texto = [t for _, _, t in self.pars]
        self.legendas = self._achar_legendas()

    @staticmethod
    def _so_imagem(p) -> bool:
        xml = p._p.xml
        return ("<w:drawing" in xml or "<w:pict" in xml or "<mc:AlternateContent" in xml)

    @staticmethod
    def _legenda(p) -> bool:
        nome = (p.style.name or "").lower() if p.style is not None else ""
        return "caption" in nome or "legenda" in nome

    def _achar_legendas(self) -> set:
        """Legenda = estilo Caption/Legenda OU paragrafo colado a uma imagem e menor que o corpo (ex.: corpo 9)."""
        res = set()
        for i, p, t in self.pars:
            if i in self.visuais or not t:
                continue
            if self._legenda(p):
                res.add(i); continue
            if (i - 1 in self.visuais) or (i + 1 in self.visuais):
                tams = []
                for r in p.runs:
                    if r.text.strip():
                        tm = r.font.size or p.style.font.size
                        tams.append(tm.pt if tm else None)
                if tams and all(x is not None and x < TAMANHO - 0.5 for x in tams):
                    res.add(i)
        return res

    def add(self, nivel, regra, onde="", trecho=""):
        self.achados.append({"nivel": nivel, "regra": regra, "onde": onde, "trecho": trecho[:140]})

    # ---------------------------------------------------------------- formatacao
    def _fonte(self, p, run):
        nome = run.font.name or p.style.font.name or self.doc.styles["Normal"].font.name
        tam = run.font.size or p.style.font.size or self.doc.styles["Normal"].font.size
        return nome, (tam.pt if tam else None)

    def _espaco(self, p):
        v = p.paragraph_format.line_spacing
        if v is None:
            v = p.style.paragraph_format.line_spacing
        if v is None:
            v = self.doc.styles["Normal"].paragraph_format.line_spacing
        return None if v is None else (v if isinstance(v, float) else None)

    def formatacao(self):
        corpo = [(i, p, t) for i, p, t in self.pars
                 if len(t) > 80 and i not in self.visuais and i not in self.legendas]
        if not corpo:
            self.add("AJUSTAR", "peca sem texto de corpo para conferir formatacao")
            return
        fonte_ruim, tam_ruim, esp_ruim, alin_ruim, recuo_ruim = [], [], [], [], []
        for i, p, t in corpo:
            for r in p.runs:
                if not r.text.strip():
                    continue
                nome, tam = self._fonte(p, r)
                if nome and nome.lower() != FONTE.lower():
                    fonte_ruim.append((i, nome)); break
                if tam and abs(tam - TAMANHO) > 0.1:
                    tam_ruim.append((i, tam)); break
            e = self._espaco(p)
            if e is not None and abs(e - ESPACO) > 0.05:
                esp_ruim.append((i, e))
            al = p.alignment if p.alignment is not None else p.style.paragraph_format.alignment
            if al is not None and int(al) != 3 and len(t) > 200:   # 3 = JUSTIFY; enderecamento/titulos nao entram
                alin_ruim.append((i, int(al)))
            ri = _cm(p.paragraph_format.first_line_indent)
            if ri is not None and abs(ri - RECUO_CM) > 0.1 and len(t) > 200 and not re.match(r"^[a-z]\)", t):
                recuo_ruim.append((i, ri))
        n = len(corpo)
        for lista, regra in ((fonte_ruim, f"fonte diferente de {FONTE}"), (tam_ruim, f"tamanho diferente de {TAMANHO:.0f}"),
                             (esp_ruim, f"espacamento diferente de {ESPACO}"), (alin_ruim, "corpo nao justificado"),
                             (recuo_ruim, f"recuo da primeira linha diferente de {RECUO_CM} cm")):
            if lista:
                self.add("AJUSTAR", f"{regra} em {len(lista)} de {n} paragrafos de corpo",
                         "paragrafos " + ", ".join(str(i + 1) for i, _ in lista[:6]) + ("..." if len(lista) > 6 else ""),
                         "; ".join(sorted({str(v) for _, v in lista})))
        s = self.doc.sections[0]
        got = {"superior": _cm(s.top_margin), "esquerda": _cm(s.left_margin), "direita": _cm(s.right_margin),
               "inferior": _cm(s.bottom_margin)}
        dif = {k: v for k, v in got.items() if v is not None and abs(v - MARGENS_CM[k]) > 0.15}
        if dif:
            self.add("AJUSTAR", "margens fora do padrao (3 / 3 / 2 / 2,5 cm)", "secao 1",
                     ", ".join(f"{k} {v} cm" for k, v in dif.items()))
        vazios = [i for i, p, t in self.pars if not t and i not in self.visuais and i > 8 and 0 < i < len(self.pars) - 1
                  and (self.texto[i - 1] or i - 1 in self.visuais) and (self.texto[i + 1] or i + 1 in self.visuais)
                  and not (i - 1 in self.visuais or i + 1 in self.visuais)]
        if vazios:
            self.add("AJUSTAR", f"{len(vazios)} linha(s) em branco entre topicos (o espaco vem do paragrafo)",
                     "paragrafos " + ", ".join(str(i + 1) for i in vazios[:8]))

    # ---------------------------------------------------------------- estrutura
    def titulos(self):
        for i, p, t in self.pars:
            m = re.match(r"^([IVXL]+)\s*([\.\-–—:])\s*(\S.*)$", t)
            if not m or len(t) > 140 or re.match(r"^[IVXL]+\.\d", t):
                continue
            if m.group(2) != "—":
                self.add("AJUSTAR", "titulo deve usar algarismo romano + travessao longo (I — DA ...)", f"paragrafo {i + 1}", t)
            elif m.group(3).upper() != m.group(3):
                self.add("AJUSTAR", "titulo principal em CAIXA ALTA", f"paragrafo {i + 1}", t)
        for i, p, t in self.pars:
            m = re.match(r"^([IVXL]+\.\d+)\s*([\-–—\.])\s*(.+)$", t)
            if m and m.group(3).upper() == m.group(3) and len(m.group(3)) > 8:
                self.add("AJUSTAR", "subtitulo so com a inicial maiuscula (III.1 — Do historico)", f"paragrafo {i + 1}", t)

    def fecho_data_assinatura(self):
        tudo = " ".join(self.texto).lower()
        idx_fecho = next((i for i, t in enumerate(self.texto) if FECHO in t.lower()), None)
        if idx_fecho is None:
            alt = next((t for t in self.texto if re.search(r"(termos em que|nestes termos|pede deferimento)", t, re.I)), "")
            self.add("BLOQUEIA" if not alt else "AJUSTAR",
                     'fecho ausente: usar sempre "Termos em que, pede deferimento."' if not alt
                     else 'fecho fora do padrao (usar "Termos em que, pede deferimento.")', "", alt)
        if "199.975" not in tudo or "bruna rayana pereira nascimento do couto" not in tudo:
            self.add("BLOQUEIA", "assinatura ausente: BRUNA RAYANA PEREIRA NASCIMENTO DO COUTO / OAB/MG 199.975")
        datas = [(i, t) for i, t in enumerate(self.texto) if re.search(r"\d{1,2}\s+de\s+\w+\s+de\s+20\d\d", t, re.I)
                 and re.search(r"\b\w+/[A-Z]{2}\s*,", t)]
        if not datas:
            self.add("AJUSTAR", "data final ausente (Extrema/MG, data por extenso, alinhada a direita)")
        for i, t in datas[-1:]:
            if not t.startswith("Extrema/MG"):
                self.add("AJUSTAR", "local da data deve ser Extrema/MG", f"paragrafo {i + 1}", t)
            al = self.doc.paragraphs[i].alignment
            if al is None or int(al) != 2:                 # 2 = RIGHT
                self.add("AJUSTAR", "data deve ficar alinhada a direita", f"paragrafo {i + 1}", t)
            m = re.search(r"(\d{1,2})\s+de\s+(\w+)\s+de\s+(20\d\d)", t, re.I)
            if m and self.protocolo and m.group(2).lower() in MESES:
                d = date(int(m.group(3)), MESES[m.group(2).lower()], int(m.group(1)))
                if d > self.protocolo:
                    self.add("BLOQUEIA", f"data da peca ({d:%d/%m/%Y}) e POSTERIOR ao protocolo ({self.protocolo:%d/%m/%Y})",
                             f"paragrafo {i + 1}", t)
                elif d < self.protocolo:
                    self.add("CONFERIR", f"data da peca ({d:%d/%m/%Y}) difere da do protocolo ({self.protocolo:%d/%m/%Y})",
                             f"paragrafo {i + 1}", t)

    def intimacao(self):
        if not self.exige_intimacao:
            return
        tudo = " ".join(self.texto)
        ok = (re.search(r"exclusivamente", tudo, re.I) and re.search(r"sob pena de nulidade", tudo, re.I)
              and "199.975" in tudo)
        if not ok:
            self.add("AJUSTAR", 'falta o pedido padrao: "que as intimacoes sejam feitas exclusivamente em nome de BRUNA '
                     'RAYANA PEREIRA NASCIMENTO DO COUTO, OAB/MG 199.975, sob pena de nulidade" (art. 272, par. 5, CPC; '
                     'Sumula 427 do TST)')

    # ---------------------------------------------------------------- conteudo
    def _textos_de_tabelas(self):
        """Texto de todas as celulas (inclusive tabelas dentro de tabelas); marca aberta ali tambem bloqueia."""
        achados = []
        def varre(tabelas, rotulo):
            for ti, tb in enumerate(tabelas, 1):
                for r in tb.rows:
                    vistos = set()
                    for c in r.cells:
                        if id(c._tc) in vistos:
                            continue
                        vistos.add(id(c._tc))
                        achados.append((f"{rotulo}tabela {ti}", c.text))
                        if c.tables:
                            varre(c.tables, f"{rotulo}tabela {ti} > ")
        varre(self.doc.tables, "")
        return achados

    def marcadores_e_plural(self):
        for onde, t in self._textos_de_tabelas():
            for m in MARCADORES.finditer(t):
                self.add("BLOQUEIA", "marcador aberto na peca (dentro de tabela)", onde, m.group(0))
        for i, t in enumerate(self.texto):
            for m in MARCADORES.finditer(t):
                self.add("BLOQUEIA", "marcador aberto na peca", f"paragrafo {i + 1}", m.group(0))
            for m in PLURAL.finditer(t):
                nosso = re.search(r"por (seus|suas)|por interm[eé]dio de (seus|suas)|\bvem\b|requer", t[: m.end() + 80], re.I)
                parte_contraria = re.search(r"\b(r[eé]u|reclamada|requerid[oa]|executad[oa]|autarquia|inss|empresa|ex-?empregador)\b",
                                            t[max(0, m.start() - 45): m.start()], re.I)
                bloqueia = bool(nosso) and not parte_contraria and self._unica_advogada() and i < 14
                self.add("BLOQUEIA" if bloqueia else "CONFERIR",
                         'escritorio fala no singular ("por sua advogada"); ha regra especifica para assinatura dupla?'
                         if bloqueia else 'plural "advogados" no texto: confirmar que se refere a outra parte, nao ao escritorio',
                         f"paragrafo {i + 1}", t[max(0, m.start() - 30): m.end() + 30])

    def _unica_advogada(self):
        return len(set(re.findall(r"OAB/MG\s*(?:n[ºo.]*\s*)?([\d\.]+)", " ".join(self.texto)))) <= 1

    def precedentes(self):
        conhecidos = precedentes_do_dna()
        achados = Counter()
        for t in self.texto:
            for m in PRECEDENTE.finditer(t):
                achados[(_tipo(m.group(1)), m.group(2).replace(".", ""))] += 1
        fora = sorted(k for k in achados if k not in conhecidos)
        if fora:
            self.add("CONFERIR", f"{len(fora)} precedente(s) fora da lista do DNA (conferir na fonte oficial e registrar a data)",
                     "", "; ".join(f"{t} {n}" for t, n in fora)[:600])
        blocos = [(f"paragrafo {i + 1}", t) for i, t in enumerate(self.texto)] + self._textos_de_tabelas()
        for padrao, regra in EM_ALERTA:
            onde = [(o, m.group(0)) for o, t in blocos for m in [padrao.search(_norm(t))] if m]
            if onde:
                self.add("CONFERIR", regra, ", ".join(o for o, _ in onde[:6]), onde[0][1])
        art = sum(len(re.findall(r"\bart\.\s*\d", t)) for t in self.texto)
        if art:
            self.add("CONFERIR", f'{art} uso(s) de "art." abreviado; o DNA pede "artigo" por extenso (decisao pendente da Dra.)')

    def rodar(self):
        self.formatacao(); self.titulos(); self.fecho_data_assinatura(); self.intimacao()
        self.marcadores_e_plural(); self.precedentes()
        ordem = {"BLOQUEIA": 0, "AJUSTAR": 1, "CONFERIR": 2}
        self.achados.sort(key=lambda a: ordem[a["nivel"]])
        return self.achados


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("docx")
    ap.add_argument("--protocolo", help="data do protocolo AAAA-MM-DD (a data da peca nao pode ser posterior)")
    ap.add_argument("--sem-intimacao", action="store_true", help="peca que nao leva pedido de intimacao exclusiva")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    c = Conferencia(a.docx, date.fromisoformat(a.protocolo) if a.protocolo else None, not a.sem_intimacao)
    achados = c.rodar()
    if a.json:
        print(json.dumps(achados, ensure_ascii=False, indent=1))
    else:
        print(f"== {Path(a.docx).name} ==")
        for n in ("BLOQUEIA", "AJUSTAR", "CONFERIR"):
            lista = [x for x in achados if x["nivel"] == n]
            print(f"\n{n} ({len(lista)})")
            for x in lista:
                print(f"  - {x['regra']}" + (f" [{x['onde']}]" if x["onde"] else "") + (f"\n      > {x['trecho']}" if x["trecho"] else ""))
        print("\nRESULTADO:", "NAO PROTOCOLAR (ha item que bloqueia)" if any(x["nivel"] == "BLOQUEIA" for x in achados)
              else ("segue para a revisao da Dra. com ajustes" if achados else "dentro do padrao"))
    sys.exit(1 if any(x["nivel"] == "BLOQUEIA" for x in achados) else 0)


if __name__ == "__main__":
    main()

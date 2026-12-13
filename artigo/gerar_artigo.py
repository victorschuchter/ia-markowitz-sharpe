"""Gera o rascunho do artigo (Etapa 3) em .docx, no formato ABNT e na estrutura IMRaD.

Todo número do texto e das tabelas é lido dos arquivos do backtest:
  backtest/output/resultados.xlsx   (run.py)
  backtest/output/robustez.xlsx     (robustez.py)
  backtest/output/verificacao_b3.xlsx, equity_curves.csv, figuras/*.png
  backtest/ai_decisions/<modelo>/info.json
Quando novas IAs forem coletadas, basta rodar run.py, robustez.py e este script de novo.
Uso (de dentro de Ias/): python artigo/gerar_artigo.py
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

AQUI = Path(__file__).resolve().parent
BT = AQUI.parent / "backtest"
sys.path.insert(0, str(BT))
import config as C  # noqa: E402
from load_data import cdi_diario  # noqa: E402
from metrics import ledoit_wolf_teste  # noqa: E402

SAIDA = AQUI / "Artigo_Etapa3_IA_Markowitz_Sharpe.docx"
OUT = BT / "output"
MK, UN, IB = "Markowitz sem IA", "1/N (pesos iguais)", "Ibovespa"


# ---------------------------------------------------------------- números em pt-BR
def nf(x, d=2, sinal=False):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "–"
    s = f"{x:+,.{d}f}" if sinal else f"{x:,.{d}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def pct(x, d=1, sinal=False):
    return nf(x, d, sinal) + "%"


def reais_mi(x):
    return f"R$ {nf(x / 1e6, 2)} milhões"


def pval(p):
    return "< 0,001" if p < 0.001 else nf(p, 3)


# ---------------------------------------------------------------- dados
def carregar():
    R = pd.read_excel(OUT / "resultados.xlsx", sheet_name=None)
    B = pd.read_excel(OUT / "robustez.xlsx", sheet_name=None)
    V = pd.read_excel(OUT / "verificacao_b3.xlsx", sheet_name=None)
    resumo = R["Resumo"].set_index(R["Resumo"].columns[0])
    curvas = pd.read_csv(OUT / "equity_curves.csv", index_col=0, parse_dates=True)
    info = {p.parent.name: json.loads(p.read_text(encoding="utf-8")) for p in (BT / "ai_decisions").glob("*/info.json")}
    return R, B, V, resumo, curvas, info


def rotulo(grupo: str) -> str:
    modelo, modo, var = [s.strip() for s in grupo.split("|")]
    return f"{modelo.capitalize()} – {modo}" + (" (nomes reais)" if var == "real" else "")


class Dados:
    def __init__(self):
        self.R, self.B, self.V, self.resumo, self.curvas, self.info = carregar()
        idx = self.curvas.index
        self.cdi = cdi_diario(idx)
        nomes = [c[:-len(" (com custos)")] for c in self.resumo.index if c.endswith("(com custos)")]
        self.reps = {}
        for n in nomes:
            if " | rep" in n:
                self.reps.setdefault(n.rsplit(" | ", 1)[0], []).append(n)
        self.grupos = list(self.reps)
        self.anon = [g for g in self.grupos if g.endswith("anon")]
        self.mediana = {}
        for g, ns in self.reps.items():
            sh = sorted(ns, key=lambda n: self.resumo.at[f"{n} (com custos)", "sharpe_anual"])
            self.mediana[g] = sh[(len(sh) - 1) // 2]
        self.var = self.R["Variacao_IA"].set_index("grupo")
        self.testes = self.R["Testes_Sharpe"]
        self.giro = self._giro()
        self.modelos = sorted({g.split("|")[0].strip() for g in self.grupos})
        self.dias = len(self.curvas.loc[pd.Timestamp(C.INICIO_BACKTEST):]) - 1
        self.anos = self.dias / 252
        arq = OUT / "placebo.xlsx"
        self.placebo = pd.read_excel(arq, sheet_name=None) if arq.exists() else None

    def _giro(self):
        ind = self.R["Indice_abas"]
        out = {}
        for _, r in ind.iterrows():
            op = self.R[r["aba"].split(" / ")[0]]
            out[r["carteira"]] = (op["giro"].iloc[1:].mean(), op["n_acoes"].mean())
        return out

    def linha(self, nome, custo="com"):
        return self.resumo.loc[f"{nome} ({custo} custos)"] if nome != IB else self.resumo.loc[IB]

    def sharpe(self, nome, custo="com"):
        if nome in self.reps:
            return self.var.at[nome, f"sharpe_{custo}_mediana"]
        return self.linha(nome, custo)["sharpe_anual"]

    def teste(self, carteira, contra):
        t = self.testes[(self.testes["carteira"] == carteira) & (self.testes["contra"] == contra)]
        return t.iloc[0] if len(t) else None

    def lw(self, a: str, b: str):
        """Teste de Ledoit-Wolf entre duas colunas de equity_curves (com custos)."""
        ra, rb = self.curvas[a].loc[C.INICIO_BACKTEST:].pct_change().dropna(), \
            self.curvas[b].loc[C.INICIO_BACKTEST:].pct_change().dropna()
        rf = self.cdi.reindex(ra.index)
        d, p = ledoit_wolf_teste((ra - rf).to_numpy(), (rb - rf).to_numpy())
        return d * np.sqrt(252), p


# ---------------------------------------------------------------- formatação ABNT
class Artigo:
    def __init__(self):
        self.doc = Document()
        self.n_tab = self.n_fig = 0
        s = self.doc.sections[0]
        s.page_height, s.page_width = Cm(29.7), Cm(21)
        s.top_margin, s.left_margin, s.bottom_margin, s.right_margin = Cm(3), Cm(3), Cm(2), Cm(2)
        st = self.doc.styles["Normal"]
        st.font.name = "Times New Roman"
        st.font.size = Pt(12)
        st.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
        pf = st.paragraph_format
        pf.line_spacing = 1.5
        pf.space_before = pf.space_after = Pt(0)
        self._numero_pagina(s)

    def _numero_pagina(self, s):
        p = s.header.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r = p.add_run()
        for tag, txt in (("begin", None), (None, "PAGE"), ("end", None)):
            if tag:
                e = OxmlElement("w:fldChar")
                e.set(qn("w:fldCharType"), tag)
            else:
                e = OxmlElement("w:instrText")
                e.set(qn("xml:space"), "preserve")
                e.text = txt
            r._r.append(e)
        r.font.size = Pt(10)

    def par(self, texto, recuo=True, alinhar=WD_ALIGN_PARAGRAPH.JUSTIFY, tam=12, negrito=False, italico=False,
            espaco=1.5, antes=0, depois=0, recuo_esq=0, cru=False):
        """cru=True: o texto não tem marcação (* é um asterisco de verdade, não itálico)."""
        p = self.doc.add_paragraph()
        p.alignment = alinhar
        f = p.paragraph_format
        f.first_line_indent = Cm(1.25) if recuo else Cm(0)
        f.left_indent = Cm(recuo_esq)
        f.line_spacing = espaco
        f.space_before, f.space_after = Pt(antes), Pt(depois)
        if cru:
            r = p.add_run(texto)
            r.font.size, r.bold, r.italic = Pt(tam), negrito, italico
        else:
            self._runs(p, texto, tam, negrito, italico)
        return p

    @staticmethod
    def _runs(p, texto, tam, negrito=False, italico=False):
        """*itálico* dentro do texto."""
        for k, pedaco in enumerate(texto.split("*")):
            if pedaco:
                r = p.add_run(pedaco)
                r.font.size = Pt(tam)
                r.bold = negrito
                r.italic = italico or (k % 2 == 1)

    def secao(self, titulo, nivel=1):
        txt = titulo.upper() if nivel <= 2 else titulo
        self.par(txt, recuo=False, alinhar=WD_ALIGN_PARAGRAPH.LEFT, negrito=(nivel != 2), antes=18 if nivel == 1 else 12,
                 depois=12 if nivel == 1 else 6)

    def equacao(self, texto, n):
        t = self.doc.add_table(rows=1, cols=2)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        a, b = t.rows[0].cells
        a.width, b.width = Cm(14), Cm(2)
        a.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        self._runs(a.paragraphs[0], texto, 12, italico=False)
        b.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        self._runs(b.paragraphs[0], f"({n})", 12)

    def _legenda(self, rotulo, titulo):
        return self.par(f"{rotulo} – {titulo}", recuo=False, alinhar=WD_ALIGN_PARAGRAPH.CENTER, tam=10, espaco=1.0,
                        antes=12, depois=4)

    def fonte(self, texto):
        self.par(f"Fonte: {texto}", recuo=False, alinhar=WD_ALIGN_PARAGRAPH.LEFT, tam=10, espaco=1.0, antes=4, depois=12)

    def tabela(self, titulo, df: pd.DataFrame, fonte, larguras=None, nota=None):
        self.n_tab += 1
        self._legenda(f"Tabela {self.n_tab}", titulo)
        t = self.doc.add_table(rows=1, cols=len(df.columns))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for j, c in enumerate(df.columns):
            self._cel(t.rows[0].cells[j], str(c), True, j > 0)
        for _, r in df.iterrows():
            cells = t.add_row().cells
            for j, v in enumerate(r):
                self._cel(cells[j], str(v), False, j > 0)
        if larguras:
            for row in t.rows:
                for j, w in enumerate(larguras):
                    row.cells[j].width = Cm(w)
        self._bordas(t)
        if nota:
            self.par(f"Nota: {nota}", recuo=False, alinhar=WD_ALIGN_PARAGRAPH.JUSTIFY, tam=10, espaco=1.0, antes=4)
        self.fonte(fonte)
        return self.n_tab

    @staticmethod
    def _cel(cel, txt, cab, direita):
        p = cel.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if (direita or cab) else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.line_spacing = 1.0
        p.paragraph_format.first_line_indent = Cm(0)
        r = p.add_run(txt)
        r.font.size = Pt(10)
        r.bold = cab

    @staticmethod
    def _bordas(t):
        """Padrão IBGE/ABNT: traço acima e abaixo do cabeçalho e no fim; sem linhas verticais."""
        tbl = t._tbl
        pr = tbl.tblPr
        b = OxmlElement("w:tblBorders")
        for lado, val in (("top", "single"), ("bottom", "single"), ("left", "nil"), ("right", "nil"),
                          ("insideH", "nil"), ("insideV", "nil")):
            e = OxmlElement(f"w:{lado}")
            e.set(qn("w:val"), val)
            e.set(qn("w:sz"), "8")
            e.set(qn("w:color"), "000000")
            b.append(e)
        pr.append(b)
        for cel in t.rows[0].cells:
            tcPr = cel._tc.get_or_add_tcPr()
            bb = OxmlElement("w:tcBorders")
            e = OxmlElement("w:bottom")
            e.set(qn("w:val"), "single")
            e.set(qn("w:sz"), "6")
            bb.append(e)
            tcPr.append(bb)

    def figura(self, titulo, caminho, fonte, largura=16):
        self.n_fig += 1
        self._legenda(f"Figura {self.n_fig}", titulo)
        p = self.doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Cm(0)
        p.add_run().add_picture(str(caminho), width=Cm(largura))
        self.fonte(fonte)
        return self.n_fig

    def quebra(self):
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def referencia(self, texto):
        self.par(texto, recuo=False, alinhar=WD_ALIGN_PARAGRAPH.LEFT, espaco=1.0, depois=12)

    def salvar(self, caminho):
        self.doc.save(caminho)


class ArtigoMD:
    """Mesmo texto, tabelas e figuras em Markdown (README do GitHub), seguindo a estrutura ABNT:
    seções numeradas, "Tabela n –" e "Figura n –" acima, "Fonte:" abaixo, referências NBR 6023."""

    def __init__(self, raiz):
        self.raiz = Path(raiz)                  # pasta do README: caminhos de figuras ficam relativos a ela
        self.linhas = []
        self.n_tab = self.n_fig = 0
        self._lista = False

    @staticmethod
    def _esc(t):
        return t.replace("|", "\\|")

    def _add(self, s):
        if self.linhas and self.linhas[-1] == "```":
            self.linhas.append("")
        if self._lista and not s.startswith("- "):
            self.linhas.append("")
        self._lista = s.startswith("- ")
        self.linhas.append(s)
        if not self._lista:
            self.linhas.append("")

    def par(self, texto, recuo=True, alinhar=WD_ALIGN_PARAGRAPH.JUSTIFY, tam=12, negrito=False, italico=False,
            espaco=1.5, antes=0, depois=0, recuo_esq=0, cru=False):
        if cru == "codigo":
            if self.linhas and self.linhas[-1] == "```":
                self.linhas.pop()                       # junta linhas seguidas no mesmo bloco de código
                self.linhas.append(texto)
                self.linhas.append("```")
            else:
                self.linhas += ["```text", texto, "```"]
            return
        if self.linhas and self.linhas[-1] == "```":
            self.linhas.append("")
        t = texto.replace("*", "\\*") if cru else texto
        if negrito:
            t = f"**{t}**"
        if italico:
            t = f"*{t}*"
        if alinhar in (WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.RIGHT):
            lado = "center" if alinhar == WD_ALIGN_PARAGRAPH.CENTER else "right"
            h = texto
            if italico:
                h = f"<i>{h}</i>"
            if negrito:
                h = f"<b>{h}</b>"
            t = f"<p align=\"{lado}\">{h}</p>"
        elif recuo_esq:
            t = "- " + t
        self._add(t)

    def secao(self, titulo, nivel=1):
        txt = titulo.upper() if nivel <= 2 else titulo
        self._add(("## " if nivel == 1 else "### ") + txt)

    def equacao(self, texto, n):
        self._add(f"<p align=\"center\">{texto} &nbsp;&nbsp;&nbsp; ({n})</p>")

    def fonte(self, texto):
        self._add(f"<sub>Fonte: {texto}</sub>")

    def tabela(self, titulo, df, fonte, larguras=None, nota=None):
        self.n_tab += 1
        self._add(f"**Tabela {self.n_tab} – {titulo}**")
        cab = [self._esc(str(c)) for c in df.columns]
        numerica = [j > 0 and all(re.fullmatch(r"[-+−–<>\d.,%() a R$mi]*", str(v)) for v in df.iloc[:, j])
                    for j in range(len(cab))]
        out = ["| " + " | ".join(cab) + " |", "|" + "|".join("---:" if n else ":---" for n in numerica) + "|"]
        for _, r in df.iterrows():
            out.append("| " + " | ".join(self._esc(str(v)) for v in r) + " |")
        self.linhas += out + [""]
        if nota:
            self._add(f"<sub>Nota: {nota}</sub>")
        self.fonte(fonte)
        return self.n_tab

    def figura(self, titulo, caminho, fonte, largura=16):
        self.n_fig += 1
        self._add(f"**Figura {self.n_fig} – {titulo}**")
        rel = Path(caminho).resolve().relative_to(self.raiz.resolve()).as_posix()
        self._add(f"<p align=\"center\"><img src=\"{rel}\" alt=\"Figura {self.n_fig}: {titulo}\" width=\"{int(largura * 50)}\"></p>")
        self.fonte(fonte)
        return self.n_fig

    def quebra(self):
        self._add("---")

    def referencia(self, texto):
        self._add(texto)

    def texto(self):
        return "\n".join(self.linhas).rstrip() + "\n"


# ---------------------------------------------------------------- texto
REFERENCIAS = [
    "ANTHROPIC. *Claude Code*: ferramenta de programação com o modelo Claude. Versão 2.1. [S. l.]: Anthropic, 2026. Programa de computador. [conferir versão e endereço]",
    "B3 – BRASIL, BOLSA, BALCÃO. *Séries históricas de cotações (COTAHIST)*: arquivos anuais 2020 a 2026. São Paulo: B3, 2026. Disponível em: https://www.b3.com.br. Acesso em: 12 dez. 2026.",
    "BAILEY, D. H.; LÓPEZ DE PRADO, M. The deflated Sharpe ratio: correcting for selection bias, backtest overfitting, and non-normality. *The Journal of Portfolio Management*, v. 40, n. 5, p. 94-107, 2014. [referência nova: conferir]",
    "BANCO CENTRAL DO BRASIL. *Sistema Gerenciador de Séries Temporais (SGS)*: série 12 – taxa de juros CDI diária. Brasília, DF: BCB, 2026. Disponível em: https://www3.bcb.gov.br/sgspub. Acesso em: 12 dez. 2026.",
    "DEMIGUEL, V.; GARLAPPI, L.; UPPAL, R. Optimal versus naive diversification: how inefficient is the 1/N portfolio strategy? *The Review of Financial Studies*, v. 22, n. 5, p. 1915-1953, 2009. [referência nova: conferir]",
    "GLASSERMAN, P.; LIN, C. Assessing look-ahead bias in stock return predictions generated by GPT sentiment analysis. *arXiv*, 2023. Preprint arXiv:2309.17322. Disponível em: https://arxiv.org/abs/2309.17322. Acesso em: 29 nov. 2026.",
    "HANAOKA, G. P.; CARDOSO, R. T. N.; PAIVA, F. D. Modelo multiobjetivo para seleção de portfólios com restrição de cardinalidade, custo de transação e valor em risco condicional. *Tendências em Matemática Aplicada e Computacional*, v. 17, n. 3, p. 353-365, 2016. DOI: https://doi.org/10.5540/tema.2016.017.03.0353.",
    "KO, H.; LEE, J. Can ChatGPT improve investment decisions? From a portfolio management perspective. *Finance Research Letters*, v. 64, art. 105433, 2024. DOI: https://doi.org/10.1016/j.frl.2024.105433.",
    "LEDOIT, O.; WOLF, M. A well-conditioned estimator for large-dimensional covariance matrices. *Journal of Multivariate Analysis*, v. 88, n. 2, p. 365-411, 2004. [referência nova: conferir]",
    "LEDOIT, O.; WOLF, M. Robust performance hypothesis testing with the Sharpe ratio. *Journal of Empirical Finance*, v. 15, n. 5, p. 850-859, 2008.",
    "LO, A. W. The statistics of Sharpe ratios. *Financial Analysts Journal*, v. 58, n. 4, p. 36-52, 2002.",
    "LOPEZ-LIRA, A.; TANG, Y. Can ChatGPT forecast stock price movements? Return predictability and large language models. *arXiv*, 2023. Preprint, versão 6, revisada em 28 out. 2025. Disponível em: https://arxiv.org/abs/2304.07619. Acesso em: 14 nov. 2026.",
    "MARKOWITZ, H. Portfolio selection. *The Journal of Finance*, v. 7, n. 1, p. 77-91, 1952.",
    "MICHAUD, R. O. The Markowitz optimization enigma: is “optimized” optimal? *Financial Analysts Journal*, v. 45, n. 1, p. 31-42, 1989.",
    "NAVAS, R. D.; BENTES, S. R. Revisão de carteiras otimizadas: estratégia para qualquer contexto. *Revista Brasileira de Gestão de Negócios*, São Paulo, v. 23, n. 4, p. 696-713, out./dez. 2021. DOI: https://doi.org/10.7819/rbgn.v23i4.4134.",
    "NEWEY, W. K.; WEST, K. D. A simple, positive semi-definite, heteroskedasticity and autocorrelation consistent covariance matrix. *Econometrica*, v. 55, n. 3, p. 703-708, 1987. [referência nova: conferir]",
    "PELSTER, M.; VAL, J. Can ChatGPT assist in picking stocks? *Finance Research Letters*, v. 59, art. 104786, 2024. DOI: https://doi.org/10.1016/j.frl.2023.104786.",
    "ROMANKO, O.; NARAYAN, A.; KWON, R. H. ChatGPT-based investment portfolio selection. *arXiv*, 2023. Preprint arXiv:2308.06260. Disponível em: https://arxiv.org/abs/2308.06260. Acesso em: 14 nov. 2026.",
    "ROTELA JUNIOR, P.; PAMPLONA, E. O.; SALOMON, F. L. R. Otimização de portfólios: análise de eficiência. *Revista de Administração de Empresas*, São Paulo, v. 54, n. 4, p. 405-413, jul./ago. 2014. DOI: https://doi.org/10.1590/S0034-759020140406.",
    "SHARPE, W. F. Mutual fund performance. *The Journal of Business*, v. 39, n. 1, p. 119-138, 1966.",
    "SHARPE, W. F. The Sharpe ratio. *The Journal of Portfolio Management*, v. 21, n. 1, p. 49-58, 1994.",
    "ZANINI, F. A. M.; FIGUEIREDO, A. C. As teorias de carteira de Markowitz e de Sharpe: uma aplicação no mercado brasileiro de ações entre julho/95 e junho/2000. *Revista de Administração Mackenzie*, São Paulo, v. 6, n. 2, p. 38-64, 2005. DOI: https://doi.org/10.1590/1678-69712005/administracao.v6n2p38-64.",
]

UNIVERSO_APENDICE = """AALR3* ABCB4 ABEV3 AERI3* AGRO3 AGXY3* ALLD3 ALPA3 ALPA4 ALPK3 ALUP11 ALUP3 ALUP4 AMAR3 AMBP3* AMER3 ANIM3 ARML3 ASAI3 AZEV3 AZEV4 B3SA3 BAZA3 BBAS3 BBDC3 BBDC4 BBSE3 BEEF3 BEES3 BEES4 BIOM3 BLAU3 BMEB4 BMGB4 BMKS3 BMOB3 BOBR4* BPAC11 BPAC3 BPAC5 BRAP3 BRAP4 BRBI11 BRKM3* BRKM5* BRSR3 BRSR6 CAMB3 CAML3 CASH3 CBAV3 CEAB3 CEBR3 CEBR5 CEBR6 CGAS5 CGRA3 CGRA4 CLSC4 CMIG3 CMIG4 CMIN3 COCE5 COGN3 CPFE3 CPLE3 CRPG5 CSAN3 CSED3 CSMG3 CSNA3 CURY3 CVCB3 CXSE3 CYRE3 DASA3 DESK3 DEXP3 DIRR3 DMVF3 DOTZ3 EALT4 ECOR3 EGIE3 EMAE4 ENEV3 ENGI11 ENGI3 ENGI4 ENJU3 EQPA3 EQTL3 ESPA3 ETER3 EUCA4 EVEN3 EZTC3 FESA4 FHER3 FIQE3 FLRY3 FRAS3 GFSA3 GGBR3 GGBR4 GGPS3 GMAT3 GOAU3 GOAU4 GRND3 HAGA3 HAGA4 HAPV3 HBOR3 HBRE3 HBSA3 HOOT4* HYPE3 IFCM3 INEP3 INEP4 INTB3 IRBR3 ITSA3 ITSA4 ITUB3 ITUB4 JALL3 JFEN3* JHSF3 JSLG3 KEPL3 KLBN11 KLBN3 KLBN4 LAND3 LAVV3 LEVE3 LIGT3 LJQQ3 LOGG3 LOGN3 LPSB3 LREN3 LUPA3* LWSA3 MATD3 MDIA3 MDNE3 MEAL3 MELK3 MGLU3 MILS3 MLAS3 MNPR3 MOVI3 MRVE3 MTRE3 MTSA4 MULT3 MYPK3 NEOE3 NGRD3 ODPV3 OFSA3 OIBR3* OIBR4* OPCT3 ORVR3 OSXB3* PCAR3 PDGR3 PDTC3 PETR3 PETR4 PFRM3 PGMN3 PINE4 PLPL3 PMAM3* PNVL3 POMO3 POMO4 POSI3 PRIO3 PRNR3 PSSA3 PTBL3 PTNT4 QUAL3 RADL3 RAIL3 RANI3 RAPT3 RAPT4 RCSL3 RCSL4 RDOR3 RECV3 REDE3 RENT3 RNEW3 RNEW4 ROMI3 RPMG3* RSID3* RSUL4 SANB11 SANB3 SANB4 SAPR11 SAPR3 SAPR4 SBFG3 SBSP3 SCAR3 SEER3 SEQL3 SHOW3 SHUL4 SIMH3 SLCE3 SMFT3 SMTO3 SOJA3 SUZB3 TAEE11 TAEE3 TAEE4 TASA3 TASA4 TCSA3 TECN3 TELB4 TEND3 TFCO4 TGMA3 TIMS3 TOTS3 TPIS3 TRIS3 TTEN3 TUPY3 UCAS3 UGPA3 UNIP3 UNIP6 USIM3 USIM5 VALE3 VAMO3 VIVA3 VIVR3 VIVT3 VLID3 VULC3 WEGE3 WEST3 WHRL3 WHRL4 WLMM4 YDUQ3"""


def escrever(D: Dados, A: Artigo):
    B = D.B
    modelo_txt = " e ".join(m.capitalize() for m in D.modelos)
    info_c = D.info.get("claude", {})
    g_livre = next(g for g in D.anon if "livre" in g)
    g_mk = next(g for g in D.anon if "Markowitz" in g)
    g_livre_r = g_livre.replace("anon", "real")
    g_mk_r = g_mk.replace("anon", "real")
    L = {n: D.linha(n) for n in (MK, IB)}
    sh = {MK: D.sharpe(MK), IB: D.sharpe(IB), g_livre: D.sharpe(g_livre), g_mk: D.sharpe(g_mk)}
    cust = B["Custos"]
    un_base = cust[(cust["custo_%"] == C.CUSTO_TRANSACAO * 100) & (cust["carteira"] == UN)].iloc[0]
    t_h1 = D.teste(f"{MK} (com custos)", IB)
    med_mk = D.mediana[g_mk]
    med_lv = D.mediana[g_livre]
    t_h2 = D.teste(f"{med_mk} (com custos)", f"{MK} (com custos)")
    t_lv_mk = D.teste(f"{med_lv} (com custos)", f"{MK} (com custos)")
    t_lv_ib = D.teste(f"{med_lv} (com custos)", IB)
    d_h3, p_h3 = D.lw(f"{med_lv} (com custos)", f"{med_mk} (com custos)")
    pares_h3 = [D.lw(f"{a} (com custos)", f"{b} (com custos)") for a in D.reps[g_livre] for b in D.reps[g_mk]]
    v = D.var
    h4 = D.R["H4"].set_index("var").loc["anon"] if "H4" in D.R else None
    h5 = D.R["H5"].set_index("modo") if "H5" in D.R else pd.DataFrame()
    rej = D.R["Rejeicoes_IA"]
    n_rej = 0 if (len(rej) == 1 and rej.iloc[0]["carteira"] == "-") else len(rej)
    cls = D.V["Classificacao"]["classe"].value_counts()
    n_sinal, n_corr, n_pend = int(cls.sum()), int(cls.get("B", 0) + cls.get("C", 0)), int(cls.get("D", 0))
    n_tickers_b3 = len(D.V["Resumo_por_ticker"])
    corr_media = D.V["Resumo_por_ticker"]["corr_retornos_yahoo_b3"].median()
    se_sharpe = np.sqrt((1 + 0.5 * sh[MK] ** 2) / D.anos)
    sub = B["Subperiodos"]
    pos = B["PosCorte"] if "PosCorte" in B else pd.DataFrame()

    def sub_sh(periodo, carteira):
        t = sub[(sub["subperiodo"] == periodo) & (sub["carteira"] == carteira)]
        return t["sharpe_anual"].iloc[0] if len(t) else np.nan

    def sub_p(periodo, carteira, col):
        t = sub[(sub["subperiodo"] == periodo) & (sub["carteira"] == carteira)]
        return t[col].iloc[0] if len(t) else np.nan

    rl, rm = rotulo(g_livre), rotulo(g_mk)
    p1, p2 = [s[0] for s in (("2021–2023",), ("2024–2026",))]

    # ------------------------------------------------ pré-textuais
    A.par("A INTELIGÊNCIA ARTIFICIAL MONTA CARTEIRAS DE AÇÕES MELHORES? CARTEIRAS DE MARKOWITZ CONSTRUÍDAS POR "
          "MODELOS DE LINGUAGEM E AVALIADAS PELO ÍNDICE DE SHARPE NO BRASIL (2021-2026)", recuo=False,
          alinhar=WD_ALIGN_PARAGRAPH.CENTER, negrito=True, depois=6)
    A.par("Does artificial intelligence build better stock portfolios? Markowitz portfolios built by large language "
          "models and evaluated by the Sharpe ratio in Brazil (2021-2026)", recuo=False,
          alinhar=WD_ALIGN_PARAGRAPH.CENTER, italico=True, depois=12)
    A.par("Victor Schuchter Almeida¹", recuo=False, alinhar=WD_ALIGN_PARAGRAPH.RIGHT)
    A.par("Orientador: Prof. Paulo C. Coimbra²", recuo=False, alinhar=WD_ALIGN_PARAGRAPH.RIGHT, depois=12)

    resumo_txt = (
        f"Este artigo avalia se carteiras de ações montadas por modelos de linguagem de grande porte (LLMs) têm índice de "
        f"Sharpe maior do que a carteira de Markowitz sem inteligência artificial (IA) e do que o Ibovespa no Brasil, de "
        f"janeiro de 2021 a novembro de 2026, e se um eventual ganho vem da escolha das ações ou da definição dos pesos. "
        f"Em um backtest fora da amostra com R$ 1 milhão, rebalanceamento trimestral, janela de 12 meses e custo de 0,3%, "
        f"o modelo {modelo_txt} recebeu, em cada data, apenas estatísticas passadas de ações com códigos anônimos e montou "
        f"carteiras de duas formas: escolhendo ações e pesos (IA livre) ou só as ações, com pesos de Sharpe máximo (IA + "
        f"Markowitz); cada prompt foi repetido cinco vezes. Depois dos custos, o Sharpe anual foi de {nf(sh[MK])} no "
        f"Markowitz sem IA, {nf(sh[g_livre])} na IA livre, {nf(sh[g_mk])} na IA + Markowitz e {nf(sh[IB])} no Ibovespa, mas "
        f"nenhuma diferença é estatisticamente significativa pelo teste de Ledoit e Wolf (menor p-valor: "
        f"{pval(min(t_h1['p_valor'], t_h2['p_valor'], t_lv_ib['p_valor']))}). A IA não acrescentou desempenho ao método, "
        f"não produziu respostas inválidas e variou pouco entre repetições. Com os nomes reais das empresas, a IA + "
        f"Markowitz melhorou, um indício de viés de antecipação. Os testes de robustez mostram que a vantagem das "
        f"carteiras otimizadas sobre o Ibovespa depende da janela de 12 meses e se concentra em 2021-2023, enquanto a "
        f"conclusão de que a IA não melhora a otimização se mantém em todos os cenários.")
    A.secao("Resumo")
    A.par(resumo_txt, recuo=False, espaco=1.0)
    A.par("Palavras-chave: modelos de linguagem; Markowitz; índice de Sharpe; seleção de carteiras; viés de antecipação.",
          recuo=False, espaco=1.0, antes=6)
    A.secao("Abstract")
    abstract = (
        f"This article evaluates whether stock portfolios built by large language models (LLMs) achieve a higher Sharpe "
        f"ratio than a Markowitz portfolio without artificial intelligence (AI) and than the Ibovespa in Brazil, from "
        f"January 2021 to November 2026, and whether any gain comes from stock selection or from weighting. In an "
        f"out-of-sample backtest with BRL 1 million, quarterly rebalancing, a 12-month window and a 0.3% cost, the "
        f"{modelo_txt} model received, at each date, only past statistics of stocks with anonymous codes and built "
        f"portfolios in two ways: choosing stocks and weights (AI only) or stocks only, with maximum-Sharpe weights (AI + "
        f"Markowitz); each prompt was repeated five times. After costs, the annual Sharpe ratio was "
        f"{sh[MK]:.2f} for Markowitz without AI, {sh[g_livre]:.2f} for AI only, {sh[g_mk]:.2f} for AI + Markowitz and "
        f"{sh[IB]:.2f} for the Ibovespa, but no difference is statistically significant under the Ledoit-Wolf test. The AI "
        f"added no performance to the method, produced no invalid answers and varied little across repetitions. With real "
        f"company names, AI + Markowitz improved, which suggests look-ahead bias. Robustness checks show that the "
        f"advantage of optimized portfolios over the Ibovespa depends on the 12-month window and is concentrated in "
        f"2021-2023, while the finding that the AI does not improve the optimization holds in every scenario.")
    A.par(abstract, recuo=False, espaco=1.0, italico=False)
    A.par("Keywords: large language models; Markowitz; Sharpe ratio; portfolio selection; look-ahead bias.",
          recuo=False, espaco=1.0, antes=6)

    # ------------------------------------------------ 1 INTRODUÇÃO
    A.secao("1 Introdução")
    A.par("Ferramentas de inteligência artificial baseadas em modelos de linguagem, como ChatGPT, Gemini e Claude, já são "
          "usadas por muitos investidores para pedir sugestões de carteiras de ações, mas as respostas costumam vir sem "
          "medida de risco e sem comparação com o índice da bolsa. Desde Markowitz (1952), sabe-se que montar uma carteira "
          "não é só escolher boas empresas, porque o risco depende de como as ações se movem juntas. Se um modelo de "
          "linguagem é capaz de montar uma carteira melhor do que um procedimento quantitativo simples, a pergunta deixa de "
          "ser curiosidade e passa a ter consequência prática para o investidor comum.")
    A.par("A pergunta de pesquisa é: entre 2021 e 2026, carteiras de ações montadas por modelos de linguagem seguindo "
          "Markowitz têm índice de Sharpe maior do que a mesma otimização feita sem IA e do que o Ibovespa, depois dos custos "
          "de transação? E, se tiverem, o ganho vem da otimização ou do julgamento da IA? Os estudos que testaram o ChatGPT "
          "na escolha de ações e carteiras (PELSTER; VAL, 2024; KO; LEE, 2024; ROMANKO; NARAYAN; KWON, 2023) usam dados dos "
          "Estados Unidos e, em geral, não separam esses dois efeitos. Além disso, um modelo de linguagem pode “lembrar” o que "
          "aconteceu no mercado, porque esses dados estavam no seu treino (GLASSERMAN; LIN, 2023).")
    A.par("O trabalho contribui em três pontos. Primeiro, leva a comparação para o mercado brasileiro, com dados de preço "
          "conferidos com os arquivos oficiais da B3. Segundo, separa o julgamento da IA da otimização ao comparar três "
          "carteiras construídas com o mesmo universo, as mesmas restrições e os mesmos custos: a IA livre, que escolhe ações "
          "e pesos; a IA + Markowitz, em que a IA escolhe as ações e o código calcula os pesos; e o Markowitz sem IA. "
          "Terceiro, trata as limitações conhecidas dos modelos de linguagem como objeto de medida: as alucinações são "
          "barradas por um validador e contadas, a variação entre respostas é medida com cinco repetições de cada pedido e o "
          "viés de antecipação é testado pela comparação entre prompts com códigos anônimos e com os nomes reais das ações.")
    A.par(f"Nesta versão, os resultados de IA são os do modelo {modelo_txt}; a coleta do ChatGPT e do Gemini usa o mesmo "
          "procedimento e será incorporada na versão final. Além desta introdução, a seção 2 apresenta o referencial "
          "teórico e as hipóteses; a seção 3, os métodos; a seção 4, os resultados, incluindo os testes de robustez e a "
          "validação fora da amostra; a seção 5 discute os resultados à luz da literatura; e a seção 6 traz as "
          "considerações finais. A declaração de uso de IA generativa vem antes das referências.")

    # ------------------------------------------------ 2 REFERENCIAL
    A.secao("2 Referencial teórico e hipóteses")
    A.secao("2.1 A teoria de carteiras de Markowitz e o erro de estimação", 2)
    A.par("Markowitz (1952) mostra que, quando se juntam ativos com correlação menor do que um, o risco da carteira fica "
          "menor do que a média ponderada dos riscos individuais. Para cada nível de retorno esperado existe uma combinação "
          "de pesos com o menor risco possível, e o conjunto dessas combinações forma a fronteira eficiente. Com um ativo "
          "livre de risco, a melhor carteira de ações é a tangente, que maximiza o índice de Sharpe.")
    A.par("A teoria depende, porém, de retornos esperados e covariâncias que não são conhecidos. Michaud (1989) chama a "
          "otimização de “maximizadora de erros”, porque ela tende a colocar peso demais nas ações cujo retorno foi "
          "superestimado. DeMiguel, Garlappi e Uppal (2009) mostram que, com as janelas usuais, a carteira ingênua de pesos "
          "iguais (1/N) raramente perde para as versões otimizadas fora da amostra. Uma resposta ao problema é estimar a "
          "matriz de covariâncias com encolhimento: Ledoit e Wolf (2004) combinam a matriz amostral com um alvo estruturado "
          "e obtêm uma estimativa bem condicionada mesmo quando o número de ações é próximo do número de observações, como "
          "acontece aqui. Navas e Bentes (2021) mostram que o desempenho de carteiras otimizadas muda bastante conforme o "
          "modelo e o período.")
    A.par("No Brasil, Zanini e Figueiredo (2005) aplicam Markowitz às ações de 1995 a 2000 e não encontram carteiras que "
          "superem o Ibovespa de forma consistente. Rotela Junior, Pamplona e Salomon (2014) aplicam a carteira de Sharpe "
          "máximo às ações do Ibovespa, e Hanaoka, Cardoso e Paiva (2016) mostram que custos de transação e limites de "
          "cardinalidade alteram a carteira ótima, o que justifica avaliar o desempenho já com custos.")
    A.secao("2.2 O índice de Sharpe e sua inferência", 2)
    A.par("Sharpe (1966, 1994) propõe medir o retorno acima da taxa livre de risco por unidade de risco total. O índice é a "
          "própria função objetivo da carteira tangente, de modo que a mesma medida serve para montar a carteira e para "
          "avaliá-la. Como estimativa, o índice tem erro: Lo (2002) mostra que sua precisão depende do tamanho da amostra e "
          "da dependência temporal dos retornos. Para comparar dois índices, Ledoit e Wolf (2008) propõem um teste robusto a "
          "caudas pesadas e autocorrelação, baseado num estimador de covariância do tipo de Newey e West (1987). Quando "
          "muitas carteiras são comparadas, Bailey e López de Prado (2014) alertam que o maior Sharpe observado tende a ser "
          "inflado pela própria seleção.")
    A.secao("2.3 Modelos de linguagem na seleção de ações e carteiras", 2)
    A.par("Lopez-Lira e Tang (2023) encontram relação entre as avaliações do ChatGPT sobre manchetes e os retornos "
          "seguintes das ações. Pelster e Val (2024) avaliam se as recomendações do ChatGPT ajudam a escolher ações, e Ko e "
          "Lee (2024) analisam a diversificação das carteiras que ele sugere. O estudo mais próximo é o de Romanko, Narayan "
          "e Kwon (2023): o ChatGPT seleciona ações do S&P 500 e modelos de otimização definem os pesos; a seleção da IA "
          "funciona melhor quando combinada com a otimização quantitativa. Glasserman e Lin (2023) mostram que parte da "
          "capacidade de previsão de modelos como o GPT pode vir da memória do treino e propõem esconder os nomes das "
          "empresas para medir esse viés de antecipação. Não foi encontrado, na SciELO, estudo que use modelos de linguagem "
          "para montar carteiras no mercado brasileiro.")
    A.secao("2.4 Hipóteses", 2)
    A.par("A partir da literatura, o trabalho testa cinco hipóteses, todas avaliadas com custos de transação:")
    for h in ("H1: a carteira de Markowitz sem IA não supera o Ibovespa em índice de Sharpe (MICHAUD, 1989; ZANINI; "
              "FIGUEIREDO, 2005).",
              "H2: a escolha das ações pela IA não aumenta o Sharpe da otimização de Markowitz (IA + Markowitz igual ao "
              "Markowitz sem IA), apesar dos ganhos encontrados por Romanko, Narayan e Kwon (2023) nos Estados Unidos.",
              "H3: a IA livre tem Sharpe menor do que a IA + Markowitz, porque a definição dos pesos é a parte em que os "
              "modelos se saem pior (ROMANKO; NARAYAN; KWON, 2023).",
              "H4: a IA livre varia mais entre repetições do mesmo pedido do que a IA + Markowitz.",
              "H5: os resultados da IA pioram quando os nomes das empresas são escondidos e depois da data de corte do "
              "treino do modelo, o que indicaria viés de antecipação (GLASSERMAN; LIN, 2023)."):
        A.par(h, recuo=False, recuo_esq=1.25)

    # ------------------------------------------------ 3 MÉTODOS
    A.secao("3 Métodos")
    A.par("A pesquisa é quantitativa e usa um backtest. A variável independente é a forma de montar a carteira, a "
          "variável dependente é o índice de Sharpe fora da amostra e as variáveis de controle (universo, período, "
          "rebalanceamento, restrições de peso e custos) são as mesmas para todas as carteiras. Os parâmetros principais "
          "foram fixados antes de qualquer resultado e registrados no código; os testes de robustez apenas medem a "
          "sensibilidade a eles.")
    A.secao("3.1 Dados e verificação", 2)
    A.par(f"Os preços diários ajustados por proventos vêm do Yahoo Finance e o histórico de 2020, usado só para estimar a "
          f"primeira carteira, foi baixado da mesma fonte. Os dados foram conferidos com os arquivos oficiais de cotações "
          f"históricas da B3 (COTAHIST) de 2020 a 2026 e com os eventos corporativos divulgados pela B3. A comparação foi "
          f"feita em retornos diários, e não em níveis de preço: para as {n_tickers_b3} ações conferidas, a correlação "
          f"mediana entre os retornos do Yahoo e os da B3 é {nf(corr_media, 3)}. Os {n_sinal} dias com diferença relevante "
          f"foram classificados em quatro classes (Tabela 1). Nos {n_corr} dias em que o erro estava no Yahoo, o retorno foi "
          f"substituído pelo da B3; os {n_pend} casos ambíguos não foram corrigidos e ficam registrados para decisão manual. "
          f"A taxa livre de risco é o CDI diário do Banco Central (série 12 do SGS), e o Ibovespa vem do Yahoo Finance.")
    cl = pd.DataFrame([
        ["A", "Confere com a B3", int(cls.get("A", 0)), "mantido"],
        ["B", "Salto só no Yahoo", int(cls.get("B", 0)), "retorno da B3"],
        ["C", "Evento da B3 não ajustado pelo Yahoo", int(cls.get("C", 0)), "retorno da B3 ajustado"],
        ["D", "Ambíguo", int(cls.get("D", 0)), "não corrigido"],
    ], columns=["Classe", "Situação", "Dias", "Tratamento"])
    A.tabela("Verificação dos retornos diários do Yahoo Finance com a B3", cl,
             "elaborado pelo autor com dados do Yahoo Finance e do COTAHIST (B3), 2020 a 2026.", [1.6, 6.5, 1.8, 4.5])
    A.secao("3.2 Universo de ações", 2)
    A.par(f"O ponto de partida são as ações à vista da B3 negociadas em pelo menos 90% dos pregões de 2021 a 2026 "
          f"(Apêndice A). Em cada data de rebalanceamento, o universo investível usa só a janela de 12 meses anterior: a "
          f"ação precisa ter preço em toda a janela, negócios em pelo menos {pct(C.LIQUIDEZ_MIN * 100, 0)} dos pregões e "
          f"fechamento nominal de pelo menos R$ {nf(C.PRECO_MIN, 2)} na véspera. As empresas em recuperação judicial "
          f"permanecem no universo principal e são excluídas num teste de robustez. O pré-artigo previa limitar o universo "
          f"às ações do Ibovespa em cada data; como a composição histórica do índice não estava disponível de forma "
          f"reproduzível, esse filtro não foi aplicado, o que é discutido como limitação na seção 5.")
    A.secao("3.3 Desenho do backtest e validação fora da amostra", 2)
    A.par(f"O capital inicial de R$ {nf(C.CAPITAL_INICIAL, 0)} é aplicado em 4 de janeiro de 2021 e as carteiras são "
          f"rebalanceadas no primeiro pregão de cada trimestre, num total de 24 datas até outubro de 2026, com avaliação até "
          f"{D.curvas.index[-1]:%d/%m/%Y} ({nf(D.dias, 0)} pregões). Em cada data t, a decisão usa apenas preços até t-1 e é "
          f"executada no fechamento de t, de modo que todo o desempenho é medido fora da amostra (walk-forward); testes "
          f"automatizados verificam que nenhuma estratégia recebe preços futuros. A janela de estimação é fixa, com os "
          f"últimos 12 meses de retornos diários; a primeira carteira usa janeiro a dezembro de 2020. Frações de ações são "
          f"permitidas e o caixa residual rende o CDI.")
    A.par("Além do caráter walk-forward do backtest inteiro, a validação fora da amostra tem duas partes. A amostra foi "
          f"dividida em {p1} (desenvolvimento) e {p2} (confirmação), e as métricas e testes foram recalculados em cada trecho. "
          f"Para o viés de antecipação, as datas foram separadas antes e depois da data de corte do conhecimento do modelo "
          f"({', '.join(f'{m.capitalize()}: {pd.Timestamp(d):%d/%m/%Y}' for m, d in C.IA_CORTE.items())}); depois dessa data, "
          f"o modelo não pode ter visto os preços no treino.")
    A.secao("3.4 Otimização de Markowitz", 2)
    A.par("Nas carteiras IA + Markowitz e Markowitz sem IA, os pesos maximizam o índice de Sharpe esperado:")
    A.equacao("max (wᵀμ − r_f) / √(wᵀΣw)   sujeito a   Σᵢ wᵢ = 1  e  0 ≤ wᵢ ≤ w_max", 1)
    A.par(f"em que w é o vetor de pesos, μ o vetor de retornos médios diários na janela, Σ a matriz de covariâncias, r_f o "
          f"CDI médio diário na janela e w_max = {pct(C.PESO_MAX * 100, 0)}. A covariância é estimada com o encolhimento de "
          f"Ledoit e Wolf (2004) em direção à identidade escalada, porque o número de ações do universo é da ordem do número "
          f"de retornos da janela e a matriz amostral fica mal condicionada; a matriz amostral prevista no pré-artigo é "
          f"usada num teste de robustez. O problema é resolvido por programação quadrática sequencial (SLSQP) com cinco "
          f"pontos de partida e semente fixa. A Figura 1 mostra a fronteira eficiente da primeira carteira.")
    fr = sorted(OUT.glob("fronteira_*.png"))
    if fr:
        A.figura("Fronteira eficiente e carteira de Sharpe máximo na primeira data (04/01/2021)", fr[0],
                 "elaborado pelo autor com dados do Yahoo Finance, da B3 e do Banco Central (2020).", 15)
    A.secao("3.5 Carteiras montadas pela IA", 2)
    A.par(f"Em cada data, o modelo recebe uma tabela com as ações do universo identificadas por códigos anônimos (A001, "
          f"A002, ...) e, para cada uma, retorno anual, volatilidade, índice de Sharpe, queda máxima, retornos de 20 e 60 "
          f"pregões e beta em relação à média das ações, todos calculados na mesma janela de 12 meses. As datas também são "
          f"relativas (“dia D”), e o prompt pede que o modelo use apenas os dados fornecidos. Na IA livre, o modelo escolhe "
          f"de {C.IA_MIN_ACOES} a {C.IA_MAX_ACOES} ações e os pesos, com o mesmo teto de {pct(C.PESO_MAX * 100, 0)}; na IA + "
          f"Markowitz, escolhe só as ações, e os pesos saem da equação (1). O Apêndice B traz um exemplo.")
    cfg = info_c.get("config", {})
    A.par(f"A coleta foi automática. O modelo {info_c.get('modelo_pedido', '–')} foi chamado pelo Claude Code em modo não "
          f"interativo, sem ferramentas, sem histórico entre chamadas e numa pasta vazia, com esforço de raciocínio "
          f"“{cfg.get('effort', '–')}”; o modelo devolvido em todas as respostas foi registrado "
          f"({', '.join(info_c.get('modelos_devolvidos', []))}). A resposta é exigida num formato JSON estrito. Cada prompt "
          f"foi enviado {C.IA_REPETICOES} vezes em chamadas independentes, em {info_c.get('chamadas', 0)} chamadas entre "
          f"{pd.Timestamp(info_c.get('coleta_inicio', date.today())):%d/%m/%Y} e "
          f"{pd.Timestamp(info_c.get('coleta_fim', date.today())):%d/%m/%Y}. Toda resposta passa por um validador que a "
          f"rejeita, sem corrigi-la, se tiver ativo fora da tabela (alucinação), peso acima do teto, soma diferente de um, "
          f"duplicatas, número de ações fora dos limites ou texto fora do JSON; nesse caso, a regra fixada antes da coleta é "
          f"manter a carteira anterior. As respostas brutas, os prompts e o modelo devolvido ficam arquivados.")
    A.par("Para o viés de antecipação, os mesmos prompts foram enviados também com os códigos reais das ações (por "
          "exemplo, PETR4), com as mesmas estatísticas. Se o modelo se sai melhor quando conhece os nomes, parte do "
          "resultado pode vir da memória do que aconteceu depois de cada data, e não da análise dos dados fornecidos. A "
          "carteira anonimizada é o resultado principal; a versão com nomes reais serve só de controle.")
    A.secao("3.6 Índice de Sharpe, custos e testes", 2)
    A.par("O índice de Sharpe de cada carteira usa os retornos diários fora da amostra:")
    A.equacao("IS = média(R_p − R_f) / desvio-padrão(R_p − R_f) × √252", 2)
    A.par(f"em que R_p é o retorno diário da carteira e R_f o CDI do dia; a anualização por √252 supõe retornos "
          f"independentes (LO, 2002). O CDI entra apenas como taxa livre de risco, e não como alternativa de investimento. "
          f"O custo de transação é de {pct(C.CUSTO_TRANSACAO * 100, 1)} sobre o valor negociado em cada rebalanceamento, "
          f"incluindo a primeira compra, seguindo a referência de Hanaoka, Cardoso e Paiva (2016); os resultados são "
          f"mostrados com e sem custos. As diferenças de Sharpe são testadas pelo método de Ledoit e Wolf (2008), com erro-"
          f"padrão HAC de Newey e West (1987), núcleo de Bartlett e defasagem de ⌊4(T/100)^(2/9)⌋. Para as IAs, cada uma das "
          f"cinco repetições é uma carteira; as tabelas mostram a repetição mediana pelo Sharpe e a faixa entre a pior e a "
          f"melhor. A variação entre repetições (H4) é medida pelo desvio-padrão do Sharpe e pelo índice de Jaccard médio "
          f"entre pares de repetições na mesma data (ações em comum divididas pelas ações escolhidas por pelo menos uma).")
    A.secao("3.7 Testes de robustez", 2)
    A.par("Cada teste de robustez muda um único parâmetro e mantém os demais: custo de transação (0%, 0,3%, 0,5% e 1%); "
          "janela de estimação (3, 6 e 12 meses, limitada pelos dados disponíveis desde janeiro de 2020); peso máximo por "
          "ação (5%, 10% e 20%); estimador da covariância (Ledoit-Wolf e amostral); e exclusão das empresas em recuperação "
          "judicial. Também é incluída a carteira ingênua 1/N, com pesos iguais em todas as ações do universo (DEMIGUEL; "
          "GARLAPPI; UPPAL, 2009), que não depende de nenhuma estimativa. Como as respostas das IAs foram dadas para o "
          "universo e o teto da especificação principal, as mudanças de janela e de universo não se aplicam a elas, e a IA "
          "livre não é refeita com outro teto.")
    if D.placebo is not None:
        n_pl = int(D.placebo["Distribuicao"]["n_sorteios"].iloc[0])
        A.par(f"Para saber se a escolha de ações da IA é melhor do que o acaso, foi feito um teste placebo. Em cada data, "
              f"sorteiam-se do universo tantas ações quantas a IA + Markowitz escolheu naquela data, e os pesos são "
              f"calculados pelo mesmo otimizador, com o mesmo teto e o mesmo custo. O procedimento é repetido {nf(n_pl, 0)} vezes "
              f"com semente fixa, e o p-valor empírico é a fração de sorteios com Sharpe igual ou maior que o da carteira "
              f"da IA. Como a única diferença entre a IA + Markowitz e os sorteios é a regra de escolha das ações, o teste "
              f"isola o valor do julgamento do modelo.")
    A.secao("3.8 Reprodutibilidade", 2)
    A.par("Todo o trabalho está em código Python (Apêndice C), com semente fixa e testes automatizados da ausência de "
          "dados futuros, do validador, do otimizador e da coleta. As respostas das IAs ficam gravadas como vieram, e "
          "este documento é gerado a partir dos arquivos de resultados, sem números digitados à mão.")

    # ------------------------------------------------ 4 RESULTADOS
    A.secao("4 Resultados")
    A.secao("4.1 Estatísticas descritivas", 2)
    da = B["Descritivas_acoes"].set_index("estatistica")
    dc = B["Descritivas"].set_index("carteira")
    A.par(f"O universo de ações conferido tem, nas {int(da.at['retorno_anual_%', 'n_acoes'])} ações que entraram em pelo "
          f"menos uma data, retorno anual mediano de {pct(da.at['retorno_anual_%', 'mediana'])} e volatilidade mediana de "
          f"{pct(da.at['vol_anual_%', 'mediana'])}, com grande dispersão (5% das ações abaixo de "
          f"{pct(da.at['retorno_anual_%', 'p5'])} ao ano e 5% acima de {pct(da.at['retorno_anual_%', 'p95'])}). A curtose "
          f"em excesso mediana de {nf(da.at['curtose_excesso', 'mediana'], 1)} confirma retornos de caudas pesadas, o que "
          f"justifica o teste de Ledoit e Wolf (2008) em vez de um teste que suponha normalidade. A Tabela 2 resume os "
          f"retornos diários das carteiras com custos.")
    linhas = []
    for n in dc.index:
        r = dc.loc[n]
        linhas.append([n, nf(r["media_diaria_%"], 3), nf(r["desvio_diario_%"], 2), nf(r["assimetria"], 2),
                       nf(r["curtose_excesso"], 1), nf(r["min_%"], 1), nf(r["max_%"], 1), nf(r["retorno_acumulado_%"], 1)])
    A.tabela("Estatísticas descritivas dos retornos diários das carteiras (com custos, 2021-2026)",
             pd.DataFrame(linhas, columns=["Carteira", "Média (%)", "Desvio (%)", "Assimetria", "Curtose", "Mín. (%)",
                                           "Máx. (%)", "Acumulado (%)"]),
             "elaborado pelo autor.", [4.6, 1.5, 1.5, 1.6, 1.4, 1.4, 1.4, 1.8],
             nota="curtose em excesso (normal = 0). Para as IAs, repetição mediana pelo Sharpe.")

    A.secao("4.2 Desempenho das carteiras", 2)
    linhas = []
    for n in [MK, UN, g_livre, g_mk, IB]:
        if n == UN:
            r = un_base
            linhas.append([UN, reais_mi(r["patrimonio_final"]).replace(" milhões", ""), nf(r["retorno_anual_%"], 1),
                           nf(r["vol_anual_%"], 1), nf(r["sharpe_anual"]), "–", nf(r["max_drawdown_%"], 1), "–"])
            continue
        if n in D.reps:
            vg = v.loc[n]
            med = D.mediana[n]
            r = D.linha(med)
            g = D.giro.get(med, (np.nan,))[0]
            linhas.append([rotulo(n), reais_mi(vg["final_com_mediana"]).replace(" milhões", ""),
                           nf(vg["ret_anual_com_mediana"], 1), nf(r["vol_anual_%"], 1), nf(vg["sharpe_com_mediana"]),
                           f"{nf(vg['sharpe_com_min'])} a {nf(vg['sharpe_com_max'])}", nf(r["max_drawdown_%"], 1),
                           pct(g * 100, 0)])
        else:
            r = D.linha(n)
            g = D.giro.get(n, (np.nan,))[0]
            linhas.append([n, reais_mi(r["patrimonio_final"]).replace(" milhões", ""), nf(r["retorno_anual_%"], 1),
                           nf(r["vol_anual_%"], 1), nf(r["sharpe_anual"]), "–", nf(r["max_drawdown_%"], 1),
                           "–" if n == IB else pct(g * 100, 0)])
    t_des = A.tabela("Desempenho das carteiras com custos de transação (04/01/2021 a "
                     f"{D.curvas.index[-1]:%d/%m/%Y})",
                     pd.DataFrame(linhas, columns=["Carteira", "Final (R$ mi)", "Retorno a.a. (%)", "Vol. a.a. (%)",
                                                   "Sharpe", "Faixa das repetições", "Queda máx. (%)", "Giro médio"]),
                     "elaborado pelo autor.", [4.0, 1.6, 1.7, 1.5, 1.3, 2.4, 1.6, 1.5],
                     nota="IAs: mediana das cinco repetições; faixa = pior e melhor repetição. Giro = valor negociado "
                          "sobre o patrimônio em cada rebalanceamento, sem a compra inicial.")
    lv_l, mk_l = D.linha(D.mediana[g_livre]), D.linha(D.mediana[g_mk])
    A.par(f"Depois dos custos, R$ 1 milhão aplicado em janeiro de 2021 chegou a {reais_mi(L[MK]['patrimonio_final'])} no "
          f"Markowitz sem IA, a {reais_mi(v.at[g_livre, 'final_com_mediana'])} na IA livre (mediana das repetições), a "
          f"{reais_mi(v.at[g_mk, 'final_com_mediana'])} na IA + Markowitz e a {reais_mi(L[IB]['patrimonio_final'])} no "
          f"Ibovespa (Tabela {t_des}). As carteiras otimizadas e as de IA ficaram à frente do índice, com Sharpe entre "
          f"{nf(min(sh[MK], sh[g_livre], sh[g_mk]))} e {nf(max(sh[MK], sh[g_livre], sh[g_mk]))}, contra {nf(sh[IB])} do Ibovespa, cujo "
          f"retorno ficou abaixo do CDI. A IA livre teve o maior Sharpe mediano, com volatilidade "
          f"({pct(lv_l['vol_anual_%'])}) e queda máxima ({pct(lv_l['max_drawdown_%'])}) menores que as do Markowitz sem IA "
          f"({pct(L[MK]['vol_anual_%'])} e {pct(L[MK]['max_drawdown_%'])}). A carteira 1/N, que não usa nenhuma "
          f"estimativa, teve Sharpe de {nf(un_base['sharpe_anual'])}. A Figura 2 mostra a evolução do patrimônio e das "
          f"quedas.")
    A.figura("Patrimônio e queda desde o pico das carteiras (com custos)", OUT / "figuras" / "patrimonio_drawdown.png",
             "elaborado pelo autor.", 16)

    A.secao("4.3 Testes das hipóteses H1 a H3", 2)
    n_sig_mk = int(v.at[g_mk, "reps_significativas_vs_mk"])
    n_sig_lv_ib = int(v.at[g_livre, "reps_significativas_vs_ibov"])
    n_sig_h3 = sum(p < 0.05 for _, p in pares_h3)
    linhas = [
        ["H1", f"{MK} × {IB}", nf(t_h1["dif_sharpe_anual"], 2, True), pval(t_h1["p_valor"]), "–"],
        ["–", f"{rl} × {IB}", nf(t_lv_ib["dif_sharpe_anual"], 2, True), pval(t_lv_ib["p_valor"]),
         f"{n_sig_lv_ib} de {len(D.reps[g_livre])}"],
        ["H2", f"{rm} × {MK}", nf(t_h2["dif_sharpe_anual"], 2, True), pval(t_h2["p_valor"]),
         f"{n_sig_mk} de {len(D.reps[g_mk])}"],
        ["–", f"{rl} × {MK}", nf(t_lv_mk["dif_sharpe_anual"], 2, True), pval(t_lv_mk["p_valor"]),
         f"{int(v.at[g_livre, 'reps_significativas_vs_mk'])} de {len(D.reps[g_livre])}"],
        ["H3", f"{rl} × {rm}", nf(d_h3, 2, True), pval(p_h3), f"{n_sig_h3} de {len(pares_h3)} pares"],
    ]
    t_h = A.tabela("Testes de Ledoit e Wolf (2008) para a diferença de Sharpe anual (com custos)",
                   pd.DataFrame(linhas, columns=["Hipótese", "Comparação", "Diferença de Sharpe", "p-valor",
                                                 "Repetições com p < 0,05"]),
                   "elaborado pelo autor.", [1.6, 7.0, 2.4, 1.6, 2.8],
                   nota="IAs: repetição mediana; a última coluna aplica o teste a cada repetição (H3: a cada par).")
    h1_ok = not (t_h1["dif_sharpe_anual"] > 0 and t_h1["p_valor"] < 0.05)
    h2_ok = not (t_h2["dif_sharpe_anual"] > 0 and t_h2["p_valor"] < 0.05)
    h3_sig = p_h3 < 0.05 and d_h3 < 0
    A.par(f"A diferença de Sharpe entre o Markowitz sem IA e o Ibovespa é de {nf(t_h1['dif_sharpe_anual'], 2, True)} ao "
          f"ano, com p-valor de {pval(t_h1['p_valor'])} (Tabela {t_h}). "
          + ("A diferença não é significativa, de modo que H1 não é rejeitada: apesar da vantagem numérica, não há "
             "evidência estatística de que a otimização supere o índice. " if h1_ok else
             "A diferença é significativa, e H1 é rejeitada: a otimização superou o índice. ")
          + f"Para H2, a IA + Markowitz tem Sharpe {nf(t_h2['dif_sharpe_anual'], 2, True)} em relação ao Markowitz sem IA "
          f"(p = {pval(t_h2['p_valor'])}), e {n_sig_mk} das {len(D.reps[g_mk])} repetições são significativas; "
          + ("H2 não é rejeitada: a escolha das ações pelo modelo não acrescentou Sharpe à otimização. " if h2_ok else
             "H2 é rejeitada: a escolha do modelo aumentou o Sharpe. ")
          + f"Para H3, a diferença entre a IA livre e a IA + Markowitz é de {nf(d_h3, 2, True)} (p = {pval(p_h3)})"
          + (", o que sustenta H3." if h3_sig else
             (": o sinal é o oposto do esperado, com a IA livre à frente, mas a diferença não é significativa, e H3 não "
              "encontra apoio." if d_h3 > 0 else ", no sentido esperado, mas sem significância; H3 não encontra apoio "
                                                "estatístico.")))
    A.par(f"Um limite comum a esses testes é o poder estatístico. Com {nf(D.dias, 0)} pregões, cerca de {nf(D.anos, 1)} anos, o "
          f"erro-padrão aproximado de um Sharpe anual perto de {nf(sh[MK])} é de {nf(se_sharpe)} (LO, 2002); diferenças "
          f"da ordem de 0,1 a 0,3 entre carteiras de ações muito correlacionadas dificilmente seriam detectadas em tão pouco "
          f"tempo. A ausência de significância deve ser lida como falta de evidência de diferença, e não como prova de "
          f"igualdade.")
    if D.placebo is not None:
        ds = D.placebo["Distribuicao"].iloc[0]
        pr = D.placebo["Placebo_resumo"].set_index("carteira")
        chave_a, chave_r, chave_mk = f"{g_mk} (mediana)", f"{g_mk_r} (mediana)", MK
        linhas = []
        for c, rot_c in ((chave_mk, MK), (chave_a, rm), (chave_r, rotulo(g_mk_r))):
            if c in pr.index:
                linhas.append([rot_c, nf(pr.at[c, "sharpe_anual"]), pct(pr.at[c, "percentil_%"], 0),
                               nf(pr.at[c, "p_empirico"], 3)])
        reps_a = [n for n in pr.index if n.startswith(g_mk + " | rep")]
        t_pl = A.tabela(f"Posição das carteiras na distribuição de {nf(ds['n_sorteios'], 0)} seleções aleatórias + Markowitz",
                        pd.DataFrame(linhas, columns=["Carteira", "Sharpe", "Percentil nos sorteios", "p-valor empírico"]),
                        "elaborado pelo autor.", [6.5, 2.0, 3.2, 3.0],
                        nota=f"sorteios: média {nf(ds['media'])}, mediana {nf(ds['mediana'])}, de {nf(ds['p5'])} (p5) a "
                             f"{nf(ds['p95'])} (p95). IAs: mediana das cinco repetições.")
        pa_ = pr.at[chave_a, "percentil_%"] if chave_a in pr.index else np.nan
        pr_ = pr.at[chave_r, "percentil_%"] if chave_r in pr.index else np.nan
        faixa_reps = [pr.at[n, "percentil_%"] for n in reps_a]
        A.par(f"O teste placebo reforça a leitura de H2 (Tabela {t_pl} e Figura {A.n_fig + 1}). O Sharpe de "
              f"{nf(ds['n_sorteios'], 0)} carteiras com ações sorteadas e pesos de Markowitz teve mediana de "
              f"{nf(ds['mediana'])}, com 90% dos casos entre {nf(ds['p5'])} e {nf(ds['p95'])}. A IA + Markowitz com códigos "
              f"anônimos ficou no percentil {nf(pa_, 0)} dessa distribuição, com p empírico de {nf(pr.at[chave_a, 'p_empirico'], 3)}"
              + (f" (repetições entre os percentis {nf(min(faixa_reps), 0)} e {nf(max(faixa_reps), 0)})" if faixa_reps else "")
              + (f": a escolha do modelo superou a maioria das "
                 f"seleções ao acaso, mas não a ponto de ser estatisticamente distinta delas ao nível de 5%. O Markowitz "
                 f"sem IA, que otimiza sobre todo o universo, ficou numa posição parecida (percentil "
                 f"{nf(pr.at[MK, 'percentil_%'], 0)}), o que sugere que a IA reproduz, com {D.placebo['Tamanhos']['n_acoes'].min()} a "
                 f"{D.placebo['Tamanhos']['n_acoes'].max()} ações, o que o "
                 f"otimizador já obtém sozinho. " if pa_ < 95 else
                 ", acima de 95% dos sorteios, o que indica escolha melhor que o acaso. ")
              + (f"Com os nomes reais, a mesma carteira sobe para o percentil {nf(pr_, 0)}"
                 + (", o que reforça a interpretação de viés de antecipação discutida em H5." if pr_ > pa_ else ".")
                 if not np.isnan(pr_) else ""))
        A.figura("Distribuição do Sharpe de seleções aleatórias com pesos de Markowitz (com custos)",
                 OUT / "figuras" / "placebo.png", "elaborado pelo autor.", 15)

    A.secao("4.4 Variação entre repetições (H4)", 2)
    linhas = []
    for g in D.grupos:
        r = v.loc[g]
        linhas.append([rotulo(g), int(r["n_reps"]), nf(r["sharpe_com_mediana"]),
                       f"{nf(r['sharpe_com_min'])} a {nf(r['sharpe_com_max'])}", nf(r["sharpe_com_desvio"], 3),
                       pct(r["jaccard_medio"] * 100, 0), pct(r["sobreposicao_media"] * 100, 0), int(r["rejeicoes_total"])])
    t_v = A.tabela("Variação entre as cinco repetições de cada carteira de IA (com custos)",
                   pd.DataFrame(linhas, columns=["Carteira", "Rep.", "Sharpe mediano", "Faixa", "Desvio do Sharpe",
                                                 "Jaccard médio", "Sobreposição de pesos", "Rejeições"]),
                   "elaborado pelo autor.", [4.8, 0.9, 1.5, 2.0, 1.6, 1.6, 1.9, 1.5])
    if h4 is not None:
        A.par(f"Nas carteiras com códigos anônimos, o desvio-padrão do Sharpe entre repetições foi de "
              f"{nf(h4['desvio_sharpe_livre'], 3)} na IA livre e {nf(h4['desvio_sharpe_ia_markowitz'], 3)} na IA + "
              f"Markowitz, e o Jaccard médio foi de {pct(h4['jaccard_livre'] * 100, 0)} e "
              f"{pct(h4['jaccard_ia_markowitz'] * 100, 0)} (Tabela {t_v}). "
              + ("A IA livre variou mais nos dois critérios, o que sustenta H4." if h4["livre_varia_mais"] else
                 "A IA livre não variou mais do que a IA + Markowitz nos dois critérios ao mesmo tempo, e H4 não é "
                 "sustentada.")
              + f" Em termos absolutos, a variação é pequena: em média, cerca de "
                f"{pct(v.loc[D.anon, 'jaccard_medio'].mean() * 100, 0)} das ações escolhidas se repetem entre duas "
                f"chamadas independentes com o mesmo prompt. Das {info_c.get('chamadas', 0)} respostas, {n_rej} foram "
                f"rejeitadas pelo validador; nenhuma trouxe ativo inexistente na tabela, o que indica que, com saída "
                f"estruturada e uma lista fechada de códigos, a alucinação de ativos não ocorreu.")

    A.secao("4.5 Viés de antecipação (H5)", 2)
    if len(h5):
        linhas = []
        for modo, r in h5.iterrows():
            linhas.append(["IA livre" if modo == "livre" else "IA + Markowitz",
                           f"{nf(r['sharpe_anon_mediana'])} ({nf(r['sharpe_anon_min'])} a {nf(r['sharpe_anon_max'])})",
                           f"{nf(r['sharpe_real_mediana'])} ({nf(r['sharpe_real_min'])} a {nf(r['sharpe_real_max'])})",
                           nf(r["dif_sharpe_real_menos_anon"], 2, True),
                           "sim" if r["real_melhor_fora_da_faixa"] else "não"])
        t5 = A.tabela("Sharpe com códigos anônimos e com nomes reais das ações (com custos)",
                      pd.DataFrame(linhas, columns=["Modo", "Anônimos", "Nomes reais", "Diferença",
                                                    "Real acima de todas as anônimas"]),
                      "elaborado pelo autor.", [3.2, 3.4, 3.4, 2.0, 3.4],
                      nota="mediana das cinco repetições e, entre parênteses, a pior e a melhor.")
        hl, hm = h5.loc["livre"], h5.loc["markowitz"]
        A.par(f"Com os nomes reais, o Sharpe mediano da IA livre mudou {nf(hl['dif_sharpe_real_menos_anon'], 2, True)} e "
              f"o da IA + Markowitz, {nf(hm['dif_sharpe_real_menos_anon'], 2, True)} (Tabela {t5}). "
              + ("Na IA + Markowitz, a mediana com nomes reais ficou acima da melhor das cinco repetições anônimas. Como "
                 "os pesos são calculados pelo mesmo otimizador, a diferença vem só da escolha das ações: conhecendo as "
                 "empresas, o modelo escolheu ações que se saíram melhor depois, o que é compatível com o uso de memória "
                 "do período e sustenta, em parte, H5. " if hm["real_melhor_fora_da_faixa"] else "")
              + ("Na IA livre, a diferença ficou dentro da variação entre repetições, sem indício de viés."
                 if not hl["real_melhor_fora_da_faixa"] else
                 "Na IA livre, a diferença também superou a variação entre repetições.")
              + " A comparação é descritiva, porque com cinco repetições não há teste formal entre os grupos.")
    if len(pos):
        pc = pos[pos["modelo"] == "claude"]
        antes, depois = pc[pc["trecho"] == "antes do corte"].set_index("carteira"), \
            pc[pc["trecho"] == "depois do corte"].set_index("carteira")
        if len(depois):
            def ret(t, c):
                return t.at[c, "retorno_no_trecho_%"] if c in t.index else np.nan
            lr, mr = rotulo(g_livre_r), rotulo(g_mk_r)
            A.par(f"Depois da data de corte do modelo ({pd.Timestamp(C.IA_CORTE['claude']):%d/%m/%Y}), restam só "
                  f"{int(depois['dias'].iloc[0])} pregões, o que permite apenas uma leitura descritiva. Nesse trecho, o "
                  f"retorno foi de {pct(ret(depois, rm))} na IA + Markowitz com códigos anônimos e {pct(ret(depois, mr))} "
                  f"com nomes reais; na IA livre, {pct(ret(depois, rl))} e {pct(ret(depois, lr))}; no Markowitz sem IA, "
                  f"{pct(ret(depois, MK))}; e no Ibovespa, {pct(ret(depois, IB))}. "
                  + ("A vantagem dos nomes reais na IA + Markowitz não se manteve depois do corte, o que reforça a "
                     "interpretação de memória do período anterior."
                     if ret(depois, mr) <= ret(depois, rm) else
                     "A vantagem dos nomes reais na IA + Markowitz continuou depois do corte, o que enfraquece a "
                     "interpretação de memória: parte da diferença pode vir de informação legítima contida nos nomes, "
                     "como setor e tamanho da empresa.")
                  + " Com tão poucos dias, nenhuma das duas leituras é conclusiva.")

    A.secao("4.6 Robustez e validação fora da amostra", 2)
    rob = []

    def cel(aba, variante, carteira):
        t = B[aba]
        t = t[(t["variante"] == variante) & (t["carteira"] == carteira)]
        return nf(t["sharpe_anual"].iloc[0]) if len(t) else "–"

    for aba, rot_aba in (("Custos", "Custo"), ("Janela", "Janela"), ("PesoMax", "Peso máximo"),
                         ("Covariancia", "Covariância"), ("SemRJ", "Recuperação judicial")):
        for var in dict.fromkeys(B[aba]["variante"]):
            rob.append([f"{rot_aba}: {var}", cel(aba, var, MK), cel(aba, var, UN), cel(aba, var, rl), cel(aba, var, rm),
                        cel(aba, var, IB)])
    t_r = A.tabela("Sharpe anual (mediana das repetições) em cada teste de robustez",
                   pd.DataFrame(rob, columns=["Cenário", MK, "1/N", rl, rm, IB]), "elaborado pelo autor.",
                   [4.2, 2.2, 1.6, 2.6, 2.8, 1.8],
                   nota="custo de 0,3% nos cenários que não variam o custo; “–” = teste não aplicável à carteira "
                        "(ver seção 3.7).")
    cu = B["Custos"]

    def faixa(aba, carteira):
        s = B[aba][B[aba]["carteira"] == carteira]["sharpe_anual"]
        return s.min(), s.max()

    mk_j, mk_w, mk_c = faixa("Janela", MK), faixa("PesoMax", MK), faixa("Covariancia", MK)
    s1 = cu[(cu["carteira"] == MK)].set_index("custo_%")["sharpe_anual"]
    todos = pd.concat([B[a] for a in ("Custos", "Janela", "PesoMax", "Covariancia", "SemRJ")], ignore_index=True)
    mk_todos = todos[todos["carteira"] == MK]
    n_acima = int((mk_todos["sharpe_anual"] > sh[IB]).sum())
    jan = B["Janela"][B["Janela"]["carteira"] == MK].set_index("variante")["sharpe_anual"]
    jan_abaixo = [v_ for v_, x in jan.items() if x < sh[IB]]
    ia_p = todos[todos["carteira"].isin([rl, rm])]["p_vs_mk"]
    queda = {c: cu[cu["carteira"] == c].set_index("custo_%")["sharpe_anual"] for c in (MK, rl, rm)}
    queda = {c: s.iloc[0] - s.iloc[-1] for c, s in queda.items()}
    mais_sensivel = max(queda, key=queda.get)
    un_todos = todos[todos["carteira"] == UN]["sharpe_anual"]
    A.par(f"A robustez é parcial (Tabela {t_r}). O Sharpe do Markowitz sem IA cai de {nf(s1.iloc[0])} sem custos para "
          f"{nf(s1.iloc[-1])} com custo de 1% e fica acima do Ibovespa ({nf(sh[IB])}) em {n_acima} dos {len(mk_todos)} "
          f"cenários. "
          + (f"A exceção mais importante é a janela de estimação: com {' e '.join(jan_abaixo)}, o Sharpe cai para "
             f"{' e '.join(nf(jan[j]) for j in jan_abaixo)}, abaixo do índice, o que mostra que a vantagem depende da "
             f"janela de 12 meses fixada antes dos testes e é coerente com o erro de estimação de Michaud (1989): janelas "
             f"curtas produzem médias mais ruidosas. " if jan_abaixo else "")
          + f"O teto por ação também pesa: o Sharpe vai de {nf(mk_w[0])} com 5% a {nf(mk_w[1])} com 20%, e a covariância "
            f"amostral dá {nf(mk_c[1] if mk_c[1] != sh[MK] else mk_c[0])}, contra {nf(sh[MK])} com Ledoit-Wolf. Em todos "
            f"os cenários aplicáveis, a diferença entre as carteiras de IA e o Markowitz sem IA continua não significativa "
            f"(menor p-valor: {pval(ia_p.min())}), de modo que a conclusão sobre H2 não depende das escolhas de "
            f"especificação. A Figura {A.n_fig + 1} mostra a sensibilidade ao custo: a carteira que mais perde Sharpe entre "
            f"0% e 1% é “{mais_sensivel}” ({nf(queda[mais_sensivel])}), contra {nf(queda[MK])} do Markowitz sem IA. A "
            f"carteira 1/N teve Sharpe entre {nf(un_todos.min())} e {nf(un_todos.max())}, abaixo do Ibovespa em todos os "
            f"cenários, ao contrário do que encontram DeMiguel, Garlappi e Uppal (2009) nos Estados Unidos.")
    A.figura("Sharpe anual em função do custo de transação", OUT / "figuras" / "sharpe_custos.png",
             "elaborado pelo autor.", 15)
    linhas = []
    for c in [MK, UN, rl, rm, IB]:
        linhas.append([c, nf(sub_sh(p1, c)), pval(sub_p(p1, c, "p_vs_ibov")) if c != IB else "–",
                       nf(sub_sh(p2, c)), pval(sub_p(p2, c, "p_vs_ibov")) if c != IB else "–",
                       pval(sub_p(p2, c, "p_vs_mk")) if c not in (MK, IB) else "–"])
    t_s = A.tabela(f"Sharpe anual por subperíodo: {p1} (desenvolvimento) e {p2} (confirmação), com custos",
                   pd.DataFrame(linhas, columns=["Carteira", f"Sharpe {p1}", "p × Ibovespa", f"Sharpe {p2}",
                                                 "p × Ibovespa", f"p × {MK} ({p2})"]),
                   "elaborado pelo autor.", [4.6, 1.9, 1.9, 1.9, 1.9, 2.6])
    ordem_1 = sorted([MK, UN, rl, rm], key=lambda c: -sub_sh(p1, c))
    ordem_2 = sorted([MK, UN, rl, rm], key=lambda c: -sub_sh(p2, c))
    A.par(f"Na divisão da amostra (Tabela {t_s}), a melhor carteira em {p1} foi “{ordem_1[0]}” e em {p2}, "
          f"“{ordem_2[0]}”. "
          + ("A ordem entre as carteiras se manteve, o que indica estabilidade fora da amostra. " if ordem_1 == ordem_2 else
             "A ordem entre as carteiras mudou de um trecho para o outro, o que mostra que a vantagem de uma sobre as "
             "outras não é estável e reforça a leitura de que as diferenças observadas na amostra inteira podem ser "
             "ruído. ")
          + f"O Ibovespa teve Sharpe de {nf(sub_sh(p1, IB))} no primeiro trecho e {nf(sub_sh(p2, IB))} no segundo, e a "
            f"vantagem das carteiras construídas sobre o índice "
          + ("se repete nos dois trechos." if all(sub_sh(p, c) > sub_sh(p, IB) for p in (p1, p2) for c in (MK, rl, rm))
             else "não aparece em todos os trechos."))

    # ------------------------------------------------ 5 DISCUSSÃO
    A.secao("5 Discussão")
    A.par("O resultado mais claro é negativo para a IA: a escolha das ações pelo modelo não melhorou a otimização de "
          "Markowitz. Esse achado contrasta com Romanko, Narayan e Kwon (2023), que encontram ganhos quando a seleção do "
          "ChatGPT é combinada com a otimização no S&P 500. Três diferenças de desenho ajudam a explicar o contraste. "
          "Primeiro, aqui o modelo só vê estatísticas de retorno e risco com códigos anônimos, sem nomes, setores ou "
          "notícias; o que ele pode fazer com esses dados é, em essência, o que o próprio otimizador já faz. As "
          "justificativas das respostas confirmam isso: o modelo diz escolher ações de Sharpe alto e momento positivo e "
          "acrescentar papéis de beta baixo para diversificar (Apêndice B). Segundo, o período e o mercado são outros. "
          "Terceiro, o estudo norte-americano não esconde os nomes das empresas, e o próprio resultado de H5 sugere que "
          "conhecer os nomes muda as escolhas."
          + (" O teste placebo aponta na mesma direção: a seleção do modelo ficou acima da maioria das seleções "
             "aleatórias, mas numa posição parecida com a do próprio Markowitz sem IA, sem distinção estatística do acaso."
             if D.placebo is not None else ""))
    lv1, lv2 = sub_sh(p1, rl), sub_sh(p2, rl)
    A.par(f"Em H3, o sinal na amostra inteira foi o oposto do esperado: a IA livre teve Sharpe numericamente maior do que "
          f"a IA + Markowitz, com menor volatilidade e queda máxima. Uma interpretação é que o modelo, ao definir pesos, "
          f"aplica regras simples de diversificação (no exemplo do Apêndice B, pesos de 1% a 8%, maiores para ações de "
          f"menor volatilidade), que funcionam como uma regularização, enquanto o otimizador concentra peso no teto das "
          f"ações com maior Sharpe passado, o que Michaud (1989) aponta como fonte de erro. Essa vantagem, porém, não é "
          f"estável: a IA livre teve Sharpe de {nf(lv1)} em {p1} e de {nf(lv2)} em {p2}"
          + (", a pior entre as carteiras construídas no segundo trecho" if lv2 == min(sub_sh(p2, c) for c in (MK, rl, rm))
             else "")
          + f". A regra simples também não equivale a dividir igualmente: a carteira 1/N, com todas as ações do universo, "
            f"ficou abaixo do Ibovespa, provavelmente porque dá o mesmo peso a centenas de ações pequenas e menos "
            f"líquidas, ao contrário do resultado de DeMiguel, Garlappi e Uppal (2009), obtido com carteiras de índices e "
            f"setores. Por fim, a IA livre gira mais a carteira e fica mais exposta aos custos.")
    A.par("O desempenho das carteiras de ações frente ao Ibovespa também precisa ser lido com cuidado. A vantagem "
          "numérica é grande, mas não é significativa, em linha com Zanini e Figueiredo (2005) no Brasil, e os testes de "
          f"robustez mostram que ela depende da janela de 12 meses e se concentra em {p1}: em {p2}, as carteiras "
          "construídas ficaram próximas do índice ou abaixo dele. Além disso, "
          "parte dela pode vir do próprio universo: a lista de candidatas foi formada por ações negociadas em pelo menos 90% "
          "dos pregões do período inteiro, o que exclui empresas que deixaram a bolsa ou perderam liquidez e introduz viés "
          "de sobrevivência a favor de todas as carteiras construídas (inclusive a 1/N), mas não do índice. Esse viés afeta "
          "igualmente as comparações entre as carteiras construídas, que são o foco das hipóteses H2 a H5, mas pesa contra "
          "a interpretação de H1. A ausência da composição histórica do Ibovespa, prevista no pré-artigo, vai na mesma "
          "direção: o universo usado inclui ações menores e menos negociadas do que as do índice.")
    A.par("Em relação às limitações próprias do uso de IA, o desenho funcionou como esperado. O validador, a lista fechada "
          "de códigos e a saída em JSON estrito eliminaram as alucinações de ativos. A variação entre respostas existe, mas "
          "é pequena, e mostrar a faixa entre a pior e a melhor repetição evita escolher, depois do fato, a resposta mais "
          "favorável. O viés de antecipação apareceu justamente no modo em que a IA só escolhe ações: com os nomes reais, o "
          f"Sharpe da IA + Markowitz passou de {nf(sh[g_mk])} para {nf(D.sharpe(g_mk_r))}, acima do Markowitz sem IA "
          f"({nf(sh[MK])}). Isso é compatível com a preocupação de Glasserman e Lin (2023) e sugere que estudos que pedem "
          "carteiras a modelos de linguagem com nomes reais, em períodos cobertos pelo treino, podem superestimar a "
          "capacidade dos modelos. A evidência ainda é frágil: a diferença não tem teste formal, e o trecho posterior à "
          "data de corte é curto demais para separar memória de informação legítima contida nos nomes.")
    A.par(f"Por fim, há riscos de inferência. Foram feitas muitas comparações (carteiras, repetições, cenários de "
          f"robustez e subperíodos), e Bailey e López de Prado (2014) mostram que o maior Sharpe observado nessas condições "
          f"é inflado pela seleção; por isso, o trabalho fixou a especificação principal antes dos resultados e reporta "
          f"todas as variantes. O período de {nf(D.anos, 1)} anos limita o poder dos testes, e o uso de um único modelo de "
          f"linguagem nesta versão impede generalizar para outros modelos. Há ainda um conflito que precisa ser declarado: "
          f"o modelo Claude é ao mesmo tempo objeto de estudo e ferramenta de apoio na construção do código e do texto "
          f"(ver Declaração de uso de IA generativa). As respostas analisadas foram geradas em chamadas isoladas, sem acesso "
          f"ao código ou ao texto do trabalho, o que limita, mas não elimina, esse risco.")

    # ------------------------------------------------ 6 CONSIDERAÇÕES
    A.secao("6 Considerações finais")
    A.par(f"Este artigo comparou, no Brasil entre 2021 e 2026, carteiras de ações montadas por um modelo de linguagem com "
          f"a otimização de Markowitz sem IA e com o Ibovespa, separando a escolha das ações da definição dos pesos. Depois "
          f"dos custos, as carteiras otimizadas e as de IA ficaram numericamente à frente do Ibovespa, mas nenhuma diferença foi "
          f"estatisticamente significativa. A escolha das ações pelo modelo, com dados anônimos, não acrescentou "
          f"desempenho à otimização (H2); a IA livre não ficou atrás da IA + Markowitz, contrariando H3; a variação entre "
          f"repetições foi pequena e não maior na IA livre (H4); e o uso dos nomes reais melhorou a IA + Markowitz, um "
          f"indício de viés de antecipação (H5). Nos testes de robustez, a conclusão sobre a IA se manteve, mas a vantagem "
          f"das carteiras otimizadas sobre o índice dependeu da janela de estimação e se concentrou em {p1}.")
    A.par("Para o investidor comum, a mensagem é que pedir uma carteira a uma ferramenta de IA não substitui a análise de "
          "risco: com as mesmas informações, o modelo não fez melhor do que uma otimização simples, e sua escolha de ações "
          "não se distinguiu estatisticamente de uma escolha ao acaso. Para a pesquisa, o trabalho mostra que esconder os nomes das empresas, "
          "repetir os pedidos e validar as respostas sem corrigi-las são cuidados necessários. Os próximos passos são "
          "incluir ChatGPT e Gemini com o mesmo procedimento, montar o universo com a composição histórica do Ibovespa, "
          "estender o período depois das datas de corte dos modelos e decidir, com o orientador, os casos de dados "
          "ambíguos ainda pendentes.")

    # ------------------------------------------------ DECLARAÇÃO DE IA
    A.secao("Declaração de uso de ferramentas de IA generativa")
    A.par("Em atenção às orientações da disciplina, declara-se o uso das ferramentas de IA generativa abaixo. Nenhuma "
          "delas é autora do trabalho. O autor revisou todo o conteúdo gerado com apoio dessas ferramentas, conferiu as "
          "referências nas fontes originais e assume a responsabilidade integral pelo texto, pelo código e pelos "
          "resultados. Os prompts e as respostas usados na coleta das carteiras estão arquivados com o código.")
    ferr = pd.DataFrame([
        ["Gemini (Google)", "Revisão de literatura", "Busca e resumo de artigos para o referencial teórico",
         "Leitura dos textos originais e conferência das referências"],
        ["NotebookLM (Google)", "Leitura dos artigos", "Fichamento e consulta aos PDFs das referências",
         "Conferência das passagens usadas com os PDFs"],
        ["Claude (Anthropic)", "Pré-artigo", "Apoio à redação e revisão do texto do pré-artigo",
         "Revisão e reescrita pelo autor"],
        ["Claude Code (Claude Opus 5.5)", "Métodos e resultados",
         "Escrita do código Python (verificação dos dados com a B3, backtest, coleta das carteiras, testes de robustez, "
         "testes automatizados e site)", "Revisão do código, testes automatizados e conferência dos dados com a B3"],
        ["Claude Code (Claude Opus 5.5)", "Redação desta versão",
         "Geração do rascunho deste artigo (texto, tabelas e figuras) a partir dos arquivos de resultados",
         "Revisão crítica, reescrita e aprovação pelo autor e pelo orientador"],
        [f"{', '.join(info_c.get('modelos_devolvidos', ['Claude']))}", "Objeto de estudo",
         "Montagem das carteiras de IA analisadas (não é uso de apoio)", "Validador automático e arquivamento das respostas"],
    ], columns=["Ferramenta", "Etapa", "Uso", "Verificação humana"])
    A.tabela("Uso de ferramentas de IA generativa no trabalho", ferr, "elaborado pelo autor.", [3.4, 2.6, 5.6, 4.4])
    A.par("ChatGPT (OpenAI) e Gemini (Google) também serão objetos de estudo na versão final, com a mesma coleta "
          "automática. [Autor: conferir e completar esta declaração, incluindo versões e datas de uso de cada ferramenta.]")

    # ------------------------------------------------ REFERÊNCIAS
    A.secao("Referências")
    for r in REFERENCIAS:
        A.referencia(r)
    A.par("¹ Graduando em Ciências Econômicas, Faculdade de Economia, Universidade Federal de Juiz de Fora (UFJF).",
          recuo=False, tam=10, espaco=1.0, antes=12)
    A.par("² Professor da disciplina Introdução à Modelagem Econômica e Ciência de Dados, UFJF.",
          recuo=False, tam=10, espaco=1.0)

    # ------------------------------------------------ APÊNDICES
    A.quebra()
    A.secao("Apêndice A – Ações candidatas ao universo de análise (2021 a 2026)")
    A.par(UNIVERSO_APENDICE.replace("\n", " "), recuo=False, alinhar=WD_ALIGN_PARAGRAPH.JUSTIFY, tam=10, espaco=1.0, cru=True)
    A.par("Fonte: elaborado pelo autor com dados do COTAHIST 2021 a 2026 (B3). * Empresa em recuperação judicial ou "
          "extrajudicial no período.", recuo=False, tam=10, espaco=1.0, antes=6, cru=True)
    A.secao("Apêndice B – Exemplo de prompt e de resposta (IA + Markowitz, 04/01/2021)")
    pr = (BT / "ai" / "prompts" / "markowitz_anon").glob("01_*.txt")
    pr = next(pr, None)
    if pr:
        linhas_p = pr.read_text(encoding="utf-8").splitlines()
        trecho = linhas_p[:6] + ["(... uma linha por ação do universo ...)"] + linhas_p[-4:]
        for l in trecho:
            A.par(l, recuo=False, alinhar=WD_ALIGN_PARAGRAPH.LEFT, tam=9, espaco=1.0, cru="codigo")
    resp = BT / "ai_decisions" / "claude" / "markowitz_anon" / "rep01" / "2021-01-04.json"
    if resp.exists():
        A.par("Resposta do modelo (repetição 1):", recuo=False, tam=10, espaco=1.0, antes=8, negrito=True)
        A.par(resp.read_text(encoding="utf-8"), recuo=False, alinhar=WD_ALIGN_PARAGRAPH.LEFT, tam=9, espaco=1.0, cru="codigo")
    A.secao("Apêndice C – Estrutura do código e reprodução")
    for l in ("python b3_cotahist.py — baixa e lê o COTAHIST da B3 (2020-2026)",
              "python verificar_b3.py — confere o Yahoo com a B3 e gera a série corrigida",
              "python ai/make_prompt.py --modo livre|markowitz [--reveal] — gera os prompts anônimos ou com nomes reais",
              "python ai/coletar.py --executar — coleta as carteiras das IAs (retoma de onde parou)",
              "python run.py — backtest, testes de Ledoit-Wolf, H4, H5, planilha de resultados e site",
              "python robustez.py — testes de robustez, subperíodos, pós-corte e figuras",
              "python artigo/gerar_artigo.py — gera este documento (.docx e README do GitHub) a partir dos resultados",
              "python -m pytest test — testes automatizados (sem dados futuros, validador, otimizador, coleta)"):
        A.par(l, recuo=False, alinhar=WD_ALIGN_PARAGRAPH.LEFT, tam=10, espaco=1.0, recuo_esq=0.6, cru="codigo")


README_TOPO = """> **Etapa 3 – Resultados, robustez e rascunho do artigo (estrutura IMRaD, normas ABNT).**
> Versão para impressão (A4, Times New Roman 12, espaçamento 1,5, margens 3/2 cm):
> [`artigo/Artigo_Etapa3_IA_Markowitz_Sharpe.docx`](artigo/Artigo_Etapa3_IA_Markowitz_Sharpe.docx).
> Este texto e o .docx são gerados juntos por [`artigo/gerar_artigo.py`](artigo/gerar_artigo.py), com todos os
> números lidos dos arquivos de resultados. Os resultados também estão no notebook
> [`notebook/analise_resultados.ipynb`](notebook/analise_resultados.ipynb). A estrutura do repositório, os dados e como
> reproduzir estão no fim desta página.
"""

README_FIM = """## SOBRE ESTE REPOSITÓRIO

| Pasta | Conteúdo |
|---|---|
| `backtest/` | Código Python do backtest, verificação dos dados com a B3, coleta das IAs, robustez, placebo e site. Detalhes em [`backtest/LEIA-ME.md`](backtest/LEIA-ME.md) |
| `backtest/ai/prompts/` | Prompts enviados às IAs (anônimos e com nomes reais) |
| `backtest/ai_decisions/` | Respostas das IAs exatamente como vieram, com as respostas brutas e o log da coleta |
| `backtest/output/` | Resultados (`resultados.xlsx`, `robustez.xlsx`, `placebo.xlsx`), figuras e o site (`output/site/index.html`) |
| `notebook/analise_resultados.ipynb` | Notebook executado com os principais resultados: verificação dos dados, desempenho, testes de Ledoit-Wolf, placebo, H4, H5, robustez e uma resposta da IA ([abrir](notebook/analise_resultados.ipynb)) |
| `artigo/` | O artigo em .docx (ABNT) e o script que gera o .docx e este README |
| `apresentacao/` | Slides da apresentação em vídeo e as imagens usadas |
| `Precos_Yahoo_2021_2026.xlsx` | Preços de fechamento do Yahoo Finance usados como base |

### COMO REPRODUZIR

Python 3.12. Dentro de `backtest/`:

```
pip install -r requirements.txt
python b3_cotahist.py        # baixa o COTAHIST da B3 (não versionado: ~475 MB)
python verificar_b3.py       # confere o Yahoo com a B3 e gera a série corrigida
python run.py                # backtest, testes de Ledoit-Wolf, H4, H5 e site
python robustez.py           # robustez, subperíodos e pós-corte
python placebo.py            # 1.000 seleções aleatórias + Markowitz
python ../artigo/gerar_artigo.py   # gera o .docx e este README
python -m pytest test -o python_files="*_test.py"
cd .. && python notebook/criar_notebook.py   # atualiza e executa o notebook
```

Os caches em `backtest/data/` (preços corrigidos, 2020 do yfinance, CDI do Banco Central) estão no repositório,
então `run.py` roda sem baixar nada. As respostas das IAs estão gravadas; refazer a coleta (`ai/coletar.py`) é
opcional e exige as chaves de API como variáveis de ambiente.
"""


def main():
    D = Dados()
    A = Artigo()
    escrever(D, A)
    A.salvar(SAIDA)
    M = ArtigoMD(AQUI.parent)
    escrever(D, M)
    (AQUI.parent / "README.md").write_text(README_TOPO + "\n" + M.texto() + "\n---\n\n" + README_FIM, encoding="utf-8")
    print(f"README do GitHub gravado em {AQUI.parent / 'README.md'} ({M.n_tab} tabelas, {M.n_fig} figuras)")
    corpo = pequeno = 0
    for p in A.doc.paragraphs:
        n = len(p.text.split())
        if (p.paragraph_format.line_spacing or 1.5) > 1.2:
            corpo += n
        else:
            pequeno += n
    paginas = corpo / 360 + pequeno / 750 + A.n_tab * 0.35 + A.n_fig * 0.55 + 1   # +1: títulos e espaços
    print(f"Artigo gravado em {SAIDA}")
    print(f"{corpo:,} palavras no corpo (12, espaço 1,5) e {pequeno:,} em fonte menor/espaço simples; "
          f"{A.n_tab} tabelas, {A.n_fig} figuras; estimativa de {paginas:.0f} páginas A4 (conferir no Word)")


if __name__ == "__main__":
    main()

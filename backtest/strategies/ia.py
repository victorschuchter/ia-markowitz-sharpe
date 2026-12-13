"""Carteiras das IAs (livre e IA + Markowitz), a partir das respostas salvas em ai_decisions/.

Estrutura: ai_decisions/<modelo>/<modo>_<anon|real>/repNN/AAAA-MM-DD.json, uma pasta por
repetição do mesmo prompt (arquivos soltos na pasta do modo contam como rep01).
Cada resposta passa pelo validador; se for inválida ou faltar, a regra pré-fixada é
manter as posições anteriores que continuam no universo (o resto fica em caixa),
e a rejeição é registrada em `rejeicoes` (para medir H4).
"""
import config as C
from ai.anonimizar import inverso, mapa_da_data
from ai.validate_ai import RespostaInvalida, validar
from strategies.markowitz_sem_ia import pesos_markowitz

MODOS = {"livre": "IA livre", "markowitz": "IA + Markowitz"}


def descobrir(raiz=None) -> list[dict]:
    """Uma entrada por repetição encontrada: nome, grupo, modelo, modo, var, rep, subpasta."""
    raiz = raiz or C.AI_DECISIONS_DIR
    out = []
    if not raiz.exists():
        return out
    for pasta in sorted(raiz.glob("*/*_*")):
        if not pasta.is_dir():
            continue
        modo, var = pasta.name.rsplit("_", 1)
        if modo not in MODOS or var not in ("anon", "real"):
            continue
        reps = sorted(p.name for p in pasta.glob("rep*") if p.is_dir())
        if not reps and any(pasta.glob("*.json")):
            reps = [""]                                  # formato antigo: uma resposta por data
        grupo = f"{pasta.parent.name} | {MODOS[modo]} | {var}"
        for sub in reps:
            rep = sub or "rep01"
            out.append({"nome": f"{grupo} | {rep}", "grupo": grupo, "modelo": pasta.parent.name,
                        "modo": modo, "var": var, "rep": rep, "subpasta": sub})
    return out


def criar(modelo: str, modo: str, reveal: bool = False, subpasta: str = "", raiz=None):
    raiz = raiz or C.AI_DECISIONS_DIR
    pasta = raiz / modelo / f"{modo}_{'real' if reveal else 'anon'}" / subpasta
    rejeicoes = []

    def estrategia(ctx):
        m = {t: t for t in ctx.universo} if reveal else mapa_da_data(ctx.data, ctx.universo)
        inv = inverso(m)
        permitidos = {m[t] for t in ctx.universo}
        arq = pasta / f"{ctx.data:%Y-%m-%d}.json"
        try:
            if not arq.exists():
                raise RespostaInvalida(f"resposta não encontrada: {arq.name}")
            r = validar(arq.read_text(encoding="utf-8"), modo, permitidos)
        except RespostaInvalida as e:
            rejeicoes.append({"data": ctx.data, "motivo": str(e)})
            manter = {t: w for t, w in ctx.pesos_atuais.items() if t in ctx.universo}
            return {t: min(w, C.PESO_MAX) for t, w in manter.items()}
        if modo == "livre":
            return {inv[c]: w for c, w in r.items()}
        return pesos_markowitz(ctx, [inv[c] for c in r])

    estrategia.rejeicoes = rejeicoes
    estrategia.pasta = pasta
    return estrategia

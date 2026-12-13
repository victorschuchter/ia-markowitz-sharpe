"""Coleta automática das carteiras do ChatGPT, Gemini e Claude pelas APIs.

Cada prompt de ai/prompts/<modo>_<var>/ é enviado IA_REPETICOES vezes a cada IA, sempre
numa chamada nova (sem histórico). A resposta é gravada exatamente como veio em
ai_decisions/<ia>/<modo>_<var>/repNN/AAAA-MM-DD.json, onde o run.py a encontra.

Uso (de dentro de backtest/):
  python ai/coletar.py --listar                  modelos disponíveis com as suas chaves
  python ai/coletar.py --estimar                 1 chamada por IA e modo + custo projetado
  python ai/coletar.py --executar                coleta tudo (retoma de onde parou)
Opções: --ias chatgpt,gemini,claude  --modos livre,markowitz  --variantes anon[,real]
"""
import argparse
import csv
import json
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402
from ai import provedores as P  # noqa: E402

PROMPTS = C.ROOT / "ai" / "prompts"
TENTATIVAS = 6
_trava = threading.Lock()


def tarefas(ia: str, modos, variantes, reps: int, raiz: Path = None) -> list[dict]:
    """Uma tarefa por (modo, variante, repetição, data) cujo arquivo ainda não existe."""
    raiz = raiz or C.AI_DECISIONS_DIR
    out = []
    for modo in modos:
        for var in variantes:
            pasta_p = PROMPTS / f"{modo}_{var}"
            if not pasta_p.exists():
                raise SystemExit(f"Prompts não encontrados em {pasta_p}. Rode ai/make_prompt.py primeiro.")
            for arq in sorted(pasta_p.glob("*.txt")):
                data = arq.stem.split("_", 1)[1]
                for k in range(1, reps + 1):
                    destino = raiz / ia / f"{modo}_{var}" / f"rep{k:02d}" / f"{data}.json"
                    if not destino.exists():
                        out.append({"ia": ia, "modo": modo, "var": var, "rep": k, "data": data,
                                    "prompt": arq, "destino": destino})
    return out


def chamar_com_repeticao(prov, prompt: str, esq: dict, espera=time.sleep):
    for t in range(TENTATIVAS):
        try:
            return prov.chamar(prompt, esq)
        except P.ErroTemporario as e:
            if t == TENTATIVAS - 1:
                raise
            atraso = min(2 ** t + random.uniform(0, 1), 60)
            print(f"  [{prov.nome}] erro temporário ({str(e)[:80]}); nova tentativa em {atraso:.0f}s")
            espera(atraso)


def executar_tarefa(prov, t: dict, raiz: Path, espera=time.sleep) -> dict:
    texto, meta = chamar_com_repeticao(prov, t["prompt"].read_text(encoding="utf-8"), P.esquema(t["modo"]), espera)
    agora = datetime.now().isoformat(timespec="seconds")
    t["destino"].parent.mkdir(parents=True, exist_ok=True)
    bruta = t["destino"].parent / "brutas" / t["destino"].name
    bruta.parent.mkdir(exist_ok=True)
    meta |= {"ia": prov.nome, "modelo_pedido": prov.modelo, "data_carteira": t["data"], "modo": t["modo"],
             "variante": t["var"], "repeticao": t["rep"], "coletado_em": agora, "config": prov.config_registrada(),
             "texto": texto}
    bruta.write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    t["destino"].write_text(texto, encoding="utf-8")          # resposta exatamente como veio
    linha = {k: meta.get(k) for k in ("coletado_em", "data_carteira", "modo", "variante", "repeticao",
                                      "modelo_devolvido", "motivo_parada", "tokens_entrada", "tokens_saida", "latencia_s")}
    with _trava:
        log = raiz / prov.nome / "log_coleta.csv"
        novo = not log.exists()
        with open(log, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(linha))
            if novo:
                w.writeheader()
            w.writerow(linha)
    return meta


def atualizar_info(prov, raiz: Path):
    """Resume a coleta da IA em ai_decisions/<ia>/info.json a partir das respostas brutas."""
    brutas = [json.loads(p.read_text(encoding="utf-8")) for p in (raiz / prov.nome).glob("*/rep*/brutas/*.json")]
    if not brutas:
        return
    datas = sorted(b["coletado_em"] for b in brutas)
    info = {
        "provedor": prov.provedor, "modelo_pedido": prov.modelo,
        "modelos_devolvidos": sorted({str(b.get("modelo_devolvido")) for b in brutas}),
        "config": prov.config_registrada(), "coleta_inicio": datas[0], "coleta_fim": datas[-1],
        "chamadas": len(brutas),
        "tokens_entrada": sum(b.get("tokens_entrada") or 0 for b in brutas),
        "tokens_saida": sum(b.get("tokens_saida") or 0 for b in brutas),
        "motivos_parada": {m: sum(1 for b in brutas if str(b.get("motivo_parada")) == m)
                           for m in sorted({str(b.get("motivo_parada")) for b in brutas})},
    }
    (raiz / prov.nome / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")


def coletar(prov, lista: list[dict], raiz: Path, paralelo: int, espera=time.sleep) -> tuple[int, str | None]:
    """Executa as tarefas de uma IA. Para no primeiro erro definitivo. Retorna (feitas, erro)."""
    feitas, erro, parar = 0, None, threading.Event()

    def rodar(t):
        if parar.is_set():
            return None
        return executar_tarefa(prov, t, raiz, espera)

    with ThreadPoolExecutor(max_workers=paralelo) as ex:
        futuros = [ex.submit(rodar, t) for t in lista]
        for f in as_completed(futuros):
            try:
                if f.result() is not None:
                    feitas += 1
                    if feitas % 20 == 0 or feitas == len(lista):
                        print(f"  [{prov.nome}] {feitas}/{len(lista)}")
            except (P.ErroDefinitivo, P.ErroTemporario) as e:
                if not parar.is_set():
                    erro = str(e)
                    parar.set()
                    print(f"  [{prov.nome}] PAROU: {erro}")
    atualizar_info(prov, raiz)
    return feitas, erro


def provedores_escolhidos(nomes) -> list:
    out = []
    for nome in nomes:
        cfg = C.IA_MODELOS[nome]
        if not cfg["modelo"]:
            print(f"{nome}: modelo ainda não definido em config.IA_MODELOS (rode --listar). Pulando.")
            continue
        prov = P.criar(nome, cfg, C.IA_SYSTEM_PROMPT)
        if not prov.tem_chave():
            falta = "Claude Code não encontrado" if cfg["provedor"] == "claude_code" else \
                f"variável {P.ENV_CHAVE[cfg['provedor']]} não definida"
            print(f"{nome}: {falta}. Pulando.")
            continue
        out.append(prov)
    return out


def listar(nomes):
    for nome in nomes:
        cfg = C.IA_MODELOS[nome]
        prov = P.criar(nome, {**cfg, "modelo": cfg["modelo"] or "-"}, C.IA_SYSTEM_PROMPT)
        if not prov.tem_chave():
            print(f"\n{nome}: variável {P.ENV_CHAVE[cfg['provedor']]} não definida.")
            continue
        try:
            ids = prov.listar()
            print(f"\n{nome} ({cfg['provedor']}), {len(ids)} modelos; configurado: {cfg['modelo']}")
            print("  " + "\n  ".join(ids))
        except Exception as e:
            print(f"\n{nome}: não foi possível listar ({type(e).__name__}: {str(e)[:150]})")


def estimar(provs, modos, variantes, reps):
    raiz = C.DATA_DIR / "estimativas"           # fora de ai_decisions: não conta como repetição
    print(f"\nEstimativa: 1 chamada real por IA e modo; total = {reps} repetições × datas × variantes")
    for prov in provs:
        for modo in modos:
            prompts = sorted((PROMPTS / f"{modo}_{variantes[0]}").glob("*.txt"))
            t = {"ia": prov.nome, "modo": modo, "var": variantes[0], "rep": 0, "data": "estimativa",
                 "prompt": prompts[len(prompts) // 2], "destino": raiz / prov.nome / modo / "rep00" / "estimativa.json"}
            try:
                meta = executar_tarefa(prov, t, raiz)
            except P.ErroDefinitivo as e:
                print(f"{prov.nome} {modo}: ERRO {e}")
                continue
            n = len(prompts) * reps * len(variantes)
            te, ts = meta.get("tokens_entrada") or 0, meta.get("tokens_saida") or 0
            preco = C.IA_MODELOS[prov.nome]["preco"]
            if prov.provedor == "claude_code":
                custo = (f"assinatura, sem custo de API (equivalente a US$ "
                         f"{n * (meta.get('custo_equivalente_usd') or 0):,.2f} se fosse pela API)")
            elif preco:
                custo = f"US$ {n * (te * preco[0] + ts * preco[1]) / 1e6:,.2f}"
            else:
                custo = "preço não configurado"
            print(f"{prov.nome:8} {modo:9} | {meta.get('modelo_devolvido')} | {te:,} tokens entrada, {ts:,} saída por chamada "
                  f"| {n} chamadas | {custo} | resposta {'JSON' if meta['texto'].strip().startswith('{') else 'NÃO-JSON'} "
                  f"({meta.get('motivo_parada')}, {meta['latencia_s']}s)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--listar", action="store_true")
    g.add_argument("--estimar", action="store_true")
    g.add_argument("--executar", action="store_true")
    ap.add_argument("--ias", default=",".join(C.IA_MODELOS))
    ap.add_argument("--modos", default="livre,markowitz")
    ap.add_argument("--variantes", default="anon")
    ap.add_argument("--reps", type=int, default=C.IA_REPETICOES)
    ap.add_argument("--paralelo", type=int, default=None, help="chamadas simultâneas por IA (padrão: config)")
    a = ap.parse_args()
    ias, modos, variantes = a.ias.split(","), a.modos.split(","), a.variantes.split(",")

    if a.listar:
        return listar(ias)
    provs = provedores_escolhidos(ias)
    if not provs:
        raise SystemExit("Nenhuma IA pronta para coletar.")
    if a.estimar:
        return estimar(provs, modos, variantes, a.reps)

    resultados = {}
    with ThreadPoolExecutor(max_workers=len(provs)) as ex:
        fut = {}
        for prov in provs:
            lista = tarefas(prov.nome, modos, variantes, a.reps)
            print(f"{prov.nome}: {len(lista)} chamadas pendentes ({prov.modelo})")
            par = a.paralelo or C.IA_MODELOS[prov.nome].get("paralelo", C.IA_PARALELO)
            fut[ex.submit(coletar, prov, lista, C.AI_DECISIONS_DIR, par)] = prov.nome
        for f in as_completed(fut):
            resultados[fut[f]] = f.result()
    print("\nResumo:")
    for nome, (feitas, erro) in resultados.items():
        print(f"  {nome}: {feitas} respostas novas" + (f"; parou: {erro}" if erro else ""))
    if any(e for _, e in resultados.values()):
        print("Rode o mesmo comando de novo para continuar de onde parou.")
    print("Próximo passo: python run.py (simula as carteiras e atualiza o site).")


if __name__ == "__main__":
    main()

"""
O que o Boris responde que nenhum outro agente responde.

- **onde_subiu** — onde subiu o contato. Separa a variação em duas partes que
  pedem donos diferentes: a que veio de vender mais (efeito pedidos) e a que
  veio de mais gente chamando por pedido (efeito problema), e localiza a
  segunda em motivo x região. Nenhuma dimensão sozinha faz isso: pedido não
  tem motivo, então a cascata genérica recusa a quebra.
- **rapido_resolve** — responder mais rápido está resolvendo? Compara
  velocidade, resolução e CSAT de cada canal com o mesmo período do ano
  anterior, para a sazonalidade não entrar na conta.

As duas contas são funções puras, usadas pelo chat E pela aba
(`telas_cx.py`): é o que garante que o número seja o mesmo.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta
from typing import Any, Optional

import pandas as pd

from .. import i18n
from ..dados import Filtros, agregar, periodo_disponivel
from ..formatacao import pct
from ..i18n import L, V
from ..periodos import montar_preset

INTENCOES = {
    "onde_subiu": "onde o contato subiu ou caiu, por motivo e região, "
                  "separando efeito de pedidos de efeito de problema",
    "rapido_resolve": "se responder mais rápido está resolvendo, por canal",
}

ONDE = re.compile(
    r"onde (que )?(o |os )?(contatos? )?(subiu|subiram|aumentou|aumentaram|"
    r"cresceu|cresceram|caiu|cairam)"
    r"|o que (fez|esta fazendo) (o |os )?(contatos?|chamados|volume)"
    r"|where did (the )?(contacts?|tickets|volume) (go up|rise|increase|grow|"
    r"go down|fall|drop)")
RAPIDO = re.compile(
    r"(mais rapido|velocidade|rapidez|robo|\bbot\b|chatbot).*"
    r"(resolv|melhor|adiant|funciona|valeu|vale)"
    r"|(faster|speed|\bbot\b|chatbot).*(solv|resolv|help|work|worth)")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def interpretar(pergunta: str, ctx) -> Optional[dict[str, Any]]:
    t = _norm(pergunta)
    if RAPIDO.search(t):
        return {"intencao": "rapido_resolve", "metrica": "resolvido"}
    if ONDE.search(t):
        return {"intencao": "onde_subiu", "metrica": "contatos"}
    return None


# --------------------------------------------------------------------------- #
# Contas
# --------------------------------------------------------------------------- #

def onde_subiu(con, dom, comp, filtros: Optional[Filtros] = None
               ) -> dict[str, Any]:
    """
    Variação de contatos = efeito pedidos + efeito problema, fechando em zero.

    Por célula motivo x região, com P = pedidos da região e t = contatos ÷ P:
        efeito pedidos  = (P1 - P0) · t0
        efeito problema = P1 · (t1 - t0)

    Filtro de motivo, canal ou turno vale só para o contato: aplicado ao
    pedido, zeraria o denominador.
    """
    filtros = filtros or Filtros()
    do_pedido = Filtros({k: v for k, v in filtros.valores.items()
                         if dom.dim_vale("pedidos", k)})
    a, b = comp.anterior, comp.atual

    def _ler(j):
        c = agregar(con, dom, ["contatos"], j.inicio, j.fim,
                    dims=["motivo", "regiao"], filtros=filtros)
        p = agregar(con, dom, ["pedidos"], j.inicio, j.fim, dims=["regiao"],
                    filtros=do_pedido)
        return (c.set_index(["motivo", "regiao"])["contatos"].astype(float),
                p.set_index("regiao")["pedidos"].astype(float))

    c0, p0 = _ler(a)
    c1, p1 = _ler(b)
    t = pd.DataFrame({"antes": c0, "agora": c1}).fillna(0).reset_index()
    t["p0"], t["p1"] = t["regiao"].map(p0), t["regiao"].map(p1)
    t = t.dropna(subset=["p0", "p1"])
    t = t[(t["p0"] > 0) & (t["p1"] > 0)]
    t["taxa0"], t["taxa1"] = t["antes"] / t["p0"], t["agora"] / t["p1"]
    t["ef_pedidos"] = (t["p1"] - t["p0"]) * t["taxa0"]
    t["ef_problema"] = t["p1"] * (t["taxa1"] - t["taxa0"])
    t["delta"] = t["agora"] - t["antes"]
    t = t.sort_values("ef_problema", ascending=False).reset_index(drop=True)
    return {"celulas": t, "antes": t["antes"].sum(), "agora": t["agora"].sum(),
            "delta": t["delta"].sum(), "ef_pedidos": t["ef_pedidos"].sum(),
            "ef_problema": t["ef_problema"].sum(), "comp": comp}


def _ano_antes(d: date) -> date:
    return d - timedelta(days=364)     # 52 semanas: mesmo dia da semana


def rapido_resolve(con, dom, inicio: date, fim: date,
                   filtros: Optional[Filtros] = None) -> dict[str, Any]:
    dmin, _ = periodo_disponivel(con)
    i0, f0 = _ano_antes(inicio), _ano_antes(fim)
    if i0 < dmin:
        return {"canais": pd.DataFrame(), "base": (i0, f0)}
    ms = ["tempo_resposta", "resolvido", "csat", "contatos"]
    q = lambda i, f: agregar(con, dom, ms, i, f, dims=["canal"],  # noqa: E731
                             filtros=filtros).set_index("canal")[ms]
    t = q(inicio, fim).join(q(i0, f0), rsuffix="_0", how="inner").reset_index()
    t = t.astype({c: float for c in t.columns if c != "canal"})
    for m in ("resolvido", "csat"):
        t[f"d_{m}"] = t[m] - t[f"{m}_0"]
    t["d_tempo"] = t["tempo_resposta"] / t["tempo_resposta_0"] - 1
    return {"canais": t.sort_values("d_tempo").reset_index(drop=True),
            "base": (i0, f0)}


# --------------------------------------------------------------------------- #
# Leitura
# --------------------------------------------------------------------------- #

def _n(x: float, sinal: bool = False) -> str:
    s = i18n.num(abs(x), 0)
    return (("+" if x > 0 else "−" if x < 0 else "") + s) if sinal else s


def _pp(x: float) -> str:
    s = i18n.num(abs(x) * 100, 1)
    return ("+" if x > 0 else "−") + s + L(" p.p.", " pp")


def ler_onde(r: dict[str, Any]) -> list[str]:
    c = r["celulas"]
    if c.empty:
        return [L("Com esse filtro não sobra contato para comparar.",
                  "With this filter there are no contacts left to compare.")]
    j1, j0 = r["comp"].atual, r["comp"].anterior
    sobe = r["delta"] >= 0
    linhas = [L(
        f"De {i18n.data(j0.inicio)}–{i18n.data(j0.fim)} para "
        f"{i18n.data(j1.inicio)}–{i18n.data(j1.fim)}, os contatos foram de "
        f"{_n(r['antes'])} para **{_n(r['agora'])}** "
        f"({_n(r['delta'], True)}).",
        f"From {i18n.data(j0.inicio)}–{i18n.data(j0.fim)} to "
        f"{i18n.data(j1.inicio)}–{i18n.data(j1.fim)}, contacts went from "
        f"{_n(r['antes'])} to **{_n(r['agora'])}** "
        f"({_n(r['delta'], True)}).")]
    gente = ("mais", "more") if r["ef_problema"] >= 0 else ("menos", "fewer")
    linhas.append(L(
        f"Dessa variação, {_n(r['ef_pedidos'], True)} vem do **número de "
        f"pedidos** e **{_n(r['ef_problema'], True)}** de {gente[0]} gente "
        f"chamando **por pedido**. É a segunda parte que o atendimento e as "
        f"áreas conseguem resolver.",
        f"Of that change, {_n(r['ef_pedidos'], True)} comes from the **number "
        f"of orders** and **{_n(r['ef_problema'], True)}** from {gente[1]} "
        f"people reaching out **per order**. The second part is the one "
        f"support and the other teams can fix."))
    k = c.iloc[0]
    if k["ef_problema"] <= 0:
        linhas.append(L("Nenhuma combinação de motivo e região chama mais por "
                        "pedido do que antes.",
                        "No reason and region pair is calling more per order "
                        "than before."))
        return linhas
    m, reg = V(k["motivo"]), V(k["regiao"])
    linhas.append(L(
        f"Onde mais subiu: **{m} · {reg}**, {_n(k['ef_problema'], True)} "
        f"contatos além do que os pedidos explicam. Lá eram "
        f"{pct(k['taxa0'], 1, False)} dos pedidos com esse contato e agora "
        f"são {pct(k['taxa1'], 1, False)}.",
        f"Where it rose the most: **{m} · {reg}**, "
        f"{_n(k['ef_problema'], True)} contacts beyond what orders explain. "
        f"It was {pct(k['taxa0'], 1, False)} of orders with this contact and "
        f"now it is {pct(k['taxa1'], 1, False)}."))
    resto = r["ef_problema"] - k["ef_problema"]
    if sobe and r["ef_problema"] > 0:
        linhas.append(L(
            f"Todas as outras combinações somadas dão {_n(resto, True)}.",
            f"All the other pairs together add up to {_n(resto, True)}."))
    linhas.append("**" + L("O que fazer:", "What to do:") + "** "
                  + _acao(k["motivo"], reg))
    return linhas


def _acao(motivo: str, reg: str) -> str:
    acoes = {
        "Onde está meu pedido": (
            f"o contato é consequência de entrega. Levar para Logística os "
            f"pedidos da região {reg} e, enquanto não resolve, avisar o cliente antes "
            f"de ele perguntar.",
            f"the contact is a consequence of delivery. Take the {reg} orders "
            f"to Logistics and, until it's fixed, tell the customer before "
            f"they ask."),
        "Reembolso": (
            f"conferir com Financeiro o prazo de estorno na região {reg} e mostrar o "
            f"andamento para o cliente.",
            f"check refund lead time in {reg} with Finance and show the "
            f"customer the progress."),
        "Produto com defeito": (
            f"abrir por produto e fornecedor na região {reg} antes de treinar "
            f"atendente: a causa costuma estar no lote.",
            f"split by product and supplier in {reg} before training agents: "
            f"the cause is usually in the batch."),
    }
    pt, en_ = acoes.get(motivo, (
        f"ler uma amostra de conversas desse motivo na região {reg} e levar a causa "
        f"para a área dona.",
        f"read a sample of conversations for this reason in {reg} and take "
        f"the cause to the team that owns it."))
    return L(pt, en_)


def ler_rapido(r: dict[str, Any]) -> list[str]:
    t = r["canais"]
    i0, f0 = r["base"]
    if t.empty:
        return [L("Para responder isso eu comparo com o mesmo período do ano "
                  "anterior, e a base não vai tão longe. Escolhe um período "
                  "de março de 2026 em diante.",
                  "To answer this I compare with the same period a year "
                  "earlier, and the data doesn't go back that far. Pick a "
                  "period from March 2026 on.")]
    k = t.iloc[0]
    canal = V(k["canal"])
    linhas = [L(f"Comparei cada canal com o mesmo período do ano anterior "
                f"({i18n.data(i0)} a {i18n.data(f0)}).",
                f"I compared each channel with the same period a year earlier "
                f"({i18n.data(i0)} to {i18n.data(f0)}).")]
    if k["d_tempo"] > -.15:
        linhas.append(L("Nenhum canal ficou claramente mais rápido, então "
                        "ainda não dá para responder.",
                        "No channel got clearly faster, so there's no answer "
                        "yet."))
        return linhas
    piorou = k["d_resolvido"] < -.02
    linhas.append(L(
        f"**{'Não' if piorou else 'Não há sinal de piora'} no {canal}**: a 1ª "
        f"resposta foi de {i18n.num(k['tempo_resposta_0'], 1)} para "
        f"{i18n.num(k['tempo_resposta'], 1)} min, a resolução no 1º contato "
        f"variou {_pp(k['d_resolvido'])} (hoje "
        f"{pct(k['resolvido'], 1, False)}) e o CSAT, "
        f"{_pp(k['d_csat']).rstrip('.')}.",
        f"**{'No' if piorou else 'No sign of worsening'}, on {canal}**: first "
        f"response went from {i18n.num(k['tempo_resposta_0'], 1)} to "
        f"{i18n.num(k['tempo_resposta'], 1)} min, first-contact resolution "
        f"moved {_pp(k['d_resolvido'])} (now {pct(k['resolvido'], 1, False)}) "
        f"and CSAT, {_pp(k['d_csat'])}."))
    if piorou:
        linhas.append(L(
            "Coincide com a entrada do robô no chat, em março de 2026. É um "
            "antes e depois, não um teste: os outros canais, que não mudaram, "
            "servem de referência na tabela.",
            "It coincides with the chat bot going live in March 2026. This is "
            "a before and after, not a test: the other channels, which didn't "
            "change, are the reference in the table."))
        linhas.append(L(
            "**O que fazer:** ver em quais motivos o robô não resolve e passar "
            "esses direto para uma pessoa. E acompanhar resolução junto com "
            "tempo de resposta.",
            "**What to do:** find the reasons the bot doesn't solve and send "
            "those straight to a person. And track resolution together with "
            "response time."))
    return linhas


def tabela_onde(r, n: int = 8) -> pd.DataFrame:
    t = r["celulas"].head(n)
    return pd.DataFrame({
        L("Motivo", "Reason"): t["motivo"].map(V),
        L("Região", "Region"): t["regiao"].map(V),
        L("Antes", "Before"): t["antes"].astype(int),
        L("Agora", "Now"): t["agora"].astype(int),
        L("Por ter mais pedidos", "From more orders"):
            t["ef_pedidos"].round(0).astype(int),
        L("Por ter mais problema", "From more problems"):
            t["ef_problema"].round(0).astype(int)})


def tabela_rapido(r) -> Optional[pd.DataFrame]:
    t = r["canais"]
    if t.empty:
        return None
    p = lambda s: [pct(x, 1, False) for x in s]  # noqa: E731
    m = lambda s: [i18n.num(x, 1) for x in s]    # noqa: E731
    return pd.DataFrame({
        L("Canal", "Channel"): t["canal"].map(V),
        L("1ª resposta antes (min)", "First response before (min)"):
            m(t["tempo_resposta_0"]),
        L("1ª resposta agora (min)", "First response now (min)"):
            m(t["tempo_resposta"]),
        L("Resolvido antes", "Resolved before"): p(t["resolvido_0"]),
        L("Resolvido agora", "Resolved now"): p(t["resolvido"]),
        L("CSAT antes", "CSAT before"): p(t["csat_0"]),
        L("CSAT agora", "CSAT now"): p(t["csat"])})


def executar(con, plano: dict[str, Any], ctx):
    dom = ctx.dominio
    fatos: dict[str, Any] = {
        "dominio": dom.nome, "intencao": plano["intencao"],
        "filtros_ativos": ctx.filtros.resumo(dom),
        "aviso_de_dado": L("Domínio com dado SIMULADO.",
                           "SIMULATED data domain.")}
    if plano["intencao"] == "onde_subiu":
        r = onde_subiu(con, dom, montar_preset(plano["preset"], ctx.fim),
                       ctx.filtros)
        linhas, tab = ler_onde(r), tabela_onde(r)
    else:
        r = rapido_resolve(con, dom, ctx.inicio, ctx.fim, ctx.filtros)
        linhas, tab = ler_rapido(r), tabela_rapido(r)
    fatos["leitura"] = linhas
    if tab is not None:
        fatos["tabela"] = tab.to_dict("records")
    return fatos, tab, None, linhas

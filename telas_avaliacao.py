"""A aba "O agente acerta?": a nota do agente e onde ele ainda erra.

Só desenha. As perguntas e a correção estão em `vulcano/avaliacao.py`. A tela
abre com o resultado guardado em data/avaliacao.json, porque o Streamlit
executa todas as abas a cada clique; o botão refaz a prova na hora."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from vulcano import avaliacao as av
from vulcano import i18n
from vulcano.dominios import listar
from vulcano.estilo import md, nota
from vulcano.formatacao import pct
from vulcano.i18n import L


def _de(linhas, conjunto):
    return [x for x in linhas if x.get("conjunto", "inicial") == conjunto]


def _frac(linhas) -> str:
    ok, n = av.placar(linhas)
    return f"{pct(ok / n, 0, False)} ({ok}/{n})" if n else "—"


def resumo_capa() -> None:
    """Uma linha na capa, com a nota de todos os agentes juntos."""
    atual = av.ler_salvo().get("atual")
    if not atual:
        return
    todas = [x for v in atual.values() for x in v]
    novas = _de(todas, "novas")
    st.markdown(L("#### E os agentes acertam?", "#### Do the agents get it right?"))
    st.markdown(md(L(
        f"Cada agente responde uma prova com resposta conhecida. Nas "
        f"perguntas que ninguém usou para corrigir nada, o acerto é de "
        f"**{_frac(novas)}**. O que ainda erra está à vista, na aba "
        f"**O agente acerta?** de cada domínio.",
        f"Each agent takes a test with known answers. On questions nobody "
        f"used to fix anything, accuracy is **{_frac(novas)}**. What they "
        f"still get wrong is on display, in each domain's **Does the agent "
        f"get it right?** tab.")))
    st.dataframe(pd.DataFrame([{
        L("Agente", "Agent"): d.agente_nome, L("Domínio", "Domain"): d.nome,
        L("Perguntas novas", "New questions"): _frac(_de(atual[d.chave], "novas")),
        L("Todas as perguntas", "All questions"): _frac(atual[d.chave]),
    } for d in listar() if d.chave in atual]), hide_index=True,
        use_container_width=True)


def _erros(linhas) -> pd.DataFrame:
    return pd.DataFrame([{
        L("Pergunta", "Question"): x["pergunta"],
        L("O que deu errado", "What went wrong"): L(*av.ERROS[x["erro"]]),
    } for x in linhas if x["erro"]])


def aba_avaliacao(con, dom) -> None:
    salvo = av.ler_salvo()
    ini, fim = av.periodo(con)
    ch = f"av_agora_{dom.chave}_{("en" if i18n.en() else "pt")}"
    st.markdown(L(f"#### {dom.agente_nome} acerta?",
                  f"#### Does {dom.agente_nome} get it right?"))
    st.markdown(md(L(
        f"São {len(av.CASOS[dom.chave]) + len(av.CASOS_NOVOS[dom.chave])} "
        f"perguntas com resposta conhecida, sobre {i18n.data(ini)} a "
        f"{i18n.data(fim)} e sem filtro. Para acertar, "
        f"{dom.agente_artigo} {dom.agente_nome} tem que entender o que foi "
        f"perguntado e escrever o **mesmo número do painel**. Esse número "
        f"ainda é conferido com um SQL escrito à parte. Em algumas perguntas o "
        f"certo é **recusar**.",
        f"There are "
        f"{len(av.CASOS[dom.chave]) + len(av.CASOS_NOVOS[dom.chave])} "
        f"questions with known answers, over {i18n.data(ini)} to "
        f"{i18n.data(fim)} with no filter. To pass, {dom.agente_nome} has to "
        f"understand what was asked and write the **same number as the "
        f"dashboard**. That number is also checked against separately written "
        f"SQL. For some questions the right answer is to **decline**.")))
    if st.button(L("Refazer a prova agora", "Retake the test now"),
                 key=f"av_btn_{dom.chave}"):
        with st.spinner(L("Fazendo as perguntas...", "Asking the questions...")):
            st.session_state[ch] = av.avaliar(con, dom)
    linhas = st.session_state.get(ch) or salvo.get("atual", {}).get(dom.chave)
    if not linhas:
        return
    if ch in st.session_state:
        st.caption(L("Resultado de agora.", "Result from just now."))

    antes = salvo.get("inicial", {}).get(dom.chave, [])
    c1, c2, c3 = st.columns(3)
    c1.metric(L("Perguntas novas", "New questions"),
              _frac(_de(linhas, "novas")))
    c1.caption(L("Nenhuma foi usada para corrigir o agente. É a nota que vale.",
                 "None was used to fix the agent. This is the score that "
                 "counts."))
    c2.metric(L("Primeira prova, hoje", "First test, today"),
              _frac(_de(linhas, "inicial")))
    c2.caption(L("Os erros dela foram corrigidos, então esta nota é otimista.",
                 "Its errors were fixed, so this score is optimistic."))
    c3.metric(L("Primeira prova, antes de corrigir",
                "First test, before fixes"), _frac(antes))
    c3.caption(L("A primeira rodada, guardada como saiu.",
                 "The first run, kept as it came out."))

    esq, dir_ = st.columns(2, gap="large")
    with esq:
        st.markdown(L("##### Acerto por tipo de pergunta",
                      "##### Accuracy by kind of question"))
        t = av.tabela_por_tipo(linhas)
        st.dataframe(pd.DataFrame({
            L("Tipo", "Kind"): [L(*av.TIPOS[k]) for k in t.index],
            L("Acertos", "Correct"): [f"{int(a)}/{int(b)}" for a, b in
                                      zip(t["sum"], t["count"])],
        }), hide_index=True, use_container_width=True)
    with dir_:
        st.markdown(L("##### Onde ainda erra", "##### What it still gets wrong"))
        e = _erros(linhas)
        if e.empty:
            st.markdown(L("Nenhum erro nestas perguntas. São poucas, então "
                          "isso não quer dizer que nunca erra.",
                          "No errors on these questions. There are few of "
                          "them, so it doesn't mean it never gets it wrong."))
        else:
            st.dataframe(e, hide_index=True, use_container_width=True)

    with st.expander(L("Todas as perguntas e os números",
                       "All the questions and numbers")):
        st.dataframe(pd.DataFrame([{
            L("Pergunta", "Question"): x["pergunta"],
            L("Tipo", "Kind"): L(*av.TIPOS[x["tipo"]]),
            L("Acertou", "Correct"): "✓" if not x["erro"] else "✗",
            L("Agente", "Agent"): x["agente"] or "—",
            L("Painel", "Dashboard"): x["painel"] or "—",
            L("SQL à parte", "Separate SQL"): x["referencia"] or "—",
        } for x in linhas]), hide_index=True, use_container_width=True)
    st.markdown(nota(L(
        "<b>O que esta prova não mede.</b> Ela testa o interpretador sem LLM, "
        "que é a rede de segurança do agente. Com a chave da OpenAI ligada, o "
        "modelo interpreta e escreve a resposta, e pode acertar ou errar "
        "perguntas diferentes; <code>scripts/avaliar_agentes.py --llm</code> "
        "mede esse caminho. Clareza e tom do texto também ficam de fora.",
        "<b>What this test doesn't measure.</b> It tests the interpreter "
        "without the LLM, which is the agent's safety net. With the OpenAI key "
        "on, the model interprets and writes the answer, and may get different "
        "questions right or wrong; <code>scripts/avaliar_agentes.py "
        "--llm</code> measures that path. Clarity and tone are also left "
        "out.")), unsafe_allow_html=True)

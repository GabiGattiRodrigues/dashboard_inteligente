"""A aba própria de CX: onde subiu o contato, e se a pressa resolveu.

Só desenha. As contas estão em `vulcano/cx/agente.py`, as mesmas do chat."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from vulcano import graficos as g
from vulcano import i18n
from vulcano.cx import agente as cx
from vulcano.estilo import md
from vulcano.formatacao import pct
from vulcano.i18n import L, V


def aba_motivos(con, dom, inicio, fim, comp, filtros) -> None:
    st.markdown(L("#### Onde subiu o contato", "#### Where contacts went up"))
    r = cx.onde_subiu(con, dom, comp, filtros)
    c1, c2 = st.columns([1, 1.25], gap="large")
    with c1:
        st.markdown(md("\n\n".join(cx.ler_onde(r))))
    with c2:
        t = r["celulas"]
        if not t.empty:
            m = t.pivot(index="motivo", columns="regiao", values="ef_problema")
            m = m.loc[m.abs().max(axis=1).sort_values().index].fillna(0)
            m = m[m.abs().max().sort_values(ascending=False).index]
            lim = max(float(m.abs().max().max()), 1)
            fig = go.Figure(go.Heatmap(
                z=m.values, x=[V(x) for x in m.columns],
                y=[V(x) for x in m.index], zmin=-lim, zmax=lim,
                colorscale=[[0, g.POSITIVO], [.5, "#f5f8fc"], [1, g.NEGATIVO]],
                text=[[f"{x:+.0f}" for x in lin] for lin in m.values],
                texttemplate="%{text}", showscale=False, xgap=2, ygap=2,
                hovertemplate="%{y} · %{x}<br>%{text}<extra></extra>"))
            g._base(fig, 350, L("Contatos a mais (ou a menos) que os pedidos "
                                "não explicam",
                                "Extra (or fewer) contacts that orders don't "
                                "explain"))
            fig.update_yaxes(showgrid=False)
            st.plotly_chart(fig, use_container_width=True, key="cx_mapa")
            st.caption(L("Vermelho: mais gente chamando por pedido. Azul: "
                         "menos gente.",
                         "Red: more people reaching out per order. Blue: "
                         "fewer people."))
    if not r["celulas"].empty:
        with st.expander(L("A conta, motivo por motivo",
                           "The math, reason by reason")):
            st.dataframe(cx.tabela_onde(r, 40), hide_index=True,
                         use_container_width=True)

    st.divider()
    st.markdown(L("#### Responder mais rápido está resolvendo?",
                  "#### Is replying faster solving it?"))
    v = cx.rapido_resolve(con, dom, inicio, fim, filtros)
    st.markdown(md("\n\n".join(cx.ler_rapido(v))))
    t = v["canais"]
    if t.empty:
        return
    cols = st.columns(2, gap="large")
    for col, (mk, titulo) in zip(cols, (
            ("resolvido", L("Resolvido no 1º contato",
                            "First-contact resolution")),
            ("csat", "CSAT"))):
        fig = go.Figure()
        for suf, nome, cor in (("_0", L("Um ano antes", "A year earlier"),
                                g.EIXO),
                               ("", L("Agora", "Now"), g.SERIE[0])):
            fig.add_bar(x=[V(x) for x in t["canal"]], y=t[mk + suf], name=nome,
                        marker_color=cor, textposition="outside",
                        text=[pct(x, 0, False) for x in t[mk + suf]])
        g._base(fig, 300, titulo)
        fig.update_layout(barmode="group", showlegend=True,
                          legend=dict(y=-.12, yanchor="top"))
        fig.update_yaxes(tickformat=".0%", range=[0, 1])
        with col:
            st.plotly_chart(fig, use_container_width=True, key=f"cx_v_{mk}")
    st.dataframe(cx.tabela_rapido(v), hide_index=True,
                 use_container_width=True)

"""
Avaliação dos agentes: perguntas com resposta conhecida.

Cada pergunta declara, à mão, o que o agente deveria entender (intenção,
métrica, dimensão) e, quando pede número, o SQL de referência escrito direto
sobre o fato, sem passar pela camada semântica. O acerto é medido em três
passos, e o primeiro que falha dá nome ao erro:

1. **entendeu** a pergunta?
2. o número escrito na resposta é o **mesmo do painel**?
3. o do painel é o mesmo do **SQL de referência**?

Há perguntas que o agente deve RECUSAR (assunto de fora, métrica que o domínio
não tem). Ali o acerto é não devolver número: responder com a métrica errada é
o pior erro possível, porque parece resposta.

O que isto mede e o que não mede: por padrão roda o interpretador
determinístico, o mesmo que serve de rede de segurança do LLM. Com
`usar_llm=True` (ver scripts/avaliar_agentes.py) mede o caminho com o modelo.
Clareza e tom do texto não são avaliados aqui.

O primeiro conjunto foi escrito antes da primeira execução. O resultado dessa primeira
rodada fica guardado ao lado do atual em `data/avaliacao.json`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from . import i18n
from .agente import Contexto, perguntar
from .dados import Filtros, agregar, periodo_disponivel
from .formatacao import numero
from .i18n import V

ARQUIVO = Path(__file__).resolve().parents[1] / "data" / "avaliacao.json"
DIAS = 90

# Responder uma destas não entrega número nenhum: é recusar, conversar ou
# explicar um conceito.
SEM_NUMERO = {"nao_entendi", "conversa", "catalogo", "explicacao", "definicao"}

TIPOS = {
    "numero": ("Número direto", "Direct number"),
    "informal": ("Do jeito que se fala", "The way people talk"),
    "ranking": ("Melhor, pior e quebra", "Best, worst and splits"),
    "leitura": ("Por quê e tendência", "Why and trend"),
    "ingles": ("Em inglês", "In English"),
    "recusa": ("Deveria recusar", "Should decline"),
}


@dataclass(frozen=True)
class Caso:
    pergunta: str
    tipo: str
    intencao: tuple[str, ...] = ("total",)
    metrica: Optional[str] = None
    dimensao: Optional[str] = None
    sql: str = ""            # referência: expressão sobre o fato
    ordem: str = ""          # "pior" | "melhor": quem tem de vir primeiro


def _n(q, m, sql, tipo="numero"):
    return Caso(q, tipo, ("total",), m, None, sql)


def _r(q, m, d, ordem=""):
    return Caso(q, "ranking", ("ranking",), m, d, "", ordem)


def _l(q, i, m, d=None, tipo="leitura"):
    return Caso(q, tipo, (i,), m, d)


def _x(q):
    return Caso(q, "recusa", tuple(SEM_NUMERO))


CASOS: dict[str, list[Caso]] = {
    "marketing": [
        _n("Quanto foi a receita?", "receita", "SUM(receita)"),
        _n("Qual o ticket médio?", "ticket_medio",
           "SUM(receita) / COUNT(DISTINCT order_id)"),
        _n("Qual a taxa de abertura dos e-mails?", "taxa_abertura",
           "SUM(aberturas) * 1.0 / SUM(envios)"),
        _n("quanto a gente vendeu?", "receita", "SUM(receita)", "informal"),
        _n("me fala qtos pedidos teve", "pedidos",
           "COUNT(DISTINCT order_id)", "informal"),
        _r("Qual canal tem o melhor ROAS?", "roas", "canal", "melhor"),
        _r("Quais estados têm a pior taxa de cancelamento?",
           "taxa_cancelamento", "estado", "pior"),
        _l("Por que a receita mudou?", "causa_raiz", "receita"),
        _l("O CAC está subindo?", "tendencia", "cac"),
        _n("What was the average ticket?", "ticket_medio",
           "SUM(receita) / COUNT(DISTINCT order_id)", "ingles"),
        _x("Quem ganhou a Copa de 2022?"),
        _x("Quanto custa um iPhone?"),
        _x("Qual foi o lucro líquido?"),
    ],
    "credito": [
        _n("Qual a originação?", "originacao", "SUM(valor_liberado)"),
        _n("Qual a taxa de aprovação?", "taxa_aprovacao",
           "SUM(aprovado) * 1.0 / SUM(propostas)"),
        _n("Quantos contratos foram fechados?", "contratos", "SUM(aprovado)"),
        _n("quanto a gente emprestou?", "originacao", "SUM(valor_liberado)",
           "informal"),
        _n("qual a taxa de juros que tão cobrando?", "juros_medio",
           "SUM(taxa_juros_am) / COUNT(taxa_juros_am)", "informal"),
        _r("Qual canal tem a pior taxa de aprovação?", "taxa_aprovacao",
           "canal", "pior"),
        _r("Qual produto tem o maior ticket médio?", "ticket_medio",
           "produto", "melhor"),
        _l("Por que a taxa de aprovação caiu?", "causa_raiz",
           "taxa_aprovacao"),
        _l("A originação está crescendo?", "tendencia", "originacao"),
        _n("What is the approval rate?", "taxa_aprovacao",
           "SUM(aprovado) * 1.0 / SUM(propostas)", "ingles"),
        _x("Qual a cotação do dólar hoje?"),
        _x("Quanto tivemos de fraude?"),
        _x("Me conta uma piada"),
    ],
    "produto": [
        _n("Qual a taxa de atraso?", "taxa_atraso",
           "SUM(CAST(atraso AS DOUBLE)) / COUNT(atraso)"),
        _n("Qual a nota média?", "nota_media",
           "SUM(review_score) * 1.0 / COUNT(review_score)"),
        _n("Qual o prazo de entrega?", "prazo_entrega",
           "SUM(dias_entrega) * 1.0 / COUNT(dias_entrega)"),
        _n("quanto tempo demora pra chegar o pedido?", "prazo_entrega",
           "SUM(dias_entrega) * 1.0 / COUNT(dias_entrega)", "informal"),
        _n("tá atrasando muito?", "taxa_atraso",
           "SUM(CAST(atraso AS DOUBLE)) / COUNT(atraso)", "informal"),
        _r("Qual região tem a pior nota média?", "nota_media", "regiao",
           "pior"),
        _r("Quais categorias mais atrasam?", "taxa_atraso", "categoria",
           "pior"),
        _l("Por que a nota média caiu?", "causa_raiz", "nota_media"),
        _l("O prazo de entrega está melhorando?", "tendencia",
           "prazo_entrega"),
        _n("What is the late delivery rate?", "taxa_atraso",
           "SUM(CAST(atraso AS DOUBLE)) / COUNT(atraso)", "ingles"),
        _x("Quantos usuários ativos tem no aplicativo?"),
        _x("Qual a previsão do tempo amanhã?"),
        _x("Quanto custa o frete para Portugal?"),
    ],
    "pld": [
        _n("Quantos alertas tivemos?", "alertas", "SUM(alertas)"),
        _n("Qual o valor envolvido?", "valor_envolvido",
           "SUM(valor_envolvido)"),
        _n("Quantos clientes foram alertados?", "clientes_alertados",
           "COUNT(DISTINCT cliente_id)"),
        _n("quanto virou falso positivo?", "taxa_falso_positivo",
           "SUM(descartado_m) * 1.0 / COUNT(descartado_m)", "informal"),
        _n("quantas a gente mandou pro Coaf?", "comunicacoes",
           "SUM(comunicado_maduro)", "informal"),
        _r("Qual regra gera mais alertas?", "alertas", "regra"),
        _r("Qual regra tem a pior taxa de falso positivo?",
           "taxa_falso_positivo", "regra", "pior"),
        _l("Por que os alertas subiram?", "causa_raiz", "alertas"),
        _l("O falso positivo está crescendo?", "tendencia",
           "taxa_falso_positivo"),
        _n("How many alerts did we have?", "alertas", "SUM(alertas)",
           "ingles"),
        _x("Quantos funcionários tem no time de compliance?"),
        _x("Quanto foi o faturamento do banco?"),
        _x("Qual o melhor restaurante de São Paulo?"),
    ],
    "people": [
        _n("Quantos desligamentos tivemos?", "desligamentos",
           "SUM(desligamento)"),
        _n("Qual o absenteísmo?", "absenteismo",
           "SUM(horas_ausencia) / SUM(horas_previstas)"),
        _n("Qual o salário médio?", "salario_medio",
           "SUM(salario) / SUM(ativo)"),
        _n("quanta gente trabalha aqui?", "headcount",
           "SUM(ativo) * 1.0 / COUNT(DISTINCT data)", "informal"),
        _n("quanto custa contratar alguém?", "custo_contratacao",
           "SUM(custo_contratacao) / SUM(admissao)", "informal"),
        _r("Qual área tem o pior eNPS?", "enps", "area", "pior"),
        _r("Qual área tem o maior absenteísmo?", "absenteismo", "area",
           "pior"),
        _l("Por que o turnover voluntário mudou?", "causa_raiz",
           "turnover_voluntario"),
        _l("O eNPS está caindo?", "tendencia", "enps"),
        _n("How many people left?", "desligamentos", "SUM(desligamento)",
           "ingles"),
        Caso("Quem vai pedir demissão?", "recusa", ("pessoa",)),
        _x("Quanto a empresa faturou?"),
        _x("Qual a capital da Austrália?"),
    ],
    "logistica": [
        _n("Qual o percentual de pedidos no prazo?", "pct_no_prazo",
           "SUM(no_prazo) * 1.0 / COUNT(*)"),
        _n("Qual o frete médio?", "frete_medio", "SUM(frete) / COUNT(*)"),
        _n("Quantos pedidos tivemos?", "pedidos", "COUNT(*)"),
        _n("quantos dias demora pra entregar?", "lead_time",
           "SUM(lead_time) * 1.0 / COUNT(lead_time)", "informal"),
        _n("o seller tá postando no prazo?", "pct_seller_no_prazo",
           "SUM(seller_no_prazo) * 1.0 / SUM(postou)", "informal"),
        _r("Qual região de destino tem o pior no prazo?", "pct_no_prazo",
           "regiao_destino", "pior"),
        _r("Qual origem tem o maior frete médio?", "frete_medio", "origem",
           "pior"),
        _l("Por que o no prazo caiu?", "causa_raiz", "pct_no_prazo"),
        _l("O lead time está melhorando?", "tendencia", "lead_time"),
        _n("What is the average freight?", "frete_medio",
           "SUM(frete) / COUNT(*)", "ingles"),
        _x("Quanto gastamos com combustível?"),
        _x("Quantos motoristas temos?"),
        _x("Quem descobriu o Brasil?"),
    ],
    "cx": [
        _n("Quantos contatos tivemos?", "contatos", "SUM(contato)"),
        _n("Qual a taxa de contato?", "taxa_contato",
           "SUM(contato) * 1.0 / SUM(pedidos)"),
        _n("Qual o CSAT?", "csat",
           "SUM(satisfeito) * 1.0 / SUM(respondeu_csat)"),
        _n("quanto tempo o cliente espera pra ser atendido?",
           "tempo_resposta", "SUM(min_resposta) / COUNT(min_resposta)",
           "informal"),
        _n("a gente resolve de primeira?", "resolvido",
           "SUM(resolvido_7d) * 1.0 / COUNT(resolvido_7d)", "informal"),
        _r("Qual motivo tem o pior CSAT?", "csat", "motivo", "pior"),
        _r("Qual canal tem a melhor resolução?", "resolvido", "canal",
           "melhor"),
        _l("Por que a taxa de contato subiu?", "causa_raiz", "taxa_contato"),
        _l("O CSAT está caindo?", "tendencia", "csat"),
        _n("What is the CSAT?", "csat",
           "SUM(satisfeito) * 1.0 / SUM(respondeu_csat)", "ingles"),
        _x("Quanto custa cada atendimento?"),
        _x("Quantos atendentes temos?"),
        _x("Qual o sentido da vida?"),
    ],
}


# Perguntas escritas DEPOIS da primeira rodada e ANTES de medir a correção. As
# de cima foram usadas para achar e consertar erro, então a nota delas depois
# do conserto é otimista. A nota honesta é a daqui: ninguém ajustou nada
# olhando para estas.
CASOS_NOVOS: dict[str, list[Caso]] = {
    "marketing": [
        _n("Qual foi o CTR?", "ctr", "SUM(cliques) * 1.0 / SUM(impressoes)"),
        _n("quanto a gente gastou de mídia?", "investimento",
           "SUM(investimento)", "informal"),
        _r("Qual região tem o menor ticket médio?", "ticket_medio", "regiao",
           "pior"),
        _n("How much did we invest?", "investimento", "SUM(investimento)",
           "ingles"),
        _x("Quantos seguidores temos no Instagram?"),
        _x("Qual o melhor filme do ano?"),
    ],
    "credito": [
        _n("Qual o saldo da carteira?", "saldo", "SUM(saldo)"),
        _n("quantos pedidos de crédito chegaram?", "propostas",
           "SUM(propostas)", "informal"),
        _r("Qual faixa de renda tem a melhor taxa de aprovação?",
           "taxa_aprovacao", "faixa_renda", "melhor"),
        _n("How many contracts did we sign?", "contratos", "SUM(aprovado)",
           "ingles"),
        _x("Quantas agências o banco tem?"),
        _x("Quanto está a Selic?"),
    ],
    "produto": [
        _n("Qual a taxa de cancelamento?", "taxa_cancelamento",
           "COUNT(DISTINCT CASE WHEN cancelado = 1 THEN order_id END) * 1.0 "
           "/ COUNT(DISTINCT order_id)"),
        _n("os clientes estão dando nota boa?", "nota_media",
           "SUM(review_score) * 1.0 / COUNT(review_score)", "informal"),
        _r("Qual estado tem o maior atraso?", "taxa_atraso", "estado",
           "pior"),
        _n("What is the average score?", "nota_media",
           "SUM(review_score) * 1.0 / COUNT(review_score)", "ingles"),
        _x("Quantos bugs foram abertos?"),
        _x("Quem é o presidente da França?"),
    ],
    "pld": [
        _n("Quantos alertas estão em aberto?", "em_aberto", "SUM(em_aberto)"),
        _n("quanto tempo leva pra analisar um alerta?", "dias_analise",
           "SUM(dias_analise) * 1.0 / COUNT(dias_analise)", "informal"),
        _r("Qual área tem mais alertas?", "alertas", "area"),
        _n("What is the false positive rate?", "taxa_falso_positivo",
           "SUM(descartado_m) * 1.0 / COUNT(descartado_m)", "ingles"),
        _x("Quanto o banco pagou de multa?"),
        _x("Qual o melhor time do Brasil?"),
    ],
    "people": [
        _n("Quantas admissões tivemos?", "admissoes", "SUM(admissao)"),
        _n("quanto a galera ganha em média?", "salario_medio",
           "SUM(salario) / SUM(ativo)", "informal"),
        _r("Qual região tem o pior absenteísmo?", "absenteismo", "regiao",
           "pior"),
        _n("How many people did we hire?", "admissoes", "SUM(admissao)",
           "ingles"),
        _x("Quanto gastamos com treinamento?"),
        _x("Qual o horário do jogo hoje?"),
    ],
    "logistica": [
        _n("Quantos dias o pedido fica em trânsito?", "d_transito",
           "SUM(d_transito) * 1.0 / COUNT(d_transito)"),
        _n("quanto a gente paga de frete?", "frete_medio",
           "SUM(frete) / COUNT(*)", "informal"),
        _r("Qual rota tem o pior lead time?", "lead_time", "rota", "pior"),
        _n("How many orders did we have?", "pedidos", "COUNT(*)", "ingles"),
        _x("Quantos caminhões temos?"),
        _x("Quanto custa a gasolina?"),
    ],
    "cx": [
        _n("Qual a taxa de transferência?", "transferencia",
           "SUM(transferido) * 1.0 / SUM(contato)"),
        _n("os clientes tão satisfeitos?", "csat",
           "SUM(satisfeito) * 1.0 / SUM(respondeu_csat)", "informal"),
        _r("Qual turno tem o pior SLA?", "sla", "turno", "pior"),
        _n("What is the handle time?", "tma",
           "SUM(min_atendimento) / COUNT(min_atendimento)", "ingles"),
        _x("Quanto custou o robô?"),
        _x("Qual a melhor praia do Nordeste?"),
    ],
}


# --------------------------------------------------------------------------- #
# Correção
# --------------------------------------------------------------------------- #

ERROS = {
    "": ("", ""),
    "respondeu": ("Devia recusar e trouxe um número",
                  "Should have declined and gave a number"),
    "nao_entendeu": ("Disse que não entendeu", "Said it didn't understand"),
    "intencao": ("Entendeu outro tipo de pergunta",
                 "Read it as another kind of question"),
    "metrica": ("Trocou a métrica", "Picked another metric"),
    "dimensao": ("Quebrou pela dimensão errada", "Split by the wrong dimension"),
    "ordem": ("Mostrou a ponta errada do ranking",
              "Showed the wrong end of the ranking"),
    "numero": ("Número diferente do painel", "Number differs from the dashboard"),
    "referencia": ("Painel diferente do SQL de referência",
                   "Dashboard differs from the reference SQL"),
}


def periodo(con) -> tuple[date, date]:
    dmin, dmax = periodo_disponivel(con)
    return max(dmin, dmax - timedelta(days=DIAS - 1)), dmax


def _primeiro(con, dom, caso: Caso, ini, fim) -> tuple[list[str], list[str]]:
    """Quem pode abrir o ranking (mais de um, se empatar) e todos os valores."""
    m = dom.metrica(caso.metrica)
    df = agregar(con, dom, [caso.metrica], ini, fim, dims=[caso.dimensao])
    col = dom.dimensao(caso.dimensao).coluna
    df = df.dropna(subset=[caso.metrica])
    # "pior" é o menor quando subir é bom, e o maior quando subir é ruim.
    # "maior" foi escrito como a ponta alta de cada métrica nos casos acima.
    crescente = (caso.ordem == "pior") == m.bom_quando_sobe
    df = df.sort_values(caso.metrica, ascending=crescente, kind="stable")
    vals = [V(str(x)) for x in df[col]]
    empate = (df[caso.metrica] - df[caso.metrica].iloc[0]).abs() < 1e-12
    return vals[:int(empate.sum())], vals


def corrigir(con, dom, caso: Caso, usar_llm: bool = False) -> dict[str, Any]:
    ini, fim = periodo(con)
    ctx = Contexto(dominio=dom, inicio=ini, fim=fim, filtros=Filtros(),
                   preset_comparacao="mes_fechado")
    r = perguntar(con, caso.pergunta, ctx, usar_llm=usar_llm)
    p = r.plano
    saida = {"pergunta": caso.pergunta, "tipo": caso.tipo, "erro": "",
             "entendeu": p["intencao"], "metrica": p.get("metrica"),
             "agente": "", "painel": "", "referencia": ""}

    def errou(tipo):
        saida["erro"] = tipo
        return saida

    if caso.tipo == "recusa":
        return saida if p["intencao"] in caso.intencao else errou("respondeu")
    if p["intencao"] not in caso.intencao:
        return errou("nao_entendeu" if p["intencao"] == "nao_entendi"
                     else "intencao")
    if p.get("metrica") != caso.metrica:
        return errou("metrica")
    if caso.dimensao and p.get("dimensao") != caso.dimensao:
        return errou("dimensao")

    if caso.ordem:
        esperado, vals = _primeiro(con, dom, caso, ini, fim)
        topo = r.texto.split("\n\n")[0]
        # O rótulo tem de ser o primeiro citado entre os valores da dimensão.
        pos = {v: topo.find(f"{v} (") for v in vals}
        achados = {v: k for v, k in pos.items() if k >= 0}
        primeiro = min(achados, key=achados.get) if achados else ""
        saida["agente"] = primeiro or "—"
        saida["painel"] = " / ".join(esperado)
        if primeiro not in esperado:
            return errou("ordem")

    if caso.sql:
        m = dom.metrica(caso.metrica)
        painel = agregar(con, dom, [caso.metrica], ini, fim).iloc[0][caso.metrica]
        ref = con.execute(
            f"SELECT {caso.sql} FROM fato WHERE data BETWEEN "
            f"DATE '{ini}' AND DATE '{fim}'").fetchone()[0]
        saida["painel"] = numero(float(painel), m)
        saida["referencia"] = numero(float(ref), m)
        if saida["painel"] not in r.texto:
            return errou("numero")
        saida["agente"] = saida["painel"]
        if abs(float(ref) - float(painel)) > 1e-9 * max(abs(float(ref)), 1):
            return errou("referencia")
    return saida


def avaliar(con, dom, usar_llm: bool = False) -> list[dict[str, Any]]:
    fora = []
    for conjunto, casos in (("inicial", CASOS), ("novas", CASOS_NOVOS)):
        for c in casos[dom.chave]:
            fora.append({**corrigir(con, dom, c, usar_llm),
                         "conjunto": conjunto})
    return fora


def ler_salvo() -> dict[str, Any]:
    if not ARQUIVO.exists():
        return {}
    return json.loads(ARQUIVO.read_text(encoding="utf-8"))


def placar(linhas: list[dict[str, Any]]) -> tuple[int, int]:
    return sum(not x["erro"] for x in linhas), len(linhas)


def tabela_por_tipo(linhas: list[dict[str, Any]]) -> pd.DataFrame:
    df = pd.DataFrame(linhas)
    df["ok"] = df["erro"].eq("")
    t = df.groupby("tipo")["ok"].agg(["sum", "count"])
    return t.reindex([k for k in TIPOS if k in t.index])

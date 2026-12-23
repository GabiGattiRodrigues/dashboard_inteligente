"""
Domínio de CX (atendimento ao cliente), sobre base SIMULADA — o Boris.

Ver `scripts/build_cx.py` para como o dado foi gerado e o que foi embutido.

Três decisões que valem discussão:

- **taxa de contato** é contato sobre pedido, e não o volume cru: mais pedido
  gera mais contato, e isso não é problema de atendimento;
- **resolvido no 1º contato** é quem não voltou em 7 dias. Os últimos 7 dias
  da base ficam vazios, nunca zero nem cem;
- pedido não tem motivo nem canal. Quebrar a taxa de contato por essas
  dimensões daria um número sem sentido, então o motor recusa (`dims`). Quem
  cruza motivo com região é a extensão, em `vulcano/cx/agente.py`.
"""

from ..semantica import Dimensao, Dominio, Limite, Metrica, indexar

_DO_PEDIDO = ("regiao", "tipo_cliente")

METRICAS = indexar([
    Metrica("contatos", "Contatos", "SUM(contato)", bom_quando_sobe=False,
            descricao="Atendimentos abertos no período, em todos os canais."),
    Metrica("taxa_contato", "Taxa de contato", "SUM(contato)",
            den_sql="SUM(pedidos)", formato="percentual", casas=1,
            bom_quando_sobe=False, dims=_DO_PEDIDO,
            formula="Contatos ÷ Pedidos",
            descricao="Contatos para cada pedido feito. Separa o contato que "
                      "veio de vender mais do contato que veio de problema."),
    Metrica("tempo_resposta", "Tempo da 1ª resposta (min)",
            "SUM(min_resposta)", den_sql="COUNT(min_resposta)",
            formato="decimal", casas=1, bom_quando_sobe=False,
            formula="Soma dos minutos até a 1ª resposta ÷ Contatos",
            descricao="Minutos entre a pessoa escrever e a primeira resposta, "
                      "em média. E-mail puxa a média para cima: compare "
                      "dentro do canal."),
    Metrica("sla", "Dentro do SLA", "SUM(no_sla)", den_sql="SUM(contato)",
            formato="percentual", casas=1,
            formula="Contatos respondidos na meta ÷ Contatos",
            descricao="Primeira resposta dentro da meta do canal: chat 15 min, "
                      "WhatsApp 45 min, telefone 8 min e e-mail 12 horas."),
    Metrica("resolvido", "Resolvido no 1º contato", "SUM(resolvido_7d)",
            den_sql="COUNT(resolvido_7d)", formato="percentual", casas=1,
            formula="Contatos sem retorno em 7 dias ÷ Contatos com 7 dias completos",
            descricao="Quem falou uma vez e não precisou voltar em 7 dias. Só "
                      "contam contatos com os 7 dias completos."),
    Metrica("csat", "CSAT", "SUM(satisfeito)", den_sql="SUM(respondeu_csat)",
            formato="percentual", casas=1,
            formula="Notas 4 e 5 ÷ Respostas da pesquisa",
            descricao="Das pessoas que responderam a pesquisa depois do "
                      "atendimento, quantas deram nota 4 ou 5."),
    Metrica("tma", "Tempo de atendimento (min)", "SUM(min_atendimento)",
            den_sql="COUNT(min_atendimento)", formato="decimal", casas=1,
            bom_quando_sobe=False,
            formula="Soma dos minutos em atendimento ÷ Contatos",
            descricao="Duração média do atendimento (TMA), depois da primeira "
                      "resposta."),
    Metrica("transferencia", "Transferidos", "SUM(transferido)",
            den_sql="SUM(contato)", formato="percentual", casas=1,
            bom_quando_sobe=False, formula="Contatos transferidos ÷ Contatos",
            descricao="Contatos que passaram de um atendente (ou do robô) "
                      "para outro."),
    Metrica("pedidos", "Pedidos", "SUM(pedidos)", dims=_DO_PEDIDO,
            descricao="Pedidos feitos no período. É a base da taxa de "
                      "contato."),
])

DIMENSOES = indexar([
    Dimensao("motivo", "Motivo do contato", "motivo",
             descricao="Por que a pessoa procurou o atendimento."),
    Dimensao("canal", "Canal", "canal",
             descricao="Por onde o contato chegou."),
    Dimensao("regiao", "Região", "regiao",
             descricao="Região de entrega do cliente."),
    Dimensao("tipo_cliente", "Tipo de cliente", "tipo_cliente",
             descricao="Primeira compra ou recorrente."),
    Dimensao("turno", "Turno", "turno",
             descricao="Turno em que o contato foi aberto."),
])

DOMINIO = Dominio(
    chave="cx",
    nome="CX e Atendimento",
    subtitulo="Volume, tempo, resolução e satisfação",
    descricao=("Por que o cliente está chamando, onde isso subiu e se o "
               "atendimento resolveu. É o painel de quem precisa reduzir "
               "contato na causa, e não só responder mais rápido."),
    fonte=("BASE SIMULADA. Não há base pública de atendimento com pedido, "
           "canal, motivo e satisfação na mesma linha do tempo, então o "
           "e-commerce é fictício e foi gerado com estrutura declarada: pico "
           "de Black Friday em 2025, um robô no chat desde março de 2026 e um "
           "problema de entrega no Nordeste em agosto de 2026. A análise é "
           "real; o dado não."),
    simulado=True,
    arquivo="fato_cx.parquet",
    em_memoria=True,
    metricas=METRICAS, dimensoes=DIMENSOES,
    metricas_painel=["contatos", "taxa_contato", "tempo_resposta", "sla",
                     "resolvido", "csat", "tma", "transferencia"],
    dims_filtro=["motivo", "canal", "regiao", "tipo_cliente", "turno"],
    metricas_alerta=["contatos", "taxa_contato", "sla", "csat"],
    dims_alerta=["motivo", "canal", "regiao"],
    limites=[Limite("sla", "<", 0.80,
                    "Menos de 80% dentro do SLA num dia é o patamar combinado "
                    "para reforçar a escala no mesmo dia.")],
    sinonimos_metrica={
        "contatos": ["contatos", "contato", "atendimentos", "chamados",
                     "tickets", "volume de contato", "volume de atendimento",
                     "quantas pessoas chamaram", "reclamacoes"],
        "taxa_contato": ["taxa de contato", "contato por pedido",
                         "contatos por pedido", "contact rate"],
        "tempo_resposta": ["espera pra ser atendido", "espera para ser atendido",
                        "tempo da 1a resposta", "tempo de resposta",
                           "primeira resposta", "tempo da primeira resposta",
                           "tempo de espera", "demora para responder",
                           "quanto tempo demora para responder", "tpr"],
        "sla": ["sla", "dentro do sla", "dentro da meta", "no prazo"],
        "resolvido": ["resolvido", "resolvidos", "resolucao",
                      "resolvido no 1o contato", "primeiro contato", "fcr",
                      "taxa de resolucao", "recontato", "resolve", "resolveu"],
        "csat": ["csat", "satisfacao", "nota do atendimento", "satisfeitos",
                 "avaliacao do atendimento"],
        "tma": ["tma", "tempo de atendimento", "tempo medio de atendimento",
                "duracao do atendimento"],
        "transferencia": ["transferencia", "transferencias", "transferidos",
                          "taxa de transferencia"],
        "pedidos": ["pedidos", "quantos pedidos", "volume de pedidos"],
    },
    sinonimos_dimensao={
        "motivo": ["motivo", "motivos", "assunto", "tipo de problema",
                   "motivo do contato"],
        "canal": ["canal", "canais", "chat", "whatsapp", "telefone"],
        "regiao": ["regiao", "regioes"],
        "tipo_cliente": ["tipo de cliente", "cliente novo", "recorrente",
                         "primeira compra"],
        "turno": ["turno", "turnos", "horario", "periodo do dia"],
    },
    perguntas_exemplo=[
        "Onde subiu o contato?",
        "Responder mais rápido está resolvendo?",
        "Qual a taxa de contato no período?",
        "Qual motivo tem o pior CSAT?",
        "Por que a taxa de contato mudou em relação ao mês passado?",
        "A resolução no primeiro contato está caindo?",
        "Tem algo fora do padrão no último dia?",
    ],
    agente_nome="Boris", agente_rosto="🐺", agente_genero="m",
    agente_voz="boris", agente_imagem="boris",
    agente_papel=("Fico do lado do cliente até o problema sair. Descubro por "
                  "que a pessoa precisou chamar, onde isso subiu e se foi "
                  "resolvido de verdade. Resposta rápida só conta quando "
                  "ninguém precisa voltar."),
    extensao="vulcano.cx.agente",
    guia_conversa=(
        ("quantos contatos tivemos?", "dá o volume do período selecionado"),
        ("e por motivo?", "abre o mesmo volume por motivo"),
        ("onde subiu o contato?", "separa o que veio de vender mais do que "
                                  "veio de problema, e aponta motivo e região"),
        ("responder mais rápido está resolvendo?",
         "compara velocidade, resolução e CSAT de cada canal com um ano antes"),
        ("e o CSAT?", "troca a métrica sem perder o período"),
    ),
    dica_conversa=("Para saber se o contato subiu por problema, pergunta pela "
                   "taxa de contato: volume sozinho sobe só de vender mais."),
    notas=[
        "DADO SIMULADO. A empresa, os clientes e os atendimentos são "
        "fictícios.",
        "Resolvido no 1º contato é quem não voltou em 7 dias. Os últimos 7 "
        "dias da base aparecem vazios, porque quem falou ontem ainda pode "
        "voltar.",
        "Taxa de contato só abre por região e tipo de cliente: um pedido não "
        "tem motivo nem canal de atendimento.",
        "O tempo da 1ª resposta mistura canais muito diferentes. Uma média "
        "geral que cai pode ser só menos e-mail; leia dentro do canal.",
        "O CSAT só ouve quem respondeu a pesquisa, cerca de 3 em cada 10 "
        "contatos.",
    ],
)

EN = {
    "nome": "CX & Support",
    "subtitulo": "Volume, time, resolution and satisfaction",
    "descricao": ("Why customers are reaching out, where that went up and "
                  "whether support solved it. The dashboard for whoever needs "
                  "to cut contacts at the cause, not just reply faster."),
    "fonte": ("SIMULATED DATA. There is no public support dataset with orders, "
              "channel, reason and satisfaction on the same timeline, so the "
              "e-commerce is fictional and was generated with a declared "
              "structure: a Black Friday peak in 2025, a chat bot since March "
              "2026 and a delivery problem in the Northeast in August 2026. "
              "The analysis is real; the data is not."),
    "metricas": {
        "contatos": ("Contacts", "Support contacts opened in the period, "
                                 "across all channels."),
        "taxa_contato": ("Contact rate",
                         "Contacts for each order placed. Separates contacts "
                         "that came from selling more from contacts that came "
                         "from a problem.", "Contacts ÷ Orders"),
        "tempo_resposta": ("First response time (min)",
                           "Minutes between the customer writing and the first "
                           "reply, on average. Email pulls the average up: "
                           "compare within the channel.",
                           "Sum of minutes to first reply ÷ Contacts"),
        "sla": ("Within SLA", "First reply within the channel's target: chat "
                              "15 min, WhatsApp 45 min, phone 8 min and email "
                              "12 hours.",
                "Contacts answered on target ÷ Contacts"),
        "resolvido": ("First-contact resolution",
                      "Customers who reached out once and didn't need to come "
                      "back within 7 days. Only contacts with 7 full days "
                      "count.",
                      "Contacts with no return in 7 days ÷ Contacts with 7 "
                      "full days"),
        "csat": ("CSAT", "Of the people who answered the post-support survey, "
                         "how many gave a 4 or 5.",
                 "Scores 4 and 5 ÷ Survey responses"),
        "tma": ("Handle time (min)", "Average length of the contact (AHT), "
                                     "after the first reply.",
                "Sum of handling minutes ÷ Contacts"),
        "transferencia": ("Transferred", "Contacts passed from one agent (or "
                                         "the bot) to another.",
                          "Transferred contacts ÷ Contacts"),
        "pedidos": ("Orders", "Orders placed in the period. The base of the "
                              "contact rate."),
    },
    "dimensoes": {
        "motivo": ("Contact reason", "Why the customer reached out."),
        "canal": ("Channel", "Where the contact came in."),
        "regiao": ("Region", "The customer's delivery region."),
        "tipo_cliente": ("Customer type", "First purchase or returning."),
        "turno": ("Shift", "Shift in which the contact was opened."),
    },
    "limites": ["Less than 80% within SLA in a day is the agreed threshold to "
                "reinforce staffing the same day."],
    "sinonimos_metrica": {
        "contatos": ["contacts", "tickets", "contact volume", "support volume",
                     "complaints"],
        "taxa_contato": ["contact rate", "contacts per order"],
        "tempo_resposta": ["first response time", "response time",
                           "first response", "first reply", "time to reply",
                           "wait time"],
        "sla": ["within sla", "sla", "on target"],
        "resolvido": ["first-contact resolution", "first contact resolution",
                      "resolution", "resolved", "resolution rate", "fcr"],
        "csat": ["csat", "satisfaction", "support score"],
        "tma": ["handle time", "handling time", "aht"],
        "transferencia": ["transferred", "transfers", "transfer rate"],
        "pedidos": ["orders", "how many orders"],
    },
    "sinonimos_dimensao": {
        "motivo": ["reason", "reasons", "contact reason", "topic"],
        "canal": ["channel", "channels", "phone"],
        "regiao": ["region", "regions"],
        "tipo_cliente": ["customer type", "new customer", "returning",
                         "first purchase"],
        "turno": ["shift", "shifts", "time of day"],
    },
    "perguntas_exemplo": [
        "Where did contacts go up?",
        "Is replying faster solving it?",
        "What is the contact rate in the period?",
        "Which reason has the worst CSAT?",
        "Why did the contact rate change compared to last month?",
        "Is first-contact resolution falling?",
        "Anything out of pattern on the last day?",
    ],
    "agente_papel": ("I stay on the customer's side until the problem is "
                     "gone. I find out why they had to reach out, where that "
                     "went up and whether it was really solved. A fast reply "
                     "only counts when nobody has to come back."),
    "guia_conversa": (
        ("how many contacts did we have?", "gives the volume for the selected "
                                           "period"),
        ("and by reason?", "splits the same volume by reason"),
        ("where did contacts go up?", "separates what came from selling more "
                                      "from what came from a problem, and "
                                      "points at reason and region"),
        ("is replying faster solving it?", "compares each channel's speed, "
                                           "resolution and CSAT with a year "
                                           "earlier"),
        ("and the CSAT?", "switches the metric and keeps the period"),
    ),
    "dica_conversa": ("To know whether contacts rose because of a problem, ask "
                      "for the contact rate: volume alone rises just from "
                      "selling more."),
    "notas": [
        "SIMULATED DATA. The company, customers and contacts are fictional.",
        "First-contact resolution means the customer didn't come back within 7 "
        "days. The last 7 days show up empty, because whoever wrote yesterday "
        "may still come back.",
        "Contact rate only splits by region and customer type: an order has "
        "no contact reason or support channel.",
        "First response time mixes very different channels. An overall average "
        "that falls may just be less email; read it within the channel.",
        "CSAT only hears those who answered the survey, about 3 in every 10 "
        "contacts.",
    ],
}

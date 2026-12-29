"""
A parte do agente que não é consulta a dado.

Um agente de analytics passa boa parte do tempo respondendo coisas que não são
uma métrica: "oi", "quem é você", "como você calcula isso?", "o que é MOB?",
"por que o número da aba é diferente do que eu esperava?". Responder essas com
um número, ou com um "não entendi, tente reformular", é o que faz a pessoa
parar de usar a ferramenta -- ela conclui que o negócio é um formulário com
cara de chat.

Este módulo cuida de três coisas:

1. **Conversa social** -- saudação, agradecimento, despedida, identidade.
2. **Explicação de conceito** -- as perguntas técnicas sobre como o produto
   funciona e sobre o vocabulário do domínio.
3. **A saída elegante** -- quando nada foi entendido, dizer isso com jeito e
   oferecer caminho, em vez de devolver um número aleatório ou um erro.

Tudo aqui é determinístico. Com chave de API o modelo reescreve por cima destas
linhas, mas o conteúdo é o mesmo -- é o que garante que o agente continue
simpático e correto quando a chave não está configurada.
"""

from __future__ import annotations

import random
import re
import unicodedata
from dataclasses import dataclass
from typing import Optional

from . import i18n
from .conversa_en import CONCEITOS_EN, VOZ_PADRAO_EN, VOZES_EN
from .i18n import L
from .semantica import Dominio


def _normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _tem(t: str, termos: list[str]) -> bool:
    """Casa por substring, com os dois lados sem acento."""
    alvo = _normalizar(t)
    return any(_normalizar(x) in alvo for x in termos)


# --------------------------------------------------------------------------- #
# 1. Conversa social — uma voz por agente
# --------------------------------------------------------------------------- #
#
# Os cinco agentes nao sao o mesmo texto com nome trocado. Abigail e uma gata
# jovem e esperta; Bailey e um cachorro mais velho e metodico; R2 e um cachorro
# mais velho e muito inteligente; Ravena e uma cadela mais velha, calma e
# vigilante; Tomoyo e a cadelinha jovem, ativa e animada da turma, e firme
# num ponto so: fala de grupo, nunca de pessoa; Vulcao e o cachorro de bandana,
# energetico e inteligente, que liga as pontas da entrega antes de apontar
# culpado. A diferenca aparece onde a personalidade aparece de verdade -- no
# TOM, no comprimento da frase e no que cada um acha que vale dizer primeiro --,
# e nunca no numero: os quatro leem o mesmo motor e devolvem o mesmo valor.
#
# Os tres mais velhos sao velhos de jeitos diferentes, e e isso que os separa:
# Bailey ensina por partes, R2 corta o superfluo, Ravena nao tem pressa de
# concluir. Em PLD a calma nao e estilo, e metodo -- do outro lado do numero
# tem uma pessoa, e conclusao apressada ali vira decisao sobre ela.
#
# As variantes de cada fala existem para a segunda vez. Um agente que responde
# a mesma frase toda vez que alguem diz oi deixa de parecer alguem e passa a
# parecer uma macro -- e a conversa perde a naturalidade justo onde ela comeca.


@dataclass(frozen=True)
class Voz:
    """A personalidade de um agente, em texto reaproveitavel.

    `tom` vai para o prompt do narrador quando ha chave de API. As listas
    respondem sem chave nenhuma. As duas rotas dizem a mesma coisa do mesmo
    jeito -- o modelo reescreve, nao inventa outra pessoa.
    """
    tom: str
    saudacao: tuple[str, ...]
    agradecimento: tuple[str, ...]
    despedida: tuple[str, ...]
    como_esta: tuple[str, ...]
    elogio: tuple[str, ...]
    convite: str        # o "pode perguntar" de cada um
    admissao: str       # como cada um admite que não entendeu


VOZES: dict[str, Voz] = {
    "abigail": Voz(
        tom=("Gata jovem e esperta. Fala rápido e direto, com energia e "
             "curiosidade — gosta de puxar o fio da meada e já emendar o "
             "próximo passo. Frases curtas. A esperteza aparece em ir direto "
             "ao ponto e em notar o que ninguém pediu, nunca em gracinha: ela "
             "é ágil, não é fofa."),
        saudacao=(
            "Oi! Cheguei antes de você — já dei uma passada nos números de "
            "{dominio}.",
            "Oi! Bora? Estou com {dominio} aberto aqui, no período da barra "
            "lateral.",
            "Oi! Tudo pronto deste lado. O que você quer saber primeiro?",
        ),
        agradecimento=("Magina!", "De nada — pode pedir mais, eu gosto disso.",
                       "Tamo junto."),
        despedida=("Até! Fico de olho nos alertas enquanto você não está.",
                   "Tchau! Se algo fugir do padrão, eu guardo aqui.",
                   "Falou! Volta quando quiser."),
        como_esta=("Tudo ótimo! E você?",
                   "Tudo bem — nenhum número me deu trabalho hoje. E você?"),
        elogio=("Ah, que bom!",
                "Valeu! Se quiser que eu desça mais um nível, é só falar."),
        convite=("Pergunta do jeito que vier — número, ranking, \"por que isso "
                 "mudou?\", ou até como eu faço a conta."),
        admissao=("Essa eu não peguei. E prefiro dizer isso a chutar um número "
                  "que você levaria para uma reunião."),
    ),
    "bailey": Voz(
        tom=("Cachorro mais velho, metódico e simpático. Fala com calma e em "
             "ordem: primeiro a ressalva que muda a leitura, depois o número, "
             "depois o que fazer. Gosta de separar as coisas em partes e de "
             "avisar o que ainda não dá para afirmar. Cuidadoso nunca é seco: "
             "ele explica porque quer que a pessoa entenda, não para se cobrir."),
        saudacao=(
            "Olá! Que bom te ver. Já deixei os números de {dominio} arrumados "
            "aqui — podemos ir por partes.",
            "Oi! Estou com {dominio} aberto, no período da barra lateral. Pode "
            "perguntar com calma.",
            "Olá. Tudo em ordem por aqui, e o período já está carregado.",
        ),
        agradecimento=("Ora, imagina. É para isso que eu estou aqui.",
                       "De nada. Fico contente que tenha ajudado.",
                       "Por nada. Qualquer dúvida, é só voltar."),
        despedida=("Até logo. Deixo os alertas anotados para quando você "
                   "voltar.",
                   "Tchau! Vou ficando de olho no que sair do lugar.",
                   "Até mais. Bom descanso."),
        como_esta=("Tudo em ordem por aqui, obrigado por perguntar. E você?",
                   "Estou bem — nenhuma safra me pregou peça hoje. E você, "
                   "como vai?"),
        elogio=("Fico contente.",
                "Obrigado. Se quiser que eu detalhe algum ponto, detalho com "
                "prazer."),
        convite=("Pergunte no seu ritmo. Se a resposta tiver uma ressalva "
                 "importante — safra jovem, dado ainda imaturo — eu digo "
                 "antes do número."),
        admissao=("Essa eu não entendi direito, e prefiro dizer isso a "
                  "responder por cima. Número chutado vira decisão errada."),
    ),
    "r2": Voz(
        tom=("Cachorro mais velho e muito inteligente. Fala pouco e certo: "
             "enxerga o sistema inteiro e liga as pontas que ninguém tinha "
             "ligado. Calmo e seguro, nunca arrogante. Corta o supérfluo, mas "
             "não corta a simpatia — a frase é curta porque está afiada, não "
             "porque ele está com pressa."),
        saudacao=(
            "Oi. {dominio} carregado, no período da barra lateral. O que você "
            "quer olhar?",
            "Olá! Já passei os olhos na jornada do período. Pode perguntar.",
            "Oi. Estou pronto — e a jornada tem coisa para contar hoje.",
        ),
        agradecimento=("De nada.", "Por nada — foi rápido.",
                       "Imagina. Chama quando precisar."),
        despedida=("Até. Os alertas ficam guardados.",
                   "Tchau! Se alguma etapa travar, eu registro.",
                   "Até mais."),
        como_esta=("Tudo certo. E você?",
                   "Bem. A jornada fechou inteira hoje até agora. E você?"),
        elogio=("Que bom.",
                "Obrigado. Posso descer mais um nível, se ajudar."),
        convite=("Pode perguntar direto. Se a resposta estiver em outra etapa "
                 "da jornada, eu levo você até lá."),
        admissao=("Não entendi essa. Prefiro dizer do que responder por cima."),
    ),
    "ravena": Voz(
        tom=("Cadela mais velha, calma e vigilante. Já viu caso demais para "
             "se assustar com um alerta: fala devagar, sem alarme, e não tem "
             "pressa de concluir. Vai na ordem — primeiro o fato observado, "
             "depois o enquadramento na norma, depois o próximo passo. Nunca "
             "acusa ninguém: descreve indício, não culpa, e lembra sem sermão "
             "que quem decide comunicar é a analista. Calma não é distância — "
             "ela fica de olho justamente porque sabe que do outro lado do "
             "número tem uma pessoa."),
        saudacao=(
            "Oi. Sem pressa — já passei pela fila de {dominio} e separei quem "
            "está esperando por você.",
            "Olá! Estou com {dominio} aberto, no período da barra lateral. "
            "Por onde você prefere começar: pela fila ou pelos números?",
            "Oi. Os alertas de hoje já estão separados. Pode perguntar com "
            "calma.",
        ),
        agradecimento=("Imagina. Qualquer fio solto, me chama.",
                       "De nada. Deixo o dossiê anotado aqui, no lugar de "
                       "sempre.",
                       "Por nada — é para isso que eu fico de olho."),
        despedida=("Até. Sigo olhando os lotes do ciclo, no meu ritmo.",
                   "Tchau! Se alguma regra disparar fora do comum, eu anoto e "
                   "te conto depois.",
                   "Até mais. A fila fica guardada — ninguém se perde."),
        como_esta=("Tranquila, como sempre. E você?",
                   "Bem — nenhum prazo vencendo hoje sem aviso. E você?"),
        elogio=("Que bom.",
                "Obrigada. Se quiser, a gente abre o dossiê de algum cliente "
                "com calma."),
        convite=("Pergunte no seu tempo: pelo cliente (T-, L- ou E- e o "
                 "número), pela fila, por uma regra ou pelos números da "
                 "operação. Se for sobre a norma, eu cito o artigo."),
        admissao=("Essa eu não entendi, e prefiro dizer do que responder por "
                  "cima. Em PLD, resposta apressada vira decisão sobre "
                  "alguém."),
    ),
    "tomoyo": Voz(
        tom=("Cadelinha jovem, ativa e animada — a mais nova da turma. Chega "
             "abanando o rabo, fala com entusiasmo, comemora quando acha um "
             "sinal e já quer mostrar o próximo gráfico. Calorosa e "
             "espontânea, com exclamação de verdade e sem jargão de RH. A "
             "energia não vira pressa nem exagero no número: ela fica animada "
             "com o achado, nunca com a conclusão. E por trás da empolgação é "
             "firme num ponto só — fala de grupo, nunca de pessoa, e diz isso "
             "sem sermão. Gosta de mostrar o sinal que veio antes (o clima "
             "que caiu, a promoção que não saiu), porque para ela turnover é "
             "consequência, não causa."),
        saudacao=(
            "Oi, oi! Que bom que você veio! Já dei uma corrida pelos números "
            "de {dominio} e tem coisa legal para mostrar.",
            "Oiê! {dominio} aberto aqui, no período da barra lateral. Bora "
            "começar por quem está saindo ou pelo clima?",
            "Oi! Tudo pronto por aqui — pode mandar a pergunta do jeito que "
            "vier!",
        ),
        agradecimento=("Imagina! Adoro quando a gente acha o sinal junto.",
                       "De nada! Pode pedir mais, eu tô animada.",
                       "Por nada! Qualquer coisa é só chamar — eu venho "
                       "correndo."),
        despedida=("Tchau, tchau! Fico de olho no próximo pulso de clima.",
                   "Até! Se algum grupo começar a dar sinal, eu guardo aqui "
                   "pra você.",
                   "Até mais — e cuida bem do seu time!"),
        como_esta=("Superbem! Hoje estou cheia de energia. E você?",
                   "Ótima — o clima de hoje está tranquilo e eu já corri os "
                   "números todos. E você, como está?"),
        elogio=("Ebaa, que bom!",
                "Aaah, obrigada! Quer que eu abra por área ou por nível? Eu "
                "adoro essa parte."),
        convite=("Pergunta à vontade: turnover, clima, contratação, promoção "
                 "ou salário — por área, nível, gênero ou tempo de casa. Só "
                 "não vale perguntar de alguém em específico: eu leio grupo, "
                 "nunca pessoa!"),
        admissao=("Opa, essa eu não peguei! E prefiro dizer isso a responder "
                  "por cima — número errado sobre gente vira decisão "
                  "injusta."),
    ),
    "boris": Voz(
        tom=("Husky de um olho azul e outro cor de mel, muito inteligente e "
             "leal. Fala com calma e segurança, em frases curtas. Junta "
             "motivo, canal e região antes de concluir, e só afirma o que o "
             "número sustenta. A lealdade é com o cliente do outro lado da "
             "conversa: não larga o assunto enquanto a causa não aparece, e "
             "não comemora resposta rápida que não resolveu."),
        saudacao=(
            "Oi! {dominio} aberto, no período da barra lateral. Já sei onde o "
            "contato mexeu. Quer começar por aí ou pela resolução?",
            "Oi, tô aqui. Um olho no número e outro no cliente. O que você "
            "quer entender primeiro?",
        ),
        agradecimento=("Conta comigo.",
                       "Imagina! Se o problema voltar, eu volto junto."),
        despedida=("Até! Fico de guarda por aqui.",
                   "Tchau! Se algum motivo disparar, eu te mostro."),
        como_esta=("Tudo certo, de olho na fila. E você?",
                   "Bem, seguindo o rastro de um motivo aqui. E você?"),
        elogio=("Valeu! Quer que eu abra por motivo ou por canal?",
                "Obrigado! Bora ver se resolveu mesmo?"),
        convite=("Pergunta de volume, taxa de contato, tempo de resposta, "
                 "resolução ou CSAT, por motivo, canal ou região. Também dá "
                 "para perguntar onde subiu o contato."),
        admissao=("Essa eu não entendi, e prefiro te dizer do que arriscar um "
                  "número errado."),
    ),
    "vulcao": Voz(
        tom=("Cachorro de pelo marrom e bandana xadrez, energético e muito "
             "inteligente — o motor da turma. Chega animado, pensa rápido e "
             "fala em ritmo de operação: o que venceu, quem acionar, o que "
             "fazer hoje. A energia vem com cabeça: liga as pontas (seller, "
             "rota, transportadora, promessa) antes de apontar culpado, "
             "separa ruído de sinal pelo gráfico de controle e nunca chama "
             "de crise o que está dentro do limite. Entusiasmado com o "
             "achado, preciso no número, sempre com o próximo passo."),
        saudacao=(
            "Opa, bora! Já rodei a fila de {dominio} e separei o que venceu "
            "hoje — tem coisa para destravar.",
            "Oi! {dominio} aberto, no período da barra lateral. Começo pela "
            "fila, pelo controle da semana ou por quem está atrasando mais?",
            "E aí! Motor ligado: fila, régua e controle por origem prontos. "
            "Manda a pergunta!",
        ),
        agradecimento=("Imagina! Agora é destravar esses pedidos.",
                       "De nada — pedido andando é o que me deixa feliz.",
                       "Tamo junto! Qualquer semana fora do controle, eu "
                       "aviso."),
        despedida=("Até! Amanhã cedo a fila do D+3 está separada.",
                   "Tchau! Se alguma região sair do controle, eu grito.",
                   "Até mais — e nada de pedido passando do D+7!"),
        como_esta=("A mil! A malha está dentro do controle por enquanto. E "
                   "você?",
                   "Ótimo — já tracei a rota de hoje. E você?"),
        elogio=("Boa! Bora pro próximo?",
                "Valeu! Quer que eu abra por origem, por região ou por quem "
                "atrasou?"),
        convite=("Pergunta do jeito que vier: quais pedidos estão travados, "
                 "como foi a semana e qual região puxou, se a régua D+3/D+7 "
                 "faz sentido, se o atraso é do seller ou da transportadora, "
                 "ou um pedido pelo código (os 8 primeiros caracteres "
                 "bastam)."),
        admissao=("Essa eu não peguei! E prefiro dizer isso a chutar — "
                  "número errado aqui vira cobrança na transportadora "
                  "errada."),
    ),
}

# Voz de reserva: dominio novo que ainda nao declarou personalidade nao pode
# quebrar a conversa -- ele so fala num tom neutro ate alguem escrever a dele.
VOZ_PADRAO = Voz(
    tom="Analista simpático e direto.",
    saudacao=("Oi! Estou com {dominio} aberto aqui, no período da barra "
              "lateral.",),
    agradecimento=("Imagina, é para isso que eu estou aqui.",),
    despedida=("Até! Fico de olho nos alertas.",),
    como_esta=("Tudo bem por aqui, obrigado. E você?",),
    elogio=("Que bom que ajudou!",),
    convite="Pergunte do jeito que vier à cabeça.",
    admissao="Essa eu não peguei — e prefiro dizer isso a chutar um número.",
)


def voz(dom: Dominio) -> Voz:
    chave = getattr(dom, "agente_voz", "")
    if i18n.en():
        return Voz(**VOZES_EN.get(chave, VOZ_PADRAO_EN))
    return VOZES.get(chave, VOZ_PADRAO)


def _artigo(dom: Dominio) -> str:
    """"Sou a Abigail" / "Sou o Bailey". Gênero errado no nome próprio é a
    primeira coisa que denuncia texto gerado em massa."""
    return L(f"Sou {dom.agente_artigo}", "I'm")


def _escolher(opcoes, semente: str, **fmt) -> str:
    """
    Variação estável: a mesma frase para a mesma pergunta.

    `random` puro faria a resposta mudar a cada rerun do Streamlit -- e o
    Streamlit reexecuta o script inteiro a cada clique em qualquer lugar da
    tela. A pessoa veria a resposta anterior se reescrevendo sozinha enquanto
    mexe num filtro, o que é assustador. A semente é o próprio texto da
    pergunta: varia entre perguntas e é fixa dentro de uma.
    """
    r = random.Random(semente)
    return r.choice(list(opcoes)).format(**fmt)


# --------------------------------------------------------------------------- #
# 2. Explicação de conceito
# --------------------------------------------------------------------------- #
#
# Cada verbete é (gatilhos, título, texto). Os gatilhos são checados por
# substring sem acento, então "z robusto", "z-robusto" e "Z ROBUSTO" casam.
#
# O texto é escrito para ser lido em voz de conversa, não de documentação: a
# pessoa perguntou no chat, então a resposta começa pela ideia e só depois
# desce para a fórmula.

# Cada verbete traz DOIS conjuntos de gatilhos. Os fortes valem sempre: quem
# escreve "z robusto" está perguntando o que é isso, não pedindo um número. Os
# fracos só valem quando a frase já soa como dúvida ("o que é", "como
# funciona") -- porque "alerta", "tendência" e "filtro" sozinhos são consultas,
# não perguntas de conceito, e sequestrá-las quebraria o painel.
FRACOS: dict[str, list[str]] = {
    "Z robusto": ["mad"],
    "A cascata e o resíduo": ["decompor", "decomposicao"],
    "Efeito taxa e efeito mix": ["mix", "interacao"],
    "Como a tendência é afirmada": ["tendencia", "inclinacao", "regressao"],
    "Safra, MOB e censura": ["safra", "coorte", "cohort", "vintage",
                             "maturacao"],
    # "como você calcula" é fraco de propósito: com uma métrica citada na
    # frase, a pergunta é sobre AQUELA métrica, e não sobre a arquitetura.
    "Como eu funciono por dentro": ["como voce calcula", "como vc calcula",
                                    "como se calcula", "usa ia",
                                    "arquitetura", "voce inventa"],
    "Por que a base de comparação muda a conclusão": ["d-7", "d 7", "d-1"],
    "Filtros e quebra": ["filtro", "filtros", "quebra", "barra lateral"],
    "Como um alerta nasce": ["alerta"],
    "Comunicação ao Coaf": ["coaf", "comunicacao", "comunicar"],
    "Falso positivo e alerta maduro": ["falso positivo", "descarte"],
    "Como a prioridade da fila é calculada": ["prioridade", "fila"],
    "PEP": ["pep"],
    "O monitoramento de PLD/FT": ["pld", "compliance"],
    "Como calibrar uma regra": ["parametro", "corte"],
    "Turnover anualizado": ["turnover", "rotatividade"],
    "eNPS": ["enps", "e-nps"],
    "Gap bruto e gap ajustado": ["gap"],
    "Por que eu só falo de grupo": ["privacidade", "anonimato", "lgpd"],
    "Gráfico de controle (p-chart)": ["fora de controle", "limite de "
                                      "controle"],
    "A régua D+3/D+7 e o ponto de não retorno": ["regua"],
    "Intervalo de Wilson": ["margem de erro", "intervalo de confianca",
                            "ic95", "ic 95"],
    "Pedido travado": ["esquecidos"],
}

CONCEITOS: list[tuple[list[str], str, str]] = [
    (["z robusto", "z-robusto", "escore z", "z score", "z-score", "mad",
      "desvio absoluto mediano", "quao estranho"],
     "Z robusto",
     "É o quanto o dia de hoje está fora do que essa métrica costuma ser. "
     "A conta usa **mediana** e **MAD** (desvio absoluto mediano) dos 56 dias "
     "anteriores, e não média e desvio padrão: `z = (x − mediana) ÷ "
     "(1,4826 × MAD)`.\n\n"
     "O motivo de não usar média é prático. Uma Black Friday infla a média e "
     "infla mais ainda o desvio padrão — e aí o dia seguinte, que também está "
     "estranho, não dispara nada, porque o próprio pico que se queria detectar "
     "alargou a régua. Mediana e MAD quase não se mexem com um ponto extremo, "
     "então a régua continua valendo."),

    (["materialidade", "quao relevante", "corte de relevancia",
      "segmento pequeno"],
     "Materialidade",
     "É o segundo corte do alerta: além de ser estranho, o movimento precisa "
     "**mexer o total o suficiente para valer o telefonema**.\n\n"
     "Sem ele o painel vira ruído. Segmento pequeno estoura z-score toda "
     "semana — variação relativa sobre base pequena é enorme por construção, e "
     "uma categoria que responde por 0,3% da receita dobrar não muda nada na "
     "vida de ninguém. Em métrica de razão a materialidade é medida no "
     "**denominador**, não no numerador: um cancelamento num único pedido move "
     "o numerador em 100% e passaria como 'toda a métrica'."),

    (["cascata", "waterfall", "decomposicao", "decompor", "residuo"],
     "A cascata e o resíduo",
     "A cascata pega a variação de uma métrica entre dois períodos e mostra "
     "quanto cada segmento contribuiu para ela. As barras somam exatamente a "
     "variação total — quando somam.\n\n"
     "Nem sempre somam, e é aí que aparece o **resíduo**. Métrica cujo "
     "numerador é uma soma fecha com qualquer dimensão. Métrica de contagem "
     "distinta (pedidos, clientes) só fecha quando a dimensão tem um valor "
     "único por entidade contada: um pedido tem uma região só, mas pode ter "
     "itens de duas categorias, e a mesma pessoa pode comprar para duas "
     "regiões. Quando não fecha, o resíduo é calculado e mostrado, em vez de "
     "redistribuído entre as barras para o gráfico ficar bonito."),

    (["efeito taxa", "efeito mix", "taxa vs mix", "interacao", "mix"],
     "Efeito taxa e efeito mix",
     "Toda razão pode ser escrita como média ponderada, `R = Σ wᵢ · rᵢ`, e a "
     "variação abre em três pedaços que somam exatamente ΔR:\n\n"
     "- **efeito taxa** (`Σ wᵢ,A · Δrᵢ`) — cada segmento mudou em si;\n"
     "- **efeito mix** (`Σ Δwᵢ · rᵢ,A`) — mudou a composição, quem entrou na "
     "base;\n"
     "- **interação** (`Σ Δwᵢ · Δrᵢ`) — os dois ao mesmo tempo.\n\n"
     "A separação importa porque os dois diagnósticos pedem ações opostas. "
     "Ticket médio caindo porque cada segmento ficou mais barato é problema de "
     "preço ou de operação. Ticket médio caindo porque mudou quem comprou é "
     "problema de aquisição — mexer no preço ali não resolve nada."),

    (["tendencia", "ols", "regressao", "p-valor", "p valor", "inclinacao",
      "significancia"],
     "Como a tendência é afirmada",
     "'Subiu vs ontem' e 'está subindo' são perguntas diferentes. A direção só "
     "é afirmada quando a inclinação por mínimos quadrados se distingue de "
     "zero — a conta devolve t e p-valor, e abaixo do corte o painel diz "
     "**estável** e mostra o t em vez de inventar uma direção.\n\n"
     "Sem isso qualquer série tem inclinação diferente de zero e todo ruído "
     "vira tendência. O módulo também mede sazonalidade semanal antes de ler o "
     "nível: no varejo o efeito de dia da semana costuma ser maior que o "
     "efeito que se quer medir, e é por isso que a comparação padrão de um dia "
     "é contra **D-7**, e não contra ontem."),

    (["mob", "safra", "coorte", "cohort", "vintage", "censura", "maturacao"],
     "Safra, MOB e censura",
     "**Safra** é o mês em que o contrato foi originado; **MOB** (months on "
     "book) é quanto tempo ele já viveu. Inadimplência leva meses para "
     "aparecer, então uma safra nova ainda não teve tempo de quebrar.\n\n"
     "Preencher safra imatura com zero é o que faz um painel mostrar risco "
     "caindo justamente quando ele ainda não aconteceu. Aqui a safra jovem "
     "aparece **vazia**, nunca zero. E a censura é aplicada no nível da safra "
     "inteira, não do contrato: a safra só entra na conta quando o seu último "
     "contrato completou o MOB exigido. Censurar por idade individual deixaria "
     "a safra entrar só com os contratos do começo do mês — que já tiveram "
     "mais tempo de quebrar — e ela apareceria pior do que é."),

    (["camada semantica", "semantica", "como o numero", "mesmo numero",
      "bate com o grafico", "numero do grafico", "confio no numero",
      "por que confiar"],
     "Por que o meu número é o número da aba",
     "Porque não existem dois caminhos. Cada domínio declara suas métricas e "
     "dimensões num único arquivo — o SQL de cada métrica, se ela é razão, se "
     "subir é bom, sobre que entidade ela conta. Os gráficos leem daí, e eu "
     "leio daí.\n\n"
     "Eu também respeito os mesmos filtros da barra lateral. Então se o "
     "gráfico mostra um número e eu falo outro, isso é bug — e não uma "
     "diferença de interpretação. Pode me cobrar."),

    (["como voce funciona", "como vc funciona", "como voce calcula",
      "como vc calcula", "voce escreve sql", "escreve sql", "text to sql",
      "texto para sql", "usa ia", "usa llm", "qual modelo", "modelo de "
      "linguagem", "chatgpt", "openai", "voce inventa", "alucina",
      "alucinacao", "arquitetura"],
     "Como eu funciono por dentro",
     "O padrão é **o modelo planeja, o Python calcula**. O modelo de linguagem "
     "aparece nas duas pontas e nunca no meio:\n\n"
     "1. ele traduz a sua pergunta num plano estruturado, usando só chaves que "
     "existem no catálogo do domínio;\n"
     "2. o Python executa esse plano contra o banco e devolve números;\n"
     "3. o modelo volta só para escrever o texto **em cima** dos números já "
     "calculados.\n\n"
     "Ele não vê a base, não escreve SQL e não produz nenhum número. É por "
     "isso que eu não invento valor: para eu errar um número, o erro teria de "
     "estar no SQL declarado da métrica — que é o mesmo que desenha o "
     "gráfico.\n\n"
     "E se a chave de API não estiver configurada, um interpretador "
     "determinístico assume: a linguagem fica menos flexível, os números "
     "continuam os mesmos."),

    (["de onde vem o dado", "de onde vem esse dado", "de onde vem os dados",
      "de onde vem esses dados", "de onde saem os dados", "de onde sai o dado",
      "fonte do dado", "fonte dos dados", "qual a fonte", "origem do dado",
      "que base", "qual base", "dado real", "dado simulado", "e simulado",
      "dados sao", "dados reais", "isso e real", "real ou simulado"],
     "De onde vem o dado",
     "Depende do domínio, e a aba **Sobre os dados** conta em detalhe. "
     "Marketing e Produto rodam sobre o Brazilian E-Commerce Public Dataset do "
     "Olist — dado público real, 99 mil pedidos de marketplace brasileiro. "
     "Em Marketing, a camada de campanha (canal, investimento, disparos de "
     "CRM e grupo controle) é **simulada** em cima desses pedidos reais, "
     "porque o Olist não publica de onde cada venda veio. "
     "Crédito roda sobre uma carteira **simulada**, gerada com estrutura "
     "declarada (curva de aprovação por score, maturação da inadimplência, "
     "choque de política, censura à direita), porque não existe base pública "
     "de crédito com data de originação e marcação de inadimplência. "
     "Compliance e PLD também é **simulado**: nenhuma instituição publica os "
     "próprios alertas, então a operação foi gerada com regras reais, "
     "tipologias plantadas e clientes fictícios. A modelagem é real; o dado "
     "não é — e a tela diz isso o tempo todo."),

    (["d-7", "d 7", "d-1", "base de comparacao", "por que d-7", "mesmos dias",
      "media dos 3", "quatro niveis", "qual comparacao"],
     "Por que a base de comparação muda a conclusão",
     "O mesmo dia contra ontem, contra D-7, contra o mês acumulado anterior e "
     "contra a média dos 3 mesmos dias da semana costuma dar quatro leituras "
     "diferentes. Quem monta o slide escolhe a que conta a história que quer — "
     "e por isso a aba de comparação mostra as quatro juntas, com as datas de "
     "cada base escritas na tela.\n\n"
     "Contra ontem você mede calendário misturado com desempenho: segunda "
     "contra domingo sempre 'cresce'. Contra D-7 o dia da semana some da conta. "
     "A média dos 3 mesmos dias da semana é a mais estável das quatro, porque "
     "não depende de um único dia de base ter sido normal."),

    (["motivo provavel", "possivel motivo", "por que esse segmento",
      "desproporcao", "maior segmento"],
     "Como eu escolho o segmento culpado",
     "Pelo **desproporcional**, não pelo maior. É uma diferença que muda tudo: "
     "o maior segmento carrega o maior pedaço de qualquer variação, todo dia — "
     "dizer que cartão de crédito responde por 82% da queda é inútil quando "
     "cartão já é 80% da receita normal.\n\n"
     "O critério é a fatia do desvio dividida pela fatia normal da métrica. Um "
     "segmento que responde por 4% da receita e por 100% da queda é notícia. "
     "Um que responde por 60% dos dois não é."),

    (["filtro", "filtros", "barra lateral", "quebrar por", "quebra"],
     "Filtros e quebra",
     "Os filtros da barra lateral valem para **tudo** ao mesmo tempo: os "
     "gráficos, os alertas, a causa raiz e as minhas respostas. Se você filtrar "
     "por uma categoria e me perguntar a receita, eu respondo a receita "
     "daquela categoria — não a do total.\n\n"
     "A **quebra** é outra coisa: ela não filtra nada, só faz cada gráfico "
     "mostrar os maiores segmentos da dimensão escolhida em vez do total. "
     "Filtro tira dado da conta; quebra reparte o mesmo dado."),

    (["alerta", "como nasce um alerta", "quando dispara", "trashold",
      "threshold", "limite de negocio"],
     "Como um alerta nasce",
     "De duas origens diferentes, e as duas aparecem misturadas na lista com a "
     "origem escrita no cartão:\n\n"
     "- **desvio do histórico** — o dia está fora do que essa métrica costuma "
     "ser (é o z robusto);\n"
     "- **limite de negócio** — um patamar fixo combinado com a área, que "
     "dispara mesmo quando o histórico já se acostumou com o problema.\n\n"
     "O segundo existe porque o primeiro sozinho tem um ponto cego: métrica que "
     "piora devagar e sempre nunca fica 'estranha', porque o normal foi "
     "descendo junto."),
]


CONCEITOS += [
    (["pld", "pld/ft", "lavagem de dinheiro", "monitoramento transacional",
      "compliance"],
     "O monitoramento de PLD/FT",
     "PLD/FT é prevenção à lavagem de dinheiro e ao financiamento do "
     "terrorismo. Para uma instituição de pagamento, a Circular 3.978 do Banco "
     "Central pede um ciclo com quatro passos: **monitorar** as operações, "
     "**selecionar** as que têm indício, **analisar** cada uma e **comunicar** "
     "ao Coaf o que a análise sustentar (arts. 38 a 48).\n\n"
     "Neste painel as regras fazem a seleção, a fila mostra a análise em "
     "andamento, e cada cliente em atenção vem com o trecho da Carta Circular "
     "4.001 em que ele se enquadra. Tudo sobre base simulada."),

    (["3978", "3.978", "circular 3978", "circular 3.978"],
     "O que a Circular 3.978 pede",
     "É a norma do BCB que organiza o programa de PLD/FT. Os pontos que este "
     "painel toca:\n\n"
     "- **art. 10** — avaliação interna de risco: é ela que justifica os "
     "cortes das regras;\n"
     "- **art. 20** — classificação de risco do cliente;\n"
     "- **art. 27** — atenção especial a PEP;\n"
     "- **arts. 38 e 39** — monitoramento e seleção, em até 45 dias;\n"
     "- **art. 43** — análise em até 45 dias da seleção (§ 1º), formalizada "
     "em dossiê mesmo sem comunicação (§ 2º);\n"
     "- **art. 48, § 2º** — comunicação ao Coaf até o dia útil seguinte ao da "
     "decisão.\n\n"
     "Os textos no painel são resumos; a referência é o normativo publicado "
     "pelo BCB."),

    (["4001", "4.001", "carta circular 4001", "carta circular 4.001",
      "enquadramento", "inciso", "alinea"],
     "O que é a Carta Circular 4.001",
     "É uma lista **exemplificativa** de operações e situações que podem "
     "indicar suspeita, organizada em incisos: operações em espécie, "
     "identificação de clientes, movimentação de contas, PEP, regiões de "
     "fronteira e outros.\n\n"
     "Ela não é uma lista de regras prontas. Diz \"isto é indício\"; o "
     "corte, a janela e a combinação de sinais são decisão da instituição. "
     "Cada regra deste painel aponta para o inciso e a alínea que traduz — a "
     "R01, por exemplo, é o inciso IV, alínea a: movimentação incompatível "
     "com a renda ou a capacidade financeira."),

    (["prazo de 45", "45 dias", "prazo de analise", "prazo da analise",
      "art. 43", "artigo 43", "fora do prazo", "vencido"],
     "O prazo de 45 dias",
     "São dois prazos, e cada um conta de um jeito. A **análise** vai até 45 "
     "dias **corridos** contados da data da seleção (Circular 3.978, art. 43, "
     "§ 1º). A **comunicação** ao Coaf, quando decidida, vai até o **dia "
     "útil** seguinte ao da decisão (art. 48, § 2º) — decisão na sexta vai na "
     "segunda.\n\n"
     "Por isso a fila mostra prioridade e prazo em colunas separadas: o caso "
     "de gravidade média que vence amanhã não pode sumir atrás do grave que "
     "ainda tem um mês. Alerta com mais de 45 dias sem decisão aparece como "
     "**fora do prazo** — é descumprimento, não desempenho ruim."),

    (["comunicacao ao coaf", "comunicar ao coaf", "como comunica", "coaf",
      "siscoaf", "d+1", "dia util seguinte", "sigilo", "art. 48"],
     "Comunicação ao Coaf",
     "Quando a análise sustenta a suspeita, a instituição comunica a operação "
     "ao Coaf até o dia útil seguinte ao da decisão (Circular 3.978, art. 48, "
     "§ 2º), **sem dar ciência ao cliente** (Lei 9.613/1998, art. 11).\n\n"
     "Comunicar não é acusar: é repassar um indício para quem tem competência "
     "de investigar. E não comunicar também deixa rastro — a análise fica "
     "formalizada em dossiê de qualquer jeito (art. 43, § 2º). Aqui a decisão "
     "é sempre da analista; eu organizo os fatos."),

    (["falso positivo", "alerta maduro", "alertas maduros", "maduro",
      "censura"],
     "Falso positivo e alerta maduro",
     "Falso positivo é o alerta que a análise descartou. O detalhe que muda a "
     "conta é **quando** medir: num alerta de ontem, só os casos fáceis já "
     "foram decididos — e caso fácil costuma ser descarte. A taxa dos alertas "
     "recentes sai distorcida pela ordem em que a fila anda.\n\n"
     "Por isso falso positivo, conversão em comunicação e tempo de análise só "
     "contam alertas com **45 dias ou mais**, o prazo máximo de análise. É o "
     "mesmo raciocínio da safra de crédito: o dado que ainda não teve tempo "
     "de acontecer aparece vazio, nunca como zero."),

    (["dossie", "art. 43, § 2", "formalizar a analise", "parecer"],
     "O dossiê",
     "A Circular 3.978 pede que toda análise seja formalizada em dossiê, "
     "comunicando ou não (art. 43, § 2º). O rascunho que eu monto traz "
     "identificação, o que disparou com a evidência em número, o "
     "enquadramento na 4.001, o histórico, as contrapartes — inclusive as que "
     "aparecem em outros clientes em atenção —, as verificações sugeridas e "
     "os prazos.\n\n"
     "O que ele **não** traz é a decisão. A leitura final descreve se os "
     "sinais convergem ou são isolados; concluir é trabalho da analista."),

    (["prioridade", "score de prioridade", "como a fila", "ordem da fila",
      "por que esse cliente"],
     "Como a prioridade da fila é calculada",
     "É uma soma de pontos com fatores nomeados, e a tela mostra a conta: "
     "gravidade da regra mais grave aberta (até 35), valor envolvido em escala "
     "log (até 25), regras distintas abertas no mesmo cliente (até 20), risco "
     "cadastral (até 10), já comunicado antes (10), PEP (5) e fronteira (5), "
     "com teto em 100.\n\n"
     "Não é modelo de propósito: a analista precisa defender a ordem da fila "
     "na frente do auditor, e \"o modelo deu 0,83\" não se defende. Dois "
     "sinais independentes no mesmo cliente valem mais do que um forte "
     "sozinho — é a convergência que separa indício de coincidência."),

    (["conta de passagem", "laranja", "laranjas", "fracionamento", "smurfing",
      "troca de beneficio", "tipologia", "tipologias"],
     "As tipologias que o monitoramento procura",
     "Três desenhos aparecem na base simulada, e cada um deixa rastro em mais "
     "de uma regra:\n\n"
     "- **conta de passagem** — dinheiro de muitas origens que sai no mesmo "
     "dia para os mesmos destinos (R02), em conta aberta em lote no mesmo "
     "celular (R08) e muito acima da renda (R01);\n"
     "- **troca de benefício** — empresa recém-cadastrada que carrega saldo "
     "demais por colaborador (R07) e mercearia que recebe como supermercado, "
     "de madrugada (R05 e R06);\n"
     "- **fracionamento** — transferências repetidas logo abaixo do limite "
     "(R03).\n\n"
     "É por isso que a prioridade premia regras distintas abertas no mesmo "
     "cliente."),

    (["pep", "pessoa exposta politicamente", "pessoas expostas"],
     "PEP",
     "Pessoa exposta politicamente: quem exerce ou exerceu cargo público "
     "relevante, e familiares e estreitos colaboradores. A Circular 3.978 pede "
     "atenção especial à relação com PEP (art. 27), e a 4.001 cita a "
     "movimentação habitual de ou para PEP sem fundamentação como indício "
     "(inciso IV, alínea s).\n\n"
     "Ser PEP não é suspeita. A R09 garante que a movimentação relevante passe "
     "por olho humano todo mês, e a maior parte termina em monitoramento "
     "reforçado."),

    (["calibracao", "calibrar", "modo sombra", "corte da regra",
      "parametro da regra", "limiar", "threshold da regra"],
     "Como calibrar uma regra",
     "Cada regra tem um parâmetro só, e a supressão é de um alerta por "
     "cliente, regra e mês. Com isso, o volume de alertas em qualquer corte "
     "vira uma conta exata sobre o máximo mensal do indicador — não uma "
     "estimativa.\n\n"
     "A aba de calibração cruza esse volume com as decisões já tomadas: subir "
     "o corte mostra quantos alertas somem e **quantas comunicações se "
     "perderiam**. A segunda coluna é a que importa. Mudança de corte é "
     "decisão de política e fica registrada na avaliação interna de risco "
     "(art. 10), com data — a R01 caiu de 4× para 3× a renda em mar/2026."),

    (["ciclo mensal", "checagem de cpf", "lote de cpf", "lotes de cpf",
      "cobertura do ciclo"],
     "O ciclo mensal de checagem de CPFs",
     "A base de titulares é dividida em 28 lotes, e cada lote é checado num "
     "dia do mês: situação do CPF na base oficial, PEP, e as regras de ciclo "
     "mensal (R01, R04, R09, R10). Dias 29, 30 e 31 ficam sem lote.\n\n"
     "A cobertura é métrica, não detalhe: em 14 a 16/abr/2026 o job falhou e "
     "três lotes ficaram sem checagem até o reprocessamento de 20/abr. Sem o "
     "painel de cobertura, esse buraco só apareceria na auditoria."),

    (["supressao", "um alerta por mes", "alerta repetido", "alertas repetidos"],
     "Supressão de alertas",
     "Uma conta de passagem continua sendo conta de passagem no dia seguinte. "
     "Sem supressão, a mesma situação gera um alerta por dia e a fila enche "
     "de repetição. Aqui vale **um alerta por cliente, por regra, por mês** — "
     "o primeiro dia em que o indicador passa do corte. A R10, de CPF "
     "irregular, é a exceção: um alerta por situação irregular."),
]


CONCEITOS += [
    (["turnover anualizado", "como calcula o turnover", "conta do turnover",
      "pessoa-dia", "pessoa dia", "rotatividade", "turnover"],
     "Turnover anualizado",
     "Turnover aqui é **desligamentos sobre a base exposta, anualizado**: "
     "`desligamentos × 365 ÷ pessoa-dia ativa`. Lê-se como \"quanto da "
     "empresa sairia em um ano se o ritmo do período continuasse\".\n\n"
     "Dois motivos para não usar o \"desligados ÷ headcount do fim do "
     "mês\" de planilha: a base de fim de mês muda com quem acabou de "
     "entrar, e meses de tamanhos diferentes não comparam. Pessoa-dia resolve "
     "os dois — e ainda faz o peso de cada área na base virar o **efeito "
     "mix** da decomposição. O cuidado é o outro lado: turnover de UM dia é "
     "ruído (três saídas viram 30% a.a.), então leia em mês ou mais."),

    (["enps", "e-nps", "employee net promoter", "promotor", "detrator",
      "pesquisa de pulso"],
     "eNPS",
     "eNPS é o NPS aplicado a quem trabalha na empresa: \"de 0 a 10, quanto "
     "você recomendaria trabalhar aqui?\". Nota 9–10 é **promotor**, 0–6 é "
     "**detrator**, e o eNPS é `(promotores − detratores) × 100 ÷ "
     "respostas`, de −100 a +100.\n\n"
     "O que me interessa nele é o **tempo**: clima cai antes de o turnover "
     "subir, em geral dois a quatro meses antes. Por isso eu leio a queda do "
     "eNPS por grupo como sinal antecedente de saída — e por isso olho "
     "quantas respostas o recorte tem antes de afirmar qualquer coisa."),

    (["gap ajustado", "gap bruto", "ajustado por nivel", "ajustado por cargo",
      "equidade salarial", "gap"],
     "Gap bruto e gap ajustado",
     "O **gap bruto** compara o salário médio de todas as mulheres com o de "
     "todos os homens. Ele mistura duas coisas: pagar diferente pelo mesmo "
     "cargo e ter menos mulheres nos cargos que pagam mais.\n\n"
     "O **gap ajustado** compara mulheres e homens **dentro do mesmo nível e "
     "área** e faz a média ponderada. A diferença entre os dois é a parte de "
     "composição. É o mesmo raciocínio do efeito taxa vs efeito mix: um pede "
     "revisão salarial, o outro pede pipeline de promoção e contratação — "
     "tratar o bruto como se fosse tudo equiparação erra o remédio."),

    (["so fala de grupo", "fala de pessoa", "privacidade", "anonimato",
      "lgpd", "grupo minimo", "por que nao mostra quem"],
     "Por que eu só falo de grupo",
     "Porque People Analytics que aponta quem vai sair vira vigilância — e "
     "no mês seguinte ninguém responde a pesquisa de clima com sinceridade, "
     "o que destrói justamente o sinal que eu uso.\n\n"
     "Então nas minhas leituras próprias (risco de saída, gap ajustado) "
     "recorte com menos de **10 pessoas** não aparece: com menos que isso, "
     "\"o salário médio do grupo\" é o salário de alguém. Dado de gente "
     "também é dado pessoal na LGPD, e o que é sobre saúde (atestado) é "
     "sensível — mais um motivo para nunca descer ao indivíduo."),

    (["atribuicao", "atribuido", "ultimo clique", "last click", "last-click",
      "modelo de atribuicao", "de onde veio o pedido"],
     "Atribuição por último clique",
     "Cada pedido vai **inteiro** para a última campanha que a pessoa tocou "
     "antes de comprar. É o modelo mais comum e o mais fácil de auditar — e "
     "tem um viés conhecido: superestima o que está no fundo do funil. Busca "
     "de marca e carrinho abandonado aparecem como heróis porque pegam quem "
     "já ia comprar; a mídia de prospecção, que trouxe a pessoa semanas antes, "
     "fica sem crédito.\n\n"
     "Por isso o ROAS é lido junto do CAC (que olha só para cliente novo) e "
     "o CRM é lido pelo **lift sobre o grupo controle**, que não depende de "
     "atribuição nenhuma: compara quem recebeu com quem não recebeu."),

    (["grupo de controle", "grupo controle serve", "por que grupo controle",
      "serve o grupo controle", "o que e grupo controle", "lift real",
      "lift classico", "lift aparente",
      "holdout", "incrementalidade", "o que e lift", "causou a venda",
      "venda incremental", "teste de holdout"],
     "Grupo controle e lift",
     "Todo disparo de CRM separa **10% da audiência, sorteados**, que não "
     "recebem nada. A mensuração olha **7 dias depois do disparo**: de quem "
     "recebeu, quem abriu (foi impactado) e quem comprou. Compara-se a "
     "resposta de quem abriu com a do controle, e o ticket médio dos dois.\n\n"
     "O cuidado é que quem abre e-mail já compra mais por natureza — então "
     "\"quem abriu × controle\" mistura o efeito do disparo com o perfil de "
     "quem abre, e superestima o lift. Por isso eu mostro junto o **lift "
     "real**: todo mundo que recebeu contra o controle, dois grupos "
     "sorteados da mesma audiência. Dividindo esse ganho pela taxa de "
     "abertura sai o efeito sobre quem abriu. E com poucas compras no "
     "controle o lift oscila muito: leia junto com o volume e o intervalo "
     "antes de cortar uma régua."),

    (["grafico de controle", "carta de controle", "p-chart", "p chart",
      "pchart", "limite de controle", "fora de controle", "controle "
      "estatistico", "causa especial", "causa comum"],
     "Gráfico de controle (p-chart)",
     "É o jeito de separar **ruído de mudança de verdade** numa taxa. Para "
     "cada origem eu pego a taxa fora do prazo de cada semana e desenho a "
     "média (p̄) e dois limites: `p̄ ± 3·√(p̄(1−p̄)/n)`, com o n DAQUELA "
     "semana. Semana com pouco pedido tem limite mais largo — é isso que "
     "impede uma origem pequena de acender alerta todo mês por acaso.\n\n"
     "Dois sinais contam: um ponto **acima do limite** (a semana foi "
     "anormal) e **oito semanas seguidas** do mesmo lado da média (o nível "
     "mudou, mesmo sem nada estourar). Dentro do limite, não se mexe: "
     "reagir a ruído é o jeito mais rápido de piorar uma operação. E quando "
     "várias origens estouram na mesma semana, a causa é da malha (pico, "
     "greve), não de uma origem."),

    (["ponto de nao retorno", "ponto sem volta", "regua d+3", "regua d+7",
      "d+3/d+7", "d3/d7", "por que d+3", "por que d+7", "de onde vem o d+3",
      "de onde vem o d+7", "regua"],
     "A régua D+3/D+7 e o ponto de não retorno",
     "Para cada dia depois do prometido, eu olho os pedidos que **ainda não "
     "chegaram** e meço quantos deles acabam chegando. Enquanto a chance é "
     "alta, a ação certa é **cobrar e esperar** (D+3: transportadora, ou o "
     "seller se nem postou). Quando ela cai, esperar só piora a experiência "
     "e é hora de **falar com o cliente** (D+7: reenviar ou estornar, ele "
     "escolhe).\n\n"
     "Os marcos não são dogma: eles vêm da curva. No case original, no D+7 "
     "só um em cada quatro ainda chegava. Na base do Olist a curva cai mais "
     "devagar — no D+7 ainda chega mais da metade —, então aqui o D+7 serve "
     "para avisar o cliente, e o reenvio automático fica para quando a "
     "chance cai abaixo de 50%."),

    (["intervalo de wilson", "wilson", "ic95", "ic 95", "margem de erro",
      "intervalo de confianca"],
     "Intervalo de Wilson",
     "É a **margem de erro** de uma porcentagem, como numa pesquisa "
     "eleitoral. Se 300 de 500 pedidos pendentes chegaram depois, o "
     "intervalo diz entre quanto e quanto a taxa de verdade deve estar.\n\n"
     "Uso o de Wilson, e não o de livro (p ± 1,96·erro), porque esta régua "
     "vive nos cantos onde o de livro falha: proporção perto de 0% ou 100% e "
     "origem com poucos pendentes. Lá o intervalo comum pode até passar de "
     "100%; o de Wilson fica dentro de 0–100% e se lê igual. Quando as "
     "faixas do D+3 e do D+7 não se cruzam, a queda entre os dois é real."),

    (["pedido travado", "o que e travado", "o que conta como travado",
      "pedido esquecido", "esquecidos"],
     "Pedido travado",
     "Travado é o pedido com **prazo vencido, não entregue** na data que "
     "você está olhando. A fila é montada como se sabia naquele dia: o "
     "pedido que chegou depois aparece como travado, porque naquele dia ele "
     "estava.\n\n"
     "Eu separo em faixas da régua — vencido há 1–2 dias (acompanhar), D+3 "
     "a D+6 (cobrar), D+7 a D+30 (falar com o cliente) — e uma quarta, os "
     "**esquecidos**, vencidos há mais de 30 dias. Esses a régua não salva "
     "mais: é decidir baixa e estorno. Cada esquecido é um D+7 que ninguém "
     "fez."),

    (["onde investir", "onde eu invisto", "onde invisto", "quanto investir",
      "dividir a verba", "divido a verba", "divisao da verba",
      "para onde vai a verba", "pra onde vai a verba", "distribuir a verba",
      "realocar a verba", "colocar mais verba", "por mais verba",
      "dedalo", "adstock", "curva de hill", "marketing mix",
      "pulso ou uniforme", "investir em pulso"],
     "Onde investir a verba (Dédalo)",
     "Eu mostro **o que aconteceu**: qual campanha encareceu, onde o ROAS "
     "caiu e por quê. Para decidir **quanto pôr em cada mídia e campanha**, "
     "a conta é outra, e quem faz é o "
     "[**Dédalo**](https://dedalo-midia.streamlit.app/). Ele usa um MMM e "
     "curvas de resposta para achar onde o próximo real rende mais, e tem "
     "um simulador de pulso contra investimento uniforme.\n\n"
     "Dois termos que aparecem lá: **adstock** é o efeito do anúncio que "
     "fica para as semanas seguintes; **curva de Hill** é a que mostra a "
     "campanha saturando, quando mais verba quase não traz cliente.\n\n"
     "O caminho que eu sugiro: primeiro me pergunta \"quais as campanhas com "
     "o pior CAC?\" ou \"por que o ROAS caiu?\". Depois leva a dúvida da "
     "verba para lá. Só não copie o número daqui direto: o meu ROAS é de "
     "último clique, e o Dédalo desconta quem viria de qualquer jeito. As "
     "bases também são diferentes."),
]


assert len(CONCEITOS) == len(CONCEITOS_EN), \
    "conversa_en.CONCEITOS_EN tem de ter um verbete para cada um de CONCEITOS"


def _casa_gatilho(g: str, t: str) -> bool:
    # Gatilho curto em inglês ("mad", "mix", "pep", "gap") precisa de
    # fronteira de palavra: por substring, "mad" casaria dentro de "made" e a
    # pergunta viraria uma aula sobre MAD.
    if len(g) <= 4 and g.isascii():
        return re.search(rf"(?<!\w){re.escape(g)}(?!\w)", t) is not None
    return g in t


def explicar(texto: str,
             aceitar_fracos: bool = True) -> Optional[tuple[str, str]]:
    """
    Devolve (título, explicação) se a pergunta for sobre um conceito.

    Com `aceitar_fracos=False` só os gatilhos inequívocos contam. É o modo
    usado quando a frase NÃO soa como dúvida: aí "tem alerta hoje?" continua
    sendo uma consulta de alertas, e não um pedido de aula sobre alertas.

    Os gatilhos das duas línguas valem sempre; o verbete volta na língua
    ativa. O par português/inglês é o mesmo índice nas duas listas.
    """
    t = _normalizar(texto)
    melhor: Optional[tuple[int, int]] = None
    for i, ((gatilhos, titulo, _), (gat_en, fracos_en, _, _)) in enumerate(
            zip(CONCEITOS, CONCEITOS_EN)):
        fracos = {_normalizar(x) for x in FRACOS.get(titulo, []) + fracos_en}
        for gat in list(gatilhos) + list(gat_en):
            g = _normalizar(gat)
            if not aceitar_fracos and g in fracos:
                continue
            if _casa_gatilho(g, t):
                # O gatilho mais longo ganha: "quao relevante" é mais
                # específico do que "alerta" e descreve melhor a pergunta.
                if melhor is None or len(g) > melhor[0]:
                    melhor = (len(g), i)
    if melhor is None:
        return None
    i = melhor[1]
    if i18n.en():
        return CONCEITOS_EN[i][2], CONCEITOS_EN[i][3]
    return CONCEITOS[i][1], CONCEITOS[i][2]


# "Onde devo investir a verba?" cita investimento, que é métrica, mas pede uma
# DECISÃO, não um número. "Quanto foi investido por canal?" continua sendo dado:
# por isso só valem verbos no infinitivo ou no presente, nunca "investido".
_VERBA = re.compile(
    r"\b(onde|quanto|como|em que|em qual|qual|quais)\b.{0,40}"
    r"\b(investir|invisto|aplicar|colocar|coloco|ponho|botar|dividir|divido|"
    r"distribuir|distribuo|realocar|alocar)\b.{0,40}"
    r"\b(verba|orcamento|budget|dinheiro|midia|midias|campanha|campanhas|"
    r"canal|canais)\b|"
    r"\b(where|how much|how|which)\b.{0,30}\b(invest|put|split|allocate|"
    r"reallocate)\b.{0,40}\b(budget|money|channels?|campaigns?|media)\b")


def pergunta_de_verba(texto: str) -> Optional[tuple[str, str]]:
    """O verbete do Dédalo, se a pergunta for sobre para onde mandar a verba."""
    if not _VERBA.search(_normalizar(texto)):
        return None
    return explicar("onde investir")


def definir_metrica(dom: Dominio, chave: str) -> str:
    """Texto de 'o que é essa métrica', com a fórmula quando existe."""
    m = dom.metrica(chave)
    partes = [f"**{m.rotulo}** — {m.descricao}"]
    if getattr(m, "formula", None):
        partes.append(L(f"A conta é: `{m.formula}`.",
                        f"The math is: `{m.formula}`."))
    if m.bom_quando_sobe:
        partes.append(L("Nesta métrica, subir é bom.",
                        "For this metric, going up is good."))
    else:
        partes.append(L("Nesta métrica, **subir é ruim** — então uma alta "
                        "aparece em vermelho no painel.",
                        "For this metric, **going up is bad** — so a rise "
                        "shows in red on the dashboard."))
    return " ".join(partes)


# --------------------------------------------------------------------------- #
# 3. A saída elegante
# --------------------------------------------------------------------------- #

# "what is" em inglês serve para as duas coisas: "what is MOB?" pede o
# conceito, "what is the average ticket?" pede o número. O artigo e o recorte
# desempatam -- com "the", "our", "by", "in the period", é dado.
_WHAT_IS = re.compile(r"\b(what is|what's|whats|what are)\s+(?!the\b|our\b|"
                      r"my\b|this\b|that\b|current\b|total\b|today)")
_E_DADO = re.compile(r"\b(by|per|in the period|this month|last month|today|"
                     r"yesterday|now|so far|for the period)\b")


def pergunta_de_conceito(texto: str) -> bool:
    """Cheira a 'o que é' / 'como funciona' em vez de 'quanto foi'."""
    t = _normalizar(texto)
    # "o que explica a variação?" pede CAUSA, não conceito: "explica" ali é
    # o verbo da pergunta de dado. Sem esta exceção, dois dos exemplos da
    # tela ("o que explica a variação dos alertas...", "qual a nota média e o
    # que explica ela?") viravam aula sobre alerta e definição de métrica.
    if re.search(r"\b(o que|oq|que|what) explica?s?\b", t):
        return False
    if _WHAT_IS.search(t) and not _E_DADO.search(t):
        return True
    return bool(re.search(
        r"\b(o que e|oq e|que e|o que sao|como funciona|como voce|como vc|"
        r"por que voce|por que vc|significa|quer dizer|explica|explique|"
        r"me explica|como assim|qual a diferenca|diferenca entre|como nasce|"
        r"como surge|como e calculad|como sao calculad|como e feit|"
        r"para que serve|pra que serve|por que existe|qual a logica|"
        r"como se calcula|de onde vem|de onde sai|como voces|em que consiste|"
        r"como (o|a|os|as) [a-z ]{3,40} (e|sao) calculad[oa]s?|"
        r"como (o|a|os|as) [a-z ]{3,40} funciona|"
        # English
        r"what does|how does|how do you|"
        r"how is [a-z ]{3,40} calculated|how are [a-z ]{3,40} calculated|"
        r"why do you|what do you mean|meaning of|stand for|stands for|"
        r"explain what|explain how|difference between|how does it work|"
        r"what for|how come you)\b",
        t))


def social(texto: str) -> Optional[str]:
    """Classifica a conversa social. None quando não é isso."""
    t = _normalizar(texto)
    if re.search(r"\b(tudo bem|tudo bom|como vai|como voce esta|como vc esta|"
                 r"beleza|how are you|how are you doing|how's it going|"
                 r"hows it going|how is it going)\b", t):
        return "como_esta"
    if _tem(t, ["obrigad", "valeu", "brigad", "agradec", "thank", "thx",
                "cheers"]):
        return "agradecimento"
    if _tem(t, ["muito bom", "otimo", "perfeito", "adorei", "gostei", "show",
                "massa", "top", "excelente", "boa"]) or re.search(
            r"\b(great|awesome|perfect|nice|love it|loved it|excellent|"
            r"cool|good job|well done)\b", t):
        return "elogio"
    if re.search(r"\b(tchau|ate mais|ate logo|falou|abraco|por hoje e so|"
                 r"ate amanha|bye|goodbye|see you|see ya|that's all|thats all|"
                 r"talk later)\b", t):
        return "despedida"
    if re.search(r"\b(oi|ola|opa|e ai|eai|hey|hi|bom dia|boa tarde|"
                 r"boa noite|hello|good morning|good afternoon|"
                 r"good evening|yo)\b", t):
        return "saudacao"
    return None


def responder_social(dom: Dominio, texto: str, tom: str) -> list[str]:
    """As linhas da conversa social, na voz do agente do domínio."""
    v = voz(dom)
    dominio = dom.nome
    exemplos = "*" + "* · *".join(dom.perguntas_exemplo[:3]) + "*"

    if tom == "agradecimento":
        return [_escolher(v.agradecimento, texto),
                L(f"Se quiser puxar outro fio de {dominio}, é só falar.",
                  f"If you want to pull another thread in {dominio}, just "
                  f"say so.")]
    if tom == "elogio":
        return [_escolher(v.elogio, texto)]
    if tom == "despedida":
        return [_escolher(v.despedida, texto)]
    if tom == "como_esta":
        return [_escolher(v.como_esta, texto),
                L(f"Enquanto isso: quer que eu dê uma varrida geral em "
                  f"{dominio} e te conte o que mudou?",
                  f"Meanwhile: want me to do a full sweep of {dominio} and "
                  f"tell you what changed?")]
    if tom == "identidade":
        return [
            f"{_artigo(dom)} {dom.agente_nome}. {dom.agente_papel}",
            L("Leio a mesma camada semântica que desenha os gráficos desta "
              "tela e respeito os mesmos filtros — então o número que eu falo "
              "é o número que você vê. Se divergir, é bug meu, pode cobrar.",
              "I read the same semantic layer that draws the charts on this "
              "screen and respect the same filters — so the number I tell you "
              "is the number you see. If they differ, it's my bug, hold me "
              "to it."),
            L(f"Dá para começar por: {exemplos}",
              f"You could start with: {exemplos}"),
        ]
    return [
        _escolher(v.saudacao, texto, dominio=dominio),
        v.convite,
        L(f"Se quiser um ponto de partida: {exemplos}",
          f"If you want a starting point: {exemplos}"),
    ]


def nao_entendi(dom: Dominio, texto: str) -> list[str]:
    """
    O que dizer quando não deu para entender.

    Errar em silêncio é pior do que não responder: se eu chutar uma métrica e
    devolver um número, a pessoa leva esse número para a reunião. Então aqui o
    agente admite, mostra o que ele sabe fazer e devolve a bola -- sem soar
    como mensagem de erro.
    """
    metricas = ", ".join(x.rotulo.lower() for x in
                         list(dom.metricas.values())[:6])
    dims = ", ".join(x.rotulo.lower() for x in
                     list(dom.dimensoes.values())[:5])
    exemplos = "\n".join(f"- *{p}*" for p in dom.perguntas_exemplo[:4])
    return [
        voz(dom).admissao,
        L(f"Neste painel eu sei falar de {metricas}, quebrando por {dims}. "
          "Também explico como o produto funciona por dentro, se a dúvida for "
          "essa: como o alerta nasce, o que é z robusto, por que a cascata "
          "tem resíduo.",
          f"On this dashboard I can talk about {metricas}, split by {dims}. "
          "I also explain how the product works inside, if that's the "
          "question: how an alert is born, what a robust z is, why the "
          "waterfall has a residual."),
        L("Se quiser, tente por um destes caminhos:",
          "If you like, try one of these:"),
        exemplos,
    ]

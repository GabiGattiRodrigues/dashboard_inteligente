"""
Roda a avaliação dos agentes e guarda o resultado em data/avaliacao.json.

    python scripts/avaliar_agentes.py             # sem LLM, de graça
    python scripts/avaliar_agentes.py --llm       # usa a sua OPENAI_API_KEY
    python scripts/avaliar_agentes.py --rodada inicial

A rodada "inicial" é a primeira, antes de qualquer correção. Só se grava uma
vez: sobrescrevê-la apagaria a única medida limpa do conjunto.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vulcano import avaliacao as av  # noqa: E402
from vulcano.dados import conectar  # noqa: E402
from vulcano.dominios import listar  # noqa: E402

a = argparse.ArgumentParser()
a.add_argument("--llm", action="store_true")
a.add_argument("--rodada", default=None)
a = a.parse_args()
rodada = a.rodada or ("llm" if a.llm else "atual")

salvo = av.ler_salvo()
if rodada == "inicial" and "inicial" in salvo:
    sys.exit("A rodada inicial já existe e não é sobrescrita.")
saida, ok, n = {}, 0, 0
for dom in listar():
    linhas = av.avaliar(conectar(dom), dom, usar_llm=a.llm)
    saida[dom.chave] = linhas
    x, y = av.placar(linhas)
    ok, n = ok + x, n + y
    print(f"{dom.agente_nome:8} {x}/{y}")
    for r in linhas:
        if r["erro"]:
            print(f"    x {r['pergunta']}  -> {r['erro']} "
                  f"({r['entendeu']}, {r['metrica']}) "
                  f"agente={r['agente']} painel={r['painel']}")
print(f"\nTotal: {ok}/{n} ({ok / n:.0%})")
salvo[rodada] = saida
av.ARQUIVO.write_text(json.dumps(salvo, ensure_ascii=False, indent=1),
                      encoding="utf-8")

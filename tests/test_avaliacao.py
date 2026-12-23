"""A prova dos agentes não pode piorar em silêncio, nem se corrigir sozinha."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vulcano import avaliacao as av
from vulcano.dados import conectar
from vulcano.dominios import listar

DOMS = {d.chave: d for d in listar()}


@pytest.mark.parametrize("chave", list(DOMS))
def test_resultado_salvo_e_o_de_agora(chave):
    """O número que a tela mostra é o que o código de hoje produz."""
    dom = DOMS[chave]
    agora = av.avaliar(conectar(dom), dom)
    salvo = av.ler_salvo()["atual"][chave]
    assert [(x["pergunta"], x["erro"]) for x in agora] == \
           [(x["pergunta"], x["erro"]) for x in salvo]
    # Trazer número errado é pior do que dizer "não entendi".
    assert not [x for x in agora if x["erro"] in ("numero", "referencia",
                                                  "respondeu")]


def test_o_corretor_reprova_resposta_errada():
    """Um corretor que aprova tudo daria nota cheia e não valeria nada."""
    dom = DOMS["cx"]
    con = conectar(dom)
    C = av.Caso
    ruins = [
        (C("Qual o CSAT?", "numero", ("total",), "sla"), "metrica"),
        (C("Qual o CSAT?", "numero", ("total",), "csat", None, "0.5"),
         "referencia"),
        (C("Qual o CSAT?", "recusa", tuple(av.SEM_NUMERO)), "respondeu"),
        (C("Qual motivo tem o pior CSAT?", "ranking", ("ranking",), "csat",
           "motivo", "", "melhor"), "ordem"),
    ]
    for caso, erro in ruins:
        assert av.corrigir(con, dom, caso)["erro"] == erro


def test_perguntas_novas_nao_repetem_as_antigas():
    for k in av.CASOS:
        a = {c.pergunta for c in av.CASOS[k]}
        assert not a & {c.pergunta for c in av.CASOS_NOVOS[k]}

"""CX (Boris): cada teste é uma frase que a tela afirma."""

import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from vulcano.agente import Contexto, perguntar
from vulcano.cx import agente as cx
from vulcano.dados import Filtros, agregar, conectar, periodo_disponivel
from vulcano.dominios import obter
from vulcano.periodos import montar_preset

DOM = obter("cx")
CON = conectar(DOM)
FIM = date(2026, 8, 31)
COMP = montar_preset("mes_fechado", FIM)


@pytest.mark.parametrize("f", [
    {}, {"motivo": ["Reembolso"]}, {"canal": ["Chat"]},
    {"regiao": ["Nordeste", "Sul"]}, {"tipo_cliente": ["Recorrente"]}])
def test_efeitos_somam_a_diferenca(f):
    filtros = Filtros(f)
    r = cx.onde_subiu(CON, DOM, COMP, filtros)
    assert r["ef_pedidos"] + r["ef_problema"] == pytest.approx(r["delta"])
    for lado, j in (("antes", COMP.anterior), ("agora", COMP.atual)):
        painel = agregar(CON, DOM, ["contatos"], j.inicio, j.fim,
                         filtros=filtros).iloc[0]["contatos"]
        assert r[lado] == painel


def test_acha_o_problema_plantado():
    k = cx.onde_subiu(CON, DOM, COMP)["celulas"].iloc[0]
    assert (k["motivo"], k["regiao"]) == ("Onde está meu pedido", "Nordeste")


def test_rapido_nao_e_resolvido_so_no_chat():
    t = cx.rapido_resolve(CON, DOM, date(2026, 8, 1), FIM)["canais"]
    t = t.set_index("canal")
    assert t.loc["Chat", "d_tempo"] < -.5 and t.loc["Chat", "d_resolvido"] < -.1
    assert t.drop("Chat")["d_tempo"].abs().max() < .15


def test_sem_ano_anterior_nao_inventa():
    r = cx.rapido_resolve(CON, DOM, date(2025, 6, 1), date(2025, 6, 30))
    assert r["canais"].empty and cx.ler_rapido(r)


def test_contato_recente_fica_vazio():
    _, dmax = periodo_disponivel(CON)
    v = agregar(CON, DOM, ["resolvido"], dmax - timedelta(days=6), dmax)
    assert v["resolvido"].isna().all()


def test_taxa_de_contato_nao_abre_por_motivo():
    assert not DOM.dim_vale("taxa_contato", "motivo")


@pytest.mark.parametrize("q,i", [
    ("onde subiu o contato?", "onde_subiu"),
    ("o robô está resolvendo?", "rapido_resolve"),
    ("where did contacts go up?", "onde_subiu"),
    ("quantos contatos tivemos?", "total")])
def test_rotas(q, i):
    ctx = Contexto(dominio=DOM, inicio=date(2026, 8, 1), fim=FIM,
                   filtros=Filtros(), preset_comparacao="mes_fechado")
    assert perguntar(CON, q, ctx, usar_llm=False).plano["intencao"] == i

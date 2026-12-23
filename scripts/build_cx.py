"""
Gera data/fato_cx.parquet -- atendimento SIMULADO de um e-commerce fictício.

Não há base pública de atendimento com pedido, canal, motivo, tempo e CSAT na
mesma linha do tempo. A empresa é inventada e a estrutura é declarada aqui:

1. **Black Friday (nov-dez/2025)**: pedido sobe, fila enche, resposta demora.
2. **Robô no chat (desde 02/03/2026)**: a primeira resposta despenca, e a
   resolução e o CSAT do chat também. Rápido não é o mesmo que resolvido.
3. **Entrega no Nordeste (desde 03/08/2026)**: "onde está meu pedido?" dispara
   só lá. O total sobe pouco; a célula motivo x região sobe muito.

Dois tipos de linha, como em Marketing: `pedidos` (um agregado por dia, região
e tipo de cliente) e `contato` (uma linha por atendimento). Taxa de contato é
a única conta que junta os dois.

Rodar:  python scripts/build_cx.py
"""

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

RNG = np.random.default_rng(20261223)
SAIDA = Path(__file__).resolve().parents[1] / "data" / "fato_cx.parquet"
INI, FIM = date(2025, 3, 1), date(2026, 8, 31)
JANELA_RECONTATO = 7

REGIOES = {"Sudeste": .52, "Sul": .16, "Nordeste": .18, "Centro-Oeste": .08,
           "Norte": .06}
TIPOS = {"Primeira compra": .38, "Recorrente": .62}
MOTIVOS = ["Onde está meu pedido", "Troca e devolução", "Reembolso",
           "Pagamento", "Produto com defeito", "Cadastro e acesso",
           "Dúvida de produto"]
#            taxa por pedido, resolução, satisfação, minutos de atendimento
BASE = np.array([
    [.036, .74, .70, 7.5], [.018, .68, .72, 12.0], [.013, .60, .60, 13.5],
    [.012, .80, .76, 8.0], [.010, .62, .58, 14.0], [.008, .88, .84, 5.5],
    [.010, .90, .88, 6.0]])
CANAIS = ["Chat", "WhatsApp", "E-mail", "Telefone"]
P_CANAL = np.array([.38, .27, .16, .19])
RESP = np.array([9., 22., 410., 5.])       # mediana, em minutos
META = np.array([15., 45., 720., 8.])      # SLA de primeira resposta
AJ_FCR = np.array([.00, .01, -.06, .05])
DIAS = pd.date_range(INI, FIM, freq="D")


def main() -> None:
    pedidos, contatos = [], []
    for d in DIAS:
        crescimento = 1 + .10 * (d - DIAS[0]).days / 365
        semana = [1.08, 1.06, 1.03, 1.02, 1.05, .90, .86][d.dayofweek]
        bf = pd.Timestamp(2025, 11, 24) <= d <= pd.Timestamp(2025, 12, 14)
        robo = d >= pd.Timestamp(2026, 3, 2)
        ne = d >= pd.Timestamp(2026, 8, 3)
        base = 2500 * crescimento * semana * (1.65 if bf else 1)
        for reg, pr in REGIOES.items():
            for tipo, pt in TIPOS.items():
                n = int(RNG.poisson(base * pr * pt))
                pedidos.append((d, reg, tipo, n))
                taxa = BASE[:, 0] * (1.22 if tipo == "Primeira compra" else .87)
                taxa = taxa * (1.12 if reg in ("Norte", "Nordeste") else .97)
                if bf:
                    taxa = taxa * np.array([1.5, 1.05, 1.1, 1.3, 1, 1, 1.2])
                if ne and reg == "Nordeste":
                    taxa = taxa * np.array([2.4, 1, 1.15, 1, 1, 1, 1])
                for i, k in enumerate(RNG.poisson(n * taxa)):
                    if k:
                        contatos.append(pd.DataFrame({
                            "data": d, "regiao": reg, "tipo_cliente": tipo,
                            "mi": i, "bf": bf, "robo": robo,
                            "ne": ne and reg == "Nordeste" and i == 0,
                        }, index=range(k)))
    c = pd.concat(contatos, ignore_index=True)
    n = len(c)
    mi = c["mi"].to_numpy()
    canal = RNG.choice(4, n, p=P_CANAL)
    # O chat com robô puxa um pouco de volume dos outros canais.
    migra = c["robo"].to_numpy() & (canal != 0) & (RNG.random(n) < .10)
    canal[migra] = 0
    no_robo = c["robo"].to_numpy() & (canal == 0)
    bf, ne = c["bf"].to_numpy(), c["ne"].to_numpy()

    resp = RESP[canal] * RNG.lognormal(0, .55, n) * np.where(bf, 1.9, 1)
    resp = np.where(no_robo, 1.2 * RNG.lognormal(0, .4, n), resp)
    fcr = BASE[mi, 1] + AJ_FCR[canal] - .17 * no_robo - .06 * bf - .16 * ne
    resolvido = RNG.random(n) < np.clip(fcr, .05, .98)
    tma = BASE[mi, 3] * RNG.lognormal(0, .45, n) * np.where(no_robo, .9, 1)
    transf = RNG.random(n) < (.10 + .16 * no_robo + .04 * (mi == 2))
    p_csat = (BASE[mi, 2] + .13 * resolvido - .24 * ~resolvido - .05 * no_robo
              - .05 * bf - .05 * transf)
    respondeu = RNG.random(n) < .31
    satisfeito = respondeu & (RNG.random(n) < np.clip(p_csat, .03, .97))

    c["canal"] = np.array(CANAIS)[canal]
    c["motivo"] = np.array(MOTIVOS)[mi]
    c["turno"] = RNG.choice(["Manhã", "Tarde", "Noite"], n, p=[.38, .42, .20])
    c["contato"] = 1
    c["min_resposta"] = resp.round(2)
    c["min_atendimento"] = tma.round(2)
    c["no_sla"] = (resp <= META[canal]).astype(int)
    c["transferido"] = transf.astype(int)
    c["respondeu_csat"] = respondeu.astype(int)
    c["satisfeito"] = satisfeito.astype(int)
    # Resolvido = não voltou em 7 dias. Quem falou ontem ainda não teve tempo
    # de voltar: fica vazio, nunca "resolvido".
    corte = pd.Timestamp(FIM) - pd.Timedelta(days=JANELA_RECONTATO)
    c["resolvido_7d"] = np.where(c["data"] <= corte, resolvido.astype(float),
                                 np.nan)

    p = pd.DataFrame(pedidos, columns=["data", "regiao", "tipo_cliente",
                                       "pedidos"])
    fato = pd.concat([p, c.drop(columns=["mi", "bf", "robo", "ne"])],
                     ignore_index=True)
    fato["data"] = fato["data"].dt.date
    for col in ("pedidos", "contato", "no_sla", "transferido",
                "respondeu_csat", "satisfeito", "resolvido_7d"):
        fato[col] = fato[col].astype("Int32")
    fato.sort_values("data", kind="stable").to_parquet(
        SAIDA, index=False, compression="zstd")
    print(f"{SAIDA.name}: {n:,} contatos, {p['pedidos'].sum():,} pedidos, "
          f"{SAIDA.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()

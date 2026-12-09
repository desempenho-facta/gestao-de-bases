"""Cálculo do status atual de cada cliente e dos indicadores de trabalho."""
from __future__ import annotations

import io

import pandas as pd

from .repo import NAO_TRABALHADO, agora

# Grupo de status para cliente que só pode ser trabalhado no mês seguinte (ex.: APTO PARA REFIN FIM DO MÊS).
# Registrar esse status não conta como trabalho: não soma tentativa nem torna o cliente "trabalhado".
PROXIMO_MES = "PRÓXIMO MÊS"


def mapa_status(status: pd.DataFrame) -> pd.DataFrame:
    s = status.copy()
    for c in ["conta_contato", "convertido", "final", "exige_retorno"]:
        s[c] = s[c].str.upper().eq("S")
    s["ordem"] = pd.to_numeric(s["ordem"], errors="coerce")
    return s.set_index("status")


def estado_atual(clientes: pd.DataFrame, tratativas: pd.DataFrame, status: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por cliente, com o último status e contagens de tentativas."""
    st_map = mapa_status(status)
    base = clientes.copy()
    t = tratativas[tratativas["id_cliente"].isin(base["id_cliente"])].sort_values("data_hora", kind="stable")

    if t.empty:
        base["tentativas"] = 0
        base["primeira_tratativa"] = ""
        base["ultima_tratativa"] = ""
        base["status_atual"] = NAO_TRABALHADO
        base["observacao"] = ""
        base["data_retorno"] = ""
        base["consultor"] = ""
        base["teve_contato"] = False
    else:
        # tentativas e 1ª tratativa só com registros de trabalho (sem o grupo PRÓXIMO MÊS)
        trab = t[t["status"].map(st_map["grupo"]).ne(PROXIMO_MES)]
        agg = t.groupby("id_cliente").agg(ultima_tratativa=("data_hora", "max")).join(
            trab.groupby("id_cliente").agg(tentativas=("id_evento", "size"),
                                           primeira_tratativa=("data_hora", "min")))
        ult =t.drop_duplicates("id_cliente", keep="last").set_index("id_cliente")[
            ["status", "observacao", "data_retorno", "consultor"]
        ].rename(columns={"status": "status_atual"})
        contato = t["status"].map(st_map["conta_contato"]).fillna(False).astype(bool)
        teve = t[contato].groupby("id_cliente").size().gt(0).rename("teve_contato")
        base = base.join(agg, on="id_cliente").join(ult, on="id_cliente").join(teve, on="id_cliente")
        base["tentativas"] = base["tentativas"].fillna(0).astype(int)
        base["status_atual"] = base["status_atual"].fillna(NAO_TRABALHADO)
        base["teve_contato"] = base["teve_contato"].fillna(False).astype(bool)
        base = base.fillna("")

    base["grupo"] = base["status_atual"].map(st_map["grupo"]).fillna("PENDENTE")
    base["convertido"] = base["status_atual"].map(st_map["convertido"]).fillna(False).astype(bool)
    base["final"] = base["status_atual"].map(st_map["final"]).fillna(False).astype(bool)
    exige = base["status_atual"].map(st_map["exige_retorno"]).fillna(False).astype(bool)
    hoje = agora().strftime("%Y-%m-%d")
    base["retorno_hoje"] = exige & base["data_retorno"].eq(hoje)
    base["retorno_vencido"] = exige & base["data_retorno"].ne("") & (base["data_retorno"] < hoje)
    base["trabalhado"] = base["tentativas"] > 0
    return base


def indicadores(estado: pd.DataFrame, tratativas: pd.DataFrame, por: list[str] | None = None) -> pd.DataFrame:
    """Indicadores agregados. por=None devolve uma linha só (total)."""
    hoje = agora().strftime("%Y-%m-%d")
    e = estado.copy()
    e["_k"] = 1
    chave = por or ["_k"]

    t = tratativas[tratativas["id_cliente"].isin(e["id_cliente"])].copy()
    t = t.drop(columns=[c for c in chave if c in t.columns]).merge(
        e[["id_cliente"] + [c for c in chave if c != "_k"]].assign(_k=1), on="id_cliente", how="left"
    )
    t["hoje"] = t["data_hora"].str[:10].eq(hoje)

    g = e.groupby(chave).agg(
        clientes=("id_cliente", "size"),
        trabalhados=("trabalhado", "sum"),
        tentativas=("tentativas", "sum"),
        com_contato=("teve_contato", "sum"),
        finalizados=("final", "sum"),
        convertidos=("convertido", "sum"),
        retornos_vencidos=("retorno_vencido", "sum"),
    )
    if t.empty:
        g["registros_hoje"] = 0
        g["ultima_atividade"] = ""
    else:
        gt = t.groupby(chave).agg(registros_hoje=("hoje", "sum"), ultima_atividade=("data_hora", "max"))
        g = g.join(gt)
        g["registros_hoje"] = g["registros_hoje"].fillna(0).astype(int)
        g["ultima_atividade"] = g["ultima_atividade"].fillna("")

    g["pct_trabalhado"] = g["trabalhados"] / g["clientes"]
    g["pct_contato"] = (g["com_contato"] / g["trabalhados"]).where(g["trabalhados"] > 0, 0.0)
    g["pct_convertido"] = g["convertidos"] / g["clientes"]
    g["tent_por_cliente"] = (g["tentativas"] / g["trabalhados"]).where(g["trabalhados"] > 0, 0.0)
    ult = pd.to_datetime(g["ultima_atividade"], errors="coerce")
    g["dias_sem_atividade"] = (pd.Timestamp(agora().date()) - ult.dt.normalize()).dt.days
    g = g.reset_index()
    if por is None:
        g = g.drop(columns="_k")
    ordem = (por or []) + [
        "clientes", "trabalhados", "pct_trabalhado", "tentativas", "tent_por_cliente", "com_contato",
        "pct_contato", "finalizados", "convertidos", "pct_convertido", "retornos_vencidos",
        "registros_hoje", "ultima_atividade", "dias_sem_atividade",
    ]
    return g[ordem]


def indicadores_estrategicos(estado: pd.DataFrame, tratativas: pd.DataFrame, campanhas: pd.DataFrame,
                             por: list[str], dias_parada: int = 3) -> pd.DataFrame:
    """indicadores() + visão de gestão: lojas, lojas paradas, carteira em aberto, perdas e
    dias entre a carga da base e a 1ª tratativa."""
    g = indicadores(estado, tratativas, por)
    e = estado.copy()
    e["em_aberto"] = e["grupo"].isin(["AGENDADO", "EM ANDAMENTO"])
    e["perdido"] = e["grupo"].eq("PERDIDO")
    carga = pd.to_datetime(e["id_campanha"].map(campanhas.set_index("id_campanha")["data_carga"]).str[:10],
                           errors="coerce")
    primeira = pd.to_datetime(e["primeira_tratativa"].astype(str).str[:10], errors="coerce")
    e["dias_1a"] = (primeira - carga).dt.days.clip(lower=0)
    extra = e.groupby(por).agg(lojas=("loja_cod", "nunique"), em_aberto=("em_aberto", "sum"),
                               perdidos=("perdido", "sum"), dias_1a_tratativa=("dias_1a", "mean"))
    if "loja_cod" in por:
        extra = extra.drop(columns="lojas")
    else:
        lojas = indicadores(estado, tratativas, por + ["loja_cod"])
        lojas["parada"] = lojas["dias_sem_atividade"].isna() | (lojas["dias_sem_atividade"] >= dias_parada)
        extra = extra.join(lojas.groupby(por)["parada"].sum().rename("lojas_paradas"))
    g = g.merge(extra.reset_index(), on=por, how="left")
    g["pct_perdido"] = (g["perdidos"] / g["trabalhados"]).where(g["trabalhados"] > 0, 0.0)
    g["conv_sobre_contato"] = (g["convertidos"] / g["com_contato"]).where(g["com_contato"] > 0, 0.0)
    return g


def evolucao_semanal(estado: pd.DataFrame, tratativas: pd.DataFrame, status: pd.DataFrame) -> pd.DataFrame:
    """Por semana: registros, clientes tocados pela 1ª vez e vendas registradas."""
    t = tratativas[tratativas["id_cliente"].isin(estado["id_cliente"])]
    if t.empty:
        return pd.DataFrame(columns=["registros", "clientes_novos", "vendas"])
    conv = mapa_status(status)["convertido"]

    def semana(s: pd.Series) -> pd.Series:
        d = pd.to_datetime(s.astype(str).str[:10], errors="coerce")
        return (d - pd.to_timedelta(d.dt.weekday, unit="D")).dt.normalize()

    t = t.assign(semana=semana(t["data_hora"]), venda=t["status"].map(conv).fillna(False).astype(bool))
    g = t.groupby("semana").agg(registros=("id_evento", "size"), vendas=("venda", "sum"))
    novos = estado.loc[estado["trabalhado"], "primeira_tratativa"]
    g = g.join(semana(novos).value_counts().rename("clientes_novos")).fillna(0).astype(int)
    g.index.name = "semana"
    return g[["registros", "clientes_novos", "vendas"]]


def atividade_diaria(tratativas: pd.DataFrame, ids: pd.Series, dias: int = 30) -> pd.DataFrame:
    t = tratativas[tratativas["id_cliente"].isin(ids)]
    if t.empty:
        return pd.DataFrame(columns=["dia", "registros", "clientes"])
    t = t.assign(dia=pd.to_datetime(t["data_hora"].str[:10]))
    inicio = pd.Timestamp(agora().date()) - pd.Timedelta(days=dias - 1)
    t = t[t["dia"] >= inicio]
    g = t.groupby("dia").agg(registros=("id_evento", "size"), clientes=("id_cliente", "nunique"))
    return g.reindex(pd.date_range(inicio, pd.Timestamp(agora().date())), fill_value=0).rename_axis("dia")


def ultima_observacao(tratativas: pd.DataFrame, ids: pd.Series) -> pd.Series:
    """Última observação NÃO vazia de cada cliente (índice = id_cliente)."""
    t = tratativas[tratativas["id_cliente"].isin(ids) & (tratativas["observacao"].str.strip() != "")]
    if t.empty:
        return pd.Series(dtype=str)
    return t.sort_values("data_hora", kind="stable").drop_duplicates("id_cliente", keep="last") \
            .set_index("id_cliente")["observacao"]


def expandir_extras(df: pd.DataFrame, reservados=()) -> pd.DataFrame:
    """Abre a coluna 'extras' (JSON das colunas a mais da base) em uma coluna para cada campo,
    na ordem em que aparecem. Nome que já existe em `reservados` ganha o sufixo ' (base)'."""
    import json

    def _ler(txt):
        if not txt:
            return {}
        try:
            v = json.loads(txt)
            return v if isinstance(v, dict) else {}
        except Exception:
            return {}

    if "extras" not in df.columns or df.empty:
        return pd.DataFrame(index=df.index)
    ex = pd.DataFrame(df["extras"].map(_ler).tolist(), index=df.index).fillna("").astype(str)
    ex.columns = [f"{c} (base)" if c in set(reservados) else str(c) for c in ex.columns]
    return ex


def para_excel(abas: dict[str, pd.DataFrame]) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        for nome, df in abas.items():
            df.to_excel(w, sheet_name=nome[:31], index=False)
    return buf.getvalue()

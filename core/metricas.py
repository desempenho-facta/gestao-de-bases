"""Cálculo do status atual de cada cliente e dos indicadores de trabalho."""
from __future__ import annotations

import io

import pandas as pd

from .repo import NAO_TRABALHADO, agora

# Grupo de status para cliente que só pode ser trabalhado no mês seguinte (ex.: APTO PARA REFIN FIM DO MÊS).
# Registrar esse status não conta como trabalho: não soma tentativa nem torna o cliente "trabalhado".
PROXIMO_MES = "PRÓXIMO MÊS"

# Cliente transferido em que a loja nova ainda não registrou nada: volta para a fila de trabalho dela.
RECEBIDO = "RECEBIDO (A TRABALHAR)"
MAX_TRANSFERENCIAS = 2  # por cliente, em cada base
LOJA_COLS = ["loja_cod", "loja_nome", "coordenador", "regional"]


def mapa_status(status: pd.DataFrame) -> pd.DataFrame:
    s = status.copy()
    for c in ["conta_contato", "convertido", "final", "exige_retorno"]:
        s[c] = s[c].str.upper().eq("S")
    s["ordem"] = pd.to_numeric(s["ordem"], errors="coerce")
    return s.set_index("status")


def transferencias_ativas(transf: pd.DataFrame) -> pd.DataFrame:
    """Transferências que valem (sem as desfeitas), da mais antiga para a mais nova."""
    if transf.empty:
        return transf
    desfeitas = set(transf.loc[transf["desfaz"] != "", "desfaz"])
    return transf[(transf["desfaz"] == "") & ~transf["id_transf"].isin(desfeitas)] \
        .sort_values("data_hora", kind="stable")


def passagens(clientes: pd.DataFrame, transf: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por PASSAGEM (cliente × loja × período). Cliente nunca transferido tem uma só.
    Cada passagem guarda o trabalho da loja que estava com o cliente, então dá para medir antes e depois.
    n = 0 é a loja da carga; `atual` marca onde o cliente está agora."""
    vazio = {"inicio": "", "id_transf": "", "id_lote": "", "motivo": "", "status_saida": "", "recebido_cod": "",
             "recebido_nome": "", "transferido_por": ""}
    base = clientes.assign(n=0, **vazio)
    t = transferencias_ativas(transf)
    t = t[t["id_cliente"].isin(base["id_cliente"])]
    if not t.empty:
        t = t.assign(n=t.groupby("id_cliente").cumcount() + 1).rename(columns={
            "data_hora": "inicio", "destino_cod": "loja_cod", "destino_nome": "loja_nome",
            "destino_coord": "coordenador", "destino_regional": "regional", "origem_cod": "recebido_cod",
            "origem_nome": "recebido_nome", "usuario": "transferido_por"})
        chegou = t[["id_cliente", "n", "loja_cod", "loja_nome", "coordenador", "regional"] + list(vazio)]
        fixo = clientes.drop(columns=["loja_cod", "loja_nome", "coordenador", "regional"])
        base = pd.concat([base, chegou.merge(fixo, on="id_cliente")], ignore_index=True)
    base["_pk"] = base["id_cliente"] + "#" + base["n"].astype(str)
    base["fim"] = ""
    for c in LOJA_COLS:
        base["ant_" + c] = base["prox_" + c] = ""
    if not t.empty:
        m = base["id_cliente"].isin(t["id_cliente"])
        g = base[m].sort_values(["id_cliente", "n"]).groupby("id_cliente")
        base.loc[m, "fim"] = g["inicio"].shift(-1).fillna("")
        for c in LOJA_COLS:
            base.loc[m, "ant_" + c] = g[c].shift(1).fillna("")
            base.loc[m, "prox_" + c] = g[c].shift(-1).fillna("")
    base["atual"] = base["fim"].eq("")
    return base


def medir(pas: pd.DataFrame, tratativas: pd.DataFrame, status: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Coloca em cada passagem o status e o trabalho feito NELA. Devolve (passagens, registros);
    os registros ganham a passagem (_pk) e a loja que estava com o cliente."""
    st_map = mapa_status(status)
    base = pas.copy()
    t = tratativas[tratativas["id_cliente"].isin(base["id_cliente"])].sort_values("data_hora", kind="stable")
    t = t.drop(columns=LOJA_COLS, errors="ignore").merge(
        base[["id_cliente", "_pk", "inicio", "fim"] + LOJA_COLS], on="id_cliente", how="inner")
    t = t[(t["data_hora"] > t["inicio"]) & (t["fim"].eq("") | (t["data_hora"] <= t["fim"]))]
    # tentativas e 1ª tratativa só com registros de trabalho (sem o grupo PRÓXIMO MÊS)
    t["trabalho"] = t["status"].map(st_map["grupo"]).ne(PROXIMO_MES)
    t["contato"] = t["status"].map(st_map["conta_contato"]).fillna(False).astype(bool)

    trab = t[t["trabalho"]]
    g, gt, gc = t.groupby("_pk"), trab.groupby("_pk"), t[t["contato"]].groupby("_pk")
    ult = t.drop_duplicates("_pk", keep="last").set_index("_pk")
    k = base["_pk"]
    base["tentativas"] = k.map(gt.size()).fillna(0).astype(int)
    base["primeira_tratativa"] = k.map(gt["data_hora"].min()).fillna("")
    base["ultima_tratativa"] = k.map(g["data_hora"].max()).fillna("")
    base["teve_contato"] = k.map(gc.size()).fillna(0).astype(int) > 0
    for c in ["observacao", "data_retorno", "consultor"]:
        base[c] = k.map(ult[c]).fillna("")
    sem_registro = base["n"].gt(0).map({True: RECEBIDO, False: NAO_TRABALHADO})
    base["status_atual"] = k.map(ult["status"]).fillna(sem_registro)

    base["grupo"] = base["status_atual"].map(st_map["grupo"]).fillna("PENDENTE")
    base["convertido"] = base["status_atual"].map(st_map["convertido"]).fillna(False).astype(bool)
    base["final"] = base["status_atual"].map(st_map["final"]).fillna(False).astype(bool)
    exige = base["status_atual"].map(st_map["exige_retorno"]).fillna(False).astype(bool)
    hoje = agora().strftime("%Y-%m-%d")
    base["retorno_hoje"] = exige & base["data_retorno"].eq(hoje)
    base["retorno_vencido"] = exige & base["data_retorno"].ne("") & (base["data_retorno"] < hoje)
    base["trabalhado"] = base["tentativas"] > 0
    return base, t


def regra_transferir(status: pd.DataFrame) -> dict[str, str]:
    """{status: S, N ou V}. Vale o que está na Administração; em branco, a regra padrão:
    PRÓXIMO MÊS e venda não; com data de retorno só se venceu; tentativa e SEM INTERESSE sim; outros finais não."""
    regra = {}
    for s in mapa_status(status).itertuples():
        if getattr(s, "permite_transferir", "") in ("S", "N", "V"):
            regra[s.Index] = s.permite_transferir
        elif s.convertido or s.grupo == PROXIMO_MES:
            regra[s.Index] = "N"
        elif s.exige_retorno:
            regra[s.Index] = "V"
        else:
            regra[s.Index] = "N" if s.final and s.Index != "SEM INTERESSE" else "S"
    return regra


def motivo_bloqueio(est: pd.DataFrame, status: pd.DataFrame) -> pd.Series:
    """Por que cada cliente não pode ser transferido ("" = pode)."""
    regra = est["status_atual"].map(regra_transferir(status)).fillna("S")  # sem registro = pode
    m = pd.Series("", index=est.index, dtype=object)
    m[est["n"] >= MAX_TRANSFERENCIAS] = f"já transferido {MAX_TRANSFERENCIAS} vezes nesta base"
    em_dia = regra.eq("V") & ~est["retorno_vencido"] & est["data_retorno"].ne("")
    m[em_dia] = est["status_atual"][em_dia] + " com retorno em dia"
    m[regra.eq("N")] = est["status_atual"][regra.eq("N")]
    return m


def _mudou_de_grupo(p: pd.DataFrame, lado: str, chave: list[str]) -> pd.Series:
    """A passagem veio de (ant) ou foi para (prox) outro grupo da chave (loja, coordenação, regional)?"""
    tem = p["n"].gt(0) if lado == "ant" else ~p["atual"]
    difere = pd.Series(False, index=p.index)
    for c in chave:
        if c in ("loja_cod", "coordenador", "regional"):
            difere |= p[c] != p[f"{lado}_{c}"]
    return tem & difere


def indicadores(pas: pd.DataFrame, ev: pd.DataFrame, por: list[str] | None = None) -> pd.DataFrame:
    """Indicadores agregados. por=None devolve uma linha só (total).

    - Carteira (clientes, trabalhados, finalizados, retornos): onde o cliente está AGORA.
    - Trabalho (tentativas, contato, vendas): fica com quem fez, mesmo que o cliente tenha saído depois.
    - Por coordenação/regional/total o cliente conta uma vez só: trocar entre lojas do grupo não muda o %."""
    hoje = agora().strftime("%Y-%m-%d")
    chave = por or ["_k"]
    p = pas.assign(_k=1)
    p["recebido"] = _mudou_de_grupo(p, "ant", chave)
    p["cedido"] = _mudou_de_grupo(p, "prox", chave)
    p["cedido_sem"] = p["cedido"] & ~p["trabalhado"]
    for c in ["final", "retorno_vencido"]:
        p[c] = p[c] & p["atual"]
    # na loja, vale o trabalho da passagem atual; nos grupos maiores, o de qualquer loja do grupo
    p["trab_atual"] = p["trabalhado"] & p["atual"]
    cli = p.groupby(chave + ["id_cliente"], as_index=False).agg(
        atual=("atual", "any"), trabalhado=("trabalhado", "any"), trab_atual=("trab_atual", "any"),
        contato=("teve_contato", "any"), convertido=("convertido", "any"))
    if "loja_cod" not in chave:
        cli["trab_atual"] = cli["atual"] & cli["trabalhado"]
    g = cli.groupby(chave).agg(clientes=("atual", "sum"), trabalhados=("trab_atual", "sum"),
                               trab_todos=("trabalhado", "sum"), com_contato=("contato", "sum"),
                               convertidos=("convertido", "sum"))
    g = g.join(p.groupby(chave).agg(
        tentativas=("tentativas", "sum"), finalizados=("final", "sum"), retornos_vencidos=("retorno_vencido", "sum"),
        recebidos=("recebido", "sum"), cedidos=("cedido", "sum"), cedidos_sem_trabalho=("cedido_sem", "sum")))

    t = ev[["_pk", "data_hora"]].merge(p[["_pk"] + chave], on="_pk")
    t["hoje"] = t["data_hora"].str[:10].eq(hoje)
    g = g.join(t.groupby(chave).agg(registros_hoje=("hoje", "sum"), ultima_atividade=("data_hora", "max")))
    g["registros_hoje"] = g["registros_hoje"].fillna(0).astype(int)
    g["ultima_atividade"] = g["ultima_atividade"].astype(object).where(g["ultima_atividade"].notna(), "")

    g["pct_trabalhado"] = (g["trabalhados"] / g["clientes"]).where(g["clientes"] > 0, 0.0)
    g["pct_contato"] = (g["com_contato"] / g["trab_todos"]).where(g["trab_todos"] > 0, 0.0)
    g["pct_convertido"] = (g["convertidos"] / g["clientes"]).where(g["clientes"] > 0, 0.0)
    g["tent_por_cliente"] = (g["tentativas"] / g["trab_todos"]).where(g["trab_todos"] > 0, 0.0)
    ult = pd.to_datetime(g["ultima_atividade"], errors="coerce")
    g["dias_sem_atividade"] = (pd.Timestamp(agora().date()) - ult.dt.normalize()).dt.days
    g = g.reset_index()
    if por is None:
        g = g.drop(columns="_k")
    ordem = (por or []) + [
        "clientes", "trabalhados", "pct_trabalhado", "tentativas", "tent_por_cliente", "com_contato",
        "pct_contato", "finalizados", "convertidos", "pct_convertido", "retornos_vencidos",
        "recebidos", "cedidos", "cedidos_sem_trabalho",
        "registros_hoje", "ultima_atividade", "dias_sem_atividade",
    ]
    return g[ordem]


def inicio_passagem(pas: pd.DataFrame, campanhas: pd.DataFrame) -> pd.Series:
    """Desde quando a loja está com o cliente: a carga da base ou a transferência."""
    carga = pas["id_campanha"].map(campanhas.set_index("id_campanha")["data_carga"]).fillna("")
    return pas["inicio"].where(pas["n"] > 0, carga)


def indicadores_estrategicos(pas: pd.DataFrame, ev: pd.DataFrame, campanhas: pd.DataFrame,
                             por: list[str], dias_parada: int = 3) -> pd.DataFrame:
    """indicadores() + visão de gestão: lojas, lojas paradas, carteira em aberto, perdas e
    dias entre receber o cliente e a 1ª tratativa."""
    g = indicadores(pas, ev, por)
    e = pas.copy()
    e["em_aberto"] = e["grupo"].isin(["AGENDADO", "EM ANDAMENTO"]) & e["atual"]
    e["perdido"] = e["grupo"].eq("PERDIDO") & e["atual"]
    e["_ini"] = pd.to_datetime(inicio_passagem(e, campanhas).str[:10], errors="coerce")
    e["_pri"] = pd.to_datetime(e["primeira_tratativa"].astype(str).str[:10], errors="coerce")
    extra = e.groupby(por).agg(em_aberto=("em_aberto", "sum"), perdidos=("perdido", "sum"))
    d = e.groupby(por + ["id_cliente"]).agg(ini=("_ini", "min"), pri=("_pri", "min"))
    extra["dias_1a_tratativa"] = (d["pri"] - d["ini"]).dt.days.clip(lower=0).groupby(level=por).mean()
    if "loja_cod" not in por:
        lojas = indicadores(pas, ev, por + ["loja_cod"])
        lojas = lojas[lojas["clientes"] > 0]
        lojas["parada"] = lojas["dias_sem_atividade"].isna() | (lojas["dias_sem_atividade"] >= dias_parada)
        extra = extra.join(lojas.groupby(por).agg(lojas=("loja_cod", "nunique"), lojas_paradas=("parada", "sum")))
        extra[["lojas", "lojas_paradas"]] = extra[["lojas", "lojas_paradas"]].fillna(0).astype(int)
    g = g.merge(extra.reset_index(), on=por, how="left")
    g["pct_perdido"] = (g["perdidos"] / g["trabalhados"]).where(g["trabalhados"] > 0, 0.0)
    g["conv_sobre_contato"] = (g["convertidos"] / g["com_contato"]).where(g["com_contato"] > 0, 0.0)
    return g


def evolucao_semanal(pas: pd.DataFrame, ev: pd.DataFrame, status: pd.DataFrame) -> pd.DataFrame:
    """Por semana: registros, clientes tocados pela 1ª vez e vendas registradas."""
    t = ev[ev["_pk"].isin(pas["_pk"])]
    if t.empty:
        return pd.DataFrame(columns=["registros", "clientes_novos", "vendas"])
    conv = mapa_status(status)["convertido"]

    def semana(s: pd.Series) -> pd.Series:
        d = pd.to_datetime(s.astype(str).str[:10], errors="coerce")
        return (d - pd.to_timedelta(d.dt.weekday, unit="D")).dt.normalize()

    t = t.assign(semana=semana(t["data_hora"]), venda=t["status"].map(conv).fillna(False).astype(bool))
    g = t.groupby("semana").agg(registros=("id_evento", "size"), vendas=("venda", "sum"))
    novos = pas.loc[pas["trabalhado"]].groupby("id_cliente")["primeira_tratativa"].min()
    g = g.join(semana(novos).value_counts().rename("clientes_novos")).fillna(0).astype(int)
    g.index.name = "semana"
    return g[["registros", "clientes_novos", "vendas"]]


def atividade_diaria(ev: pd.DataFrame, dias: int = 30) -> pd.DataFrame:
    if ev.empty:
        return pd.DataFrame(columns=["dia", "registros", "clientes"])
    t = ev.assign(dia=pd.to_datetime(ev["data_hora"].str[:10]))
    inicio = pd.Timestamp(agora().date()) - pd.Timedelta(days=dias - 1)
    t = t[t["dia"] >= inicio]
    g = t.groupby("dia").agg(registros=("id_evento", "size"), clientes=("id_cliente", "nunique"))
    return g.reindex(pd.date_range(inicio, pd.Timestamp(agora().date())), fill_value=0).rename_axis("dia")


def antes_depois(pas: pd.DataFrame, ev: pd.DataFrame, campanhas: pd.DataFrame, status: pd.DataFrame,
                 prazo: int = 0) -> pd.DataFrame:
    """Uma linha por transferência: o trabalho da loja de origem (antes) e o da loja de destino (depois).
    prazo > 0: conta só os primeiros N dias de cada lado e só transferências em que os dois lados tiveram N dias."""
    conv = mapa_status(status)["convertido"]
    p = pas.copy()
    agora_ = pd.Timestamp(agora())
    p["ini"] = pd.to_datetime(inicio_passagem(p, campanhas), errors="coerce")
    p["ate"] = pd.to_datetime(p["fim"].replace("", None), errors="coerce").fillna(agora_)
    p["dias"] = (p["ate"] - p["ini"]).dt.total_seconds() / 86400
    e = ev.merge(p[["_pk", "ini"]], on="_pk")
    if prazo:
        e = e[pd.to_datetime(e["data_hora"]) <= e["ini"] + pd.Timedelta(days=prazo)]
    e["venda"] = e["status"].map(conv).fillna(False).astype(bool)
    trab = e[e["trabalho"]].groupby("_pk")["data_hora"]
    p["tent"] = p["_pk"].map(trab.size()).fillna(0).astype(int)
    p["trab"] = p["tent"] > 0
    p["cont"] = p["_pk"].map(e.groupby("_pk")["contato"].any()).fillna(False).astype(bool)
    p["venda"] = p["_pk"].map(e.drop_duplicates("_pk", keep="last").set_index("_pk")["venda"]).fillna(False).astype(bool)
    p["dias_1a"] = ((pd.to_datetime(p["_pk"].map(trab.min()), errors="coerce") - p["ini"])
                    .dt.total_seconds() / 86400).clip(lower=0)
    med = ["dias", "tent", "trab", "cont", "venda", "dias_1a"]
    dep = p[p["n"] > 0].copy()
    dep["_ant"] = dep["id_cliente"] + "#" + (dep["n"] - 1).astype(str)
    r = dep.rename(columns={c: f"{c}_dep" for c in med}).merge(
        p[["_pk"] + med].rename(columns={c: f"{c}_ant" for c in med} | {"_pk": "_ant"}), on="_ant")
    if prazo:
        r = r[(r["dias_ant"] >= prazo) & (r["dias_dep"] >= prazo)]
    return r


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

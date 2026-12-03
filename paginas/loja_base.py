"""Página da loja: lista de clientes e registro das tratativas."""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from core.comum import cabecalho, escolher_campanha, escopo_clientes, repo, usuario
from core.metricas import estado_atual
from core.repo import NAO_TRABALHADO, extras_para_dict

FILAS = {
    "Todos": lambda e: e,
    "Não trabalhados": lambda e: e[~e["trabalhado"]],
    "Retornos de hoje e vencidos": lambda e: e[e["retorno_hoje"] | e["retorno_vencido"]],
    "Em andamento": lambda e: e[e["trabalhado"] & ~e["final"]],
    "Finalizados": lambda e: e[e["final"]],
}


def campo_consultor(r, loja_cod: str) -> str:
    """Código do consultor: sugere os da loja (código – nome), mas aceita código novo digitado.
    Devolve o código só com números, ou "" se vazio/inválido."""
    cad = r.tabela("consultores")
    nomes = r.nomes_consultores()
    da_loja = cad[cad["loja_cod"] == loja_cod].sort_values("nome")["codigo"].tolist()
    with st.sidebar:
        cod = st.selectbox(
            "Código do consultor", da_loja, index=None, key="consultor",
            accept_new_options=True, placeholder="Digite ou escolha o código",
            format_func=lambda c: f"{c} – {nomes[c]}" if c in nomes else str(c),
            help="Fica gravado em cada tratativa. Se o código não aparecer na lista "
                 "(consultor novo), digite e confirme com Enter.",
        )
        cod = (cod or "").strip()
        if not cod:
            return ""
        if not cod.isdigit():
            st.error("O código do consultor tem só números.")
            return ""
        if cod in nomes:
            st.success(f"**{nomes[cod]}**", icon="👤")
        else:
            st.warning("Código fora do cadastro da loja. Confira se digitou certo "
                       "(consultor novo pode levar até 5 dias para aparecer).", icon="⚠️")
    return cod


def pagina():
    r = repo()
    u = usuario()
    cabecalho("Minha base")

    cli = escopo_clientes(r.tabela("clientes"), u)
    id_camp = escolher_campanha(r, cli, "camp_loja")
    if not id_camp:
        return
    cli = cli[cli["id_campanha"] == id_camp]

    consultor = campo_consultor(r, cli["loja_cod"].iat[0] if not cli.empty else u.get("escopo", ""))

    status = r.tabela("status")
    ativos = status[status["ativo"] == "S"].assign(o=lambda d: pd.to_numeric(d["ordem"], errors="coerce"))
    ativos = ativos.sort_values("o")
    exige = set(ativos.loc[ativos["exige_retorno"] == "S", "status"])
    est = estado_atual(cli, r.tabela("tratativas"), status)

    c = st.columns(4)
    c[0].metric("Clientes", len(est))
    c[1].metric("Não trabalhados", int((~est["trabalhado"]).sum()))
    c[2].metric("Retornos para hoje", int(est["retorno_hoje"].sum()))
    c[3].metric("Retornos vencidos", int(est["retorno_vencido"].sum()))

    f1, f2 = st.columns([2, 1])
    fila = f1.segmented_control("Mostrar", list(FILAS), default="Todos", key="fila_loja") or "Todos"
    busca = f2.text_input("Buscar", placeholder="nome, CPF ou telefone", key="busca_loja")

    vis = FILAS[fila](est)
    if busca:
        b = busca.strip().upper()
        txt = (vis["nome"] + " " + vis["documento"] + " " + vis["telefone1"] + " " + vis["telefone2"]
               + " " + vis["telefone3"]).str.upper()
        vis = vis[txt.str.contains(b, regex=False)]
    vis = vis.assign(
        _p=(~vis["retorno_vencido"]).astype(int) * 2 + (~vis["retorno_hoje"]).astype(int)
    ).sort_values(["_p", "tentativas", "ultima_tratativa"])

    st.caption(f"{len(vis)} clientes nesta lista. Escolha o **Novo status** nas linhas que você tratou "
               "e clique em **Salvar tratativas**. Cada registro conta como uma tentativa.")

    tabela = pd.DataFrame({
        "id_cliente": vis["id_cliente"],
        "nome": vis["nome"],
        "documento": vis["documento"],
        "telefone1": vis["telefone1"],
        "telefone2": vis["telefone2"],
        "telefone3": vis["telefone3"],
        "status_atual": vis["status_atual"],
        "tentativas": vis["tentativas"],
        "ultima": vis["ultima_tratativa"].str[:16],
        "retorno_atual": vis["data_retorno"],
        "novo_status": "",  # vazio (e não None) para a célula não mostrar "None"
        "obs": "",
        "retorno": pd.NaT,
    }).reset_index(drop=True)
    tabela["novo_status"] = tabela["novo_status"].astype("object")
    tabela["retorno"] = pd.to_datetime(tabela["retorno"])
    for col in ["telefone2", "telefone3"]:
        if (tabela[col] == "").all():
            tabela = tabela.drop(columns=col)

    versao = st.session_state.setdefault("versao_editor", 0)
    with st.form("form_tratativas", border=False):
        editado = st.data_editor(
            tabela,
            key=f"ed_{id_camp}_{fila}_{versao}",
            hide_index=True,
            width="stretch",
            height=min(38 + 35 * len(tabela), 560),
            column_order=[c for c in ["nome", "telefone1", "telefone2", "telefone3", "status_atual", "novo_status",
                                      "obs", "retorno", "tentativas", "ultima", "retorno_atual",
                                      "documento"] if c in tabela.columns],
            disabled=[c for c in tabela.columns if c not in ("novo_status", "obs", "retorno")],
            column_config={
                "nome": st.column_config.TextColumn("Cliente", width="medium"),
                "documento": "CPF",
                "telefone1": "Telefone 1",
                "telefone2": "Telefone 2",
                "telefone3": "Telefone 3",
                "status_atual": st.column_config.TextColumn("Status atual", width="medium",
                                                            help="Último status salvo para o cliente."),
                "tentativas": st.column_config.NumberColumn("Tent.", width="small"),
                "ultima": "Última tratativa",
                "retorno_atual": "Retorno marcado",
                "novo_status": st.column_config.SelectboxColumn(
                    "Novo status", options=ativos["status"].tolist(), width="medium",
                    help="Escolha o status desta tentativa. Depois de salvar, ele aparece em Status atual "
                         "e esta coluna volta a ficar vazia para o próximo registro."),
                "obs": st.column_config.TextColumn("Observação", width="medium", max_chars=300),
                "retorno": st.column_config.DateColumn("Retornar em", format="DD/MM/YYYY",
                                                       min_value=date.today()),
            },
        )
        salvar = st.form_submit_button("Salvar tratativas", type="primary")

    if salvar:
        feitos = editado[editado["novo_status"].notna() & (editado["novo_status"] != "")]
        if feitos.empty:
            st.warning("Nenhuma linha com **Novo status** preenchido.")
        elif not consultor:
            st.error("Informe na barra lateral o **código do consultor** (só números) antes de salvar.")
        else:
            sem_data = feitos[feitos["novo_status"].isin(exige) & feitos["retorno"].isna()]
            if not sem_data.empty:
                st.error("Estes clientes estão com status que exige data de retorno: "
                         + ", ".join(sem_data["nome"].head(5)) + ("..." if len(sem_data) > 5 else ""))
            else:
                linhas = [{
                    "id_cliente": row.id_cliente, "id_campanha": id_camp, "loja_cod": u["escopo"]
                    if u.get("perfil") == "LOJA" else cli.loc[cli["id_cliente"] == row.id_cliente, "loja_cod"].iat[0],
                    "status": row.novo_status, "observacao": row.obs or "",
                    "data_retorno": "" if pd.isna(row.retorno) else pd.Timestamp(row.retorno).strftime("%Y-%m-%d"),
                } for row in feitos.itertuples()]
                n = r.registrar_tratativas(linhas, usuario=u["login"], consultor=consultor)
                st.session_state["versao_editor"] = versao + 1
                st.session_state["msg_ok"] = f"{n} tratativa(s) registrada(s)."
                st.rerun()

    if msg := st.session_state.pop("msg_ok", None):
        st.toast(msg, icon="✅")

    st.divider()
    st.subheader("Ficha do cliente")
    opcoes = vis["id_cliente"].tolist()
    nomes = dict(zip(vis["id_cliente"], vis["nome"] + "  ·  " + vis["documento"]))
    escolhido = st.selectbox("Cliente", opcoes, format_func=nomes.get, index=None,
                             placeholder="Escolha um cliente para ver dados e histórico")
    if escolhido:
        reg = est[est["id_cliente"] == escolhido].iloc[0]
        a, b = st.columns([1, 2])
        with a:
            dados = {"Cliente": reg["nome"], "CPF": reg["documento"], "Telefone 1": reg["telefone1"],
                     "Telefone 2": reg["telefone2"], "Telefone 3": reg["telefone3"],
                     "Status atual": reg["status_atual"]}
            dados.update(extras_para_dict(reg["extras"]))
            st.dataframe(pd.Series({k: v for k, v in dados.items() if v not in ("", None)}, name="valor"),
                         width="stretch")
        with b:
            hist = r.tabela("tratativas")
            hist = hist[hist["id_cliente"] == escolhido].sort_values("data_hora", ascending=False)
            if hist.empty:
                st.info(f"{NAO_TRABALHADO}: nenhuma tratativa registrada ainda.")
            else:
                nomes = r.nomes_consultores()
                hist["consultor"] = hist["consultor"].map(lambda c: f"{c} – {nomes[c]}" if c in nomes else c)
                st.dataframe(
                    hist[["data_hora", "status", "observacao", "data_retorno", "consultor"]],
                    hide_index=True, width="stretch",
                    column_config={"data_hora": "Quando", "status": "Status", "observacao": "Observação",
                                   "data_retorno": "Retorno", "consultor": "Consultor"},
                )

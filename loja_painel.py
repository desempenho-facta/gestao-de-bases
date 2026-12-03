"""Dashboard da loja: o trabalho feito sobre a base."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core.comum import cabecalho, cartoes, escolher_campanha, escopo_clientes, repo, usuario
from core.metricas import atividade_diaria, estado_atual, indicadores


def pagina():
    r = repo()
    u = usuario()
    cabecalho("Meu painel")
    cli = escopo_clientes(r.tabela("clientes"), u)
    id_camp = escolher_campanha(r, cli, "camp_painel_loja", incluir_inativas=True)
    if not id_camp:
        return
    cli = cli[cli["id_campanha"] == id_camp]
    trat = r.tabela("tratativas")
    trat = trat[trat["id_campanha"] == id_camp]
    est = estado_atual(cli, trat, r.tabela("status"))
    ind = indicadores(est, trat).iloc[0]
    cartoes(ind)

    a, b = st.columns(2)
    with a:
        st.subheader("Onde está cada cliente")
        dist = est["status_atual"].value_counts().rename_axis("Status").reset_index(name="Clientes")
        st.bar_chart(dist, x="Status", y="Clientes", horizontal=True, height=320)
    with b:
        st.subheader("Registros por dia (30 dias)")
        ativ = atividade_diaria(trat, est["id_cliente"])
        st.bar_chart(ativ, y="registros", height=320)

    st.subheader("Por consultor")
    if trat.empty:
        st.info("Nenhuma tratativa registrada nesta base ainda.")
    else:
        hoje = pd.Timestamp.now(tz="America/Sao_Paulo").strftime("%Y-%m-%d")
        pc = trat.groupby("consultor").agg(
            registros=("id_evento", "size"),
            clientes=("id_cliente", "nunique"),
            hoje=("data_hora", lambda s: int(s.str[:10].eq(hoje).sum())),
            ultima=("data_hora", "max"),
        ).sort_values("registros", ascending=False).reset_index()
        pc.insert(1, "nome", pc["consultor"].map(r.nomes_consultores()).fillna("(fora do cadastro)"))
        st.dataframe(pc, hide_index=True, width="stretch", column_config={
            "consultor": "Código", "nome": "Consultor", "registros": "Registros", "clientes": "Clientes tratados",
            "hoje": "Registros hoje", "ultima": "Último registro"})

    venc = est[est["retorno_vencido"] | est["retorno_hoje"]]
    if not venc.empty:
        st.subheader("Retornos para hoje e vencidos")
        st.dataframe(venc[["nome", "telefone1", "status_atual", "data_retorno", "observacao", "consultor"]]
                     .sort_values("data_retorno"), hide_index=True, width="stretch")

"""Dashboard da loja: o trabalho feito sobre a base."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core.comum import cabecalho, cartoes, escolher_campanha, passagens_escopo, repo, usuario
from core.metricas import atividade_diaria, indicadores, medir


def pagina():
    r = repo()
    u = usuario()
    cabecalho("Meu painel")
    pas = passagens_escopo(r, u)
    id_camp = escolher_campanha(r, pas, "camp_painel_loja", incluir_inativas=True)
    if not id_camp:
        return
    pas, trat = medir(pas[pas["id_campanha"] == id_camp], r.tabela("tratativas"), r.tabela("status"))
    est = pas[pas["atual"]]
    ind = indicadores(pas, trat, ["loja_cod"]).iloc[0]
    cartoes(ind)
    if ind["recebidos"] or ind["cedidos"]:
        st.caption(f"Transferências: **{ind['recebidos']}** cliente(s) recebido(s) de outra loja e "
                   f"**{ind['cedidos']}** cedido(s). O trabalho feito antes de ceder continua contando para a sua loja.")

    a, b = st.columns(2)
    with a:
        st.subheader("Onde está cada cliente")
        dist = est["status_atual"].value_counts().rename_axis("Status").reset_index(name="Clientes")
        st.bar_chart(dist, x="Status", y="Clientes", horizontal=True, height=320)
    with b:
        st.subheader("Registros por dia (30 dias)")
        ativ = atividade_diaria(trat)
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

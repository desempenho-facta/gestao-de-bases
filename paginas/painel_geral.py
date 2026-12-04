"""Painel da Monitoria e Desempenho (e de coordenadores/regionais, no escopo deles)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core.comum import cabecalho, CONFIG_INDICADORES, campanhas_visiveis, cartoes, escopo_clientes, repo, usuario
from core.metricas import atividade_diaria, estado_atual, expandir_extras, indicadores, para_excel
from core.repo import agora

TODAS = "__todas__"


def pagina():
    r = repo()
    u = usuario()
    cabecalho("Painel das lojas")

    cli = escopo_clientes(r.tabela("clientes"), u)
    camps = campanhas_visiveis(r, cli, incluir_inativas=True)
    if camps.empty:
        st.info("Nenhuma base carregada ainda.")
        return

    f = st.columns([2, 1, 1, 1])
    rot = {TODAS: "Todas as bases ativas"} | {
        c.id_campanha: f"{c.nome} · {c.data_carga[:10]}" + ("" if c.ativa == "S" else " (encerrada)")
        for c in camps.itertuples()
    }
    camp = f[0].selectbox("Base / campanha", list(rot), format_func=rot.get, key="camp_geral")
    if camp == TODAS:
        cli = cli[cli["id_campanha"].isin(camps.loc[camps["ativa"] == "S", "id_campanha"])]
    else:
        cli = cli[cli["id_campanha"] == camp]
    regs = sorted(cli["regional"].unique())
    reg_sel = f[1].multiselect("Regional", regs, key="f_reg", placeholder="Todas")
    if reg_sel:
        cli = cli[cli["regional"].isin(reg_sel)]
    coords = sorted(cli["coordenador"].unique())
    coord_sel = f[2].multiselect("Coordenador", coords, key="f_coord", placeholder="Todos")
    if coord_sel:
        cli = cli[cli["coordenador"].isin(coord_sel)]
    dias_alerta = f[3].number_input("Alerta: dias sem atividade", 1, 30, 2, key="f_dias")

    trat = r.tabela("tratativas")
    trat = trat[trat["id_cliente"].isin(cli["id_cliente"])]
    est = estado_atual(cli, trat, r.tabela("status"))
    if est.empty:
        st.info("Nenhum cliente com esses filtros.")
        return

    cartoes(indicadores(est, trat).iloc[0])
    st.caption(f"Atualizado em {agora():%d/%m/%Y %H:%M}. As tratativas aparecem aqui assim que a loja salva.")

    por_loja = indicadores(est, trat, ["regional", "coordenador", "loja_cod", "loja_nome"])
    paradas = por_loja[por_loja["dias_sem_atividade"].isna() | (por_loja["dias_sem_atividade"] >= dias_alerta)]

    abas = st.tabs(["Por loja", "Por coordenador", "Por regional", "Lojas paradas", "Atividade", "Status"])
    with abas[0]:
        st.dataframe(por_loja.sort_values("pct_trabalhado"), hide_index=True, width="stretch",
                     column_config=CONFIG_INDICADORES, height=520)
    with abas[1]:
        st.dataframe(indicadores(est, trat, ["regional", "coordenador"]).sort_values("pct_trabalhado"),
                     hide_index=True, width="stretch", column_config=CONFIG_INDICADORES)
    with abas[2]:
        st.dataframe(indicadores(est, trat, ["regional"]).sort_values("pct_trabalhado"),
                     hide_index=True, width="stretch", column_config=CONFIG_INDICADORES)
    with abas[3]:
        nunca = paradas["dias_sem_atividade"].isna().sum()
        st.markdown(f"**{len(paradas)} lojas** sem registro há {dias_alerta} dia(s) ou mais "
                    f"(**{nunca}** nunca registraram nada nesta base).")
        st.dataframe(paradas.sort_values("dias_sem_atividade", ascending=False, na_position="first")[
            ["regional", "coordenador", "loja_cod", "loja_nome", "clientes", "trabalhados",
             "pct_trabalhado", "ultima_atividade", "dias_sem_atividade"]],
            hide_index=True, width="stretch", column_config=CONFIG_INDICADORES)
    with abas[4]:
        st.subheader("Registros por dia (30 dias)")
        st.bar_chart(atividade_diaria(trat, est["id_cliente"]), y="registros", height=300)
        if not trat.empty:
            st.subheader("Registros por hora do dia")
            hora = trat["data_hora"].str[11:13].value_counts().sort_index().rename_axis("hora")
            st.bar_chart(hora.rename("registros"), height=260)
    with abas[5]:
        dist = (est.groupby(["grupo", "status_atual"]).size().rename("clientes").reset_index()
                .sort_values("clientes", ascending=False))
        dist["% da base"] = dist["clientes"] / len(est)
        st.dataframe(dist, hide_index=True, width="stretch",
                     column_config={"% da base": st.column_config.NumberColumn(format="percent")})

    st.divider()
    if st.button("Preparar exportação em Excel"):
        cols = ["id_campanha", "regional", "coordenador", "loja_cod", "loja_nome", "id_cliente", "nome",
                "documento", "telefone1", "status_atual", "grupo", "tentativas", "teve_contato",
                "primeira_tratativa", "ultima_tratativa", "data_retorno", "consultor", "observacao"]
        nomes = r.nomes_consultores()
        est = est.assign(consultor_nome=est["consultor"].map(nomes).fillna(""))
        trat = trat.assign(consultor_nome=trat["consultor"].map(nomes).fillna(""))
        cols.insert(cols.index("consultor") + 1, "consultor_nome")
        clientes_xl = pd.concat([est[cols], expandir_extras(est, reservados=cols)], axis=1)
        arq = para_excel({"resumo_lojas": por_loja, "status_clientes": clientes_xl, "tratativas": trat})
        st.download_button("Baixar Excel", arq, f"acompanhamento_bases_{agora():%Y%m%d_%H%M}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

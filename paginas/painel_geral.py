"""Painel da Monitoria e Desempenho (e de coordenadores/regionais, no escopo deles)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core.comum import (cabecalho, CONFIG_INDICADORES, campanhas_visiveis, cartoes, passagens_escopo, pode_extrair,
                        repo, usuario)
from core.metricas import PROXIMO_MES, atividade_diaria, expandir_extras, indicadores, medir, para_excel
from core.repo import agora

TODAS = "__todas__"


COLS_DISCADOR = {"loja_cod": "COD_LOJA", "loja_nome": "LOJA", "id_cliente": "ID_CLIENTE", "nome": "NOME",
                 "documento": "CPF", "telefone1": "TELEFONE1", "telefone2": "TELEFONE2", "telefone3": "TELEFONE3",
                 "status_atual": "STATUS_ATUAL", "data_retorno": "DATA_RETORNO"}


def _discador(r, u: dict, est: pd.DataFrame, camps: pd.DataFrame) -> None:
    """Bases de Call Center: download em Excel para o discador, com registro de quem baixou."""
    cc = camps[camps["canal"].str.upper() == "CALL CENTER"]
    cc = cc[cc["id_campanha"].isin(est["id_campanha"])]
    if cc.empty:
        return
    st.divider()
    st.subheader("Base para o discador (Call Center)")
    rot = dict(zip(cc["id_campanha"], cc["nome"] + " · " + cc["data_carga"].str[:10]))
    c1, c2 = st.columns([2, 1])
    id_camp = c1.selectbox("Base", list(rot), format_func=rot.get, key="disc_camp")
    so_aberto = c2.checkbox("Só clientes em aberto", value=False, key="disc_aberto",
                            help="Tira quem já está com status final (fechado, sem interesse etc.) e quem "
                                 "está marcado para o próximo mês.")
    sel = est[est["id_campanha"] == id_camp]
    if so_aberto:
        sel = sel[~sel["final"] & sel["grupo"].ne(PROXIMO_MES)]
    arq = sel[list(COLS_DISCADOR)].rename(columns=COLS_DISCADOR)
    qtd = f"{len(arq):,}".replace(",", ".")
    st.caption(f"{qtd} clientes das lojas que você acompanha, respeitando os filtros acima. "
               "O arquivo tem nome, CPF e telefones: use só no discador e não repasse. "
               "Cada download fica registrado.")
    filtro = "só em aberto" if so_aberto else "todos"
    chave = (id_camp, filtro, len(arq), tuple(sorted(est["loja_cod"].unique())))
    pronto = st.session_state.get("disc_pronto")
    if not (pronto and pronto[0] == chave):
        if st.button("Preparar arquivo do discador", disabled=arq.empty, key="disc_preparar"):
            st.session_state["disc_pronto"] = (chave, para_excel({"discador": arq}))
            st.rerun()
        return
    st.download_button(
        "Baixar base para o discador (Excel)", pronto[1],
        f"discador_{id_camp}_{agora():%Y%m%d_%H%M}.xlsx", key="disc_baixar", type="primary",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        on_click=r.registrar_download,
        args=(u.get("login", ""), u.get("perfil", ""), id_camp, cc.set_index("id_campanha").at[id_camp, "nome"],
              len(arq), filtro),
    )


def pagina():
    r = repo()
    u = usuario()
    cabecalho("Painel das lojas")

    cli = passagens_escopo(r, u)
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

    pas, trat = medir(cli, r.tabela("tratativas"), r.tabela("status"))
    est = pas[pas["atual"]]
    if est.empty:
        st.info("Nenhum cliente com esses filtros.")
        return

    cartoes(indicadores(pas, trat).iloc[0])
    st.caption(f"Atualizado em {agora():%d/%m/%Y %H:%M}. As tratativas aparecem aqui assim que a loja salva.")

    por_loja = indicadores(pas, trat, ["regional", "coordenador", "loja_cod", "loja_nome"])
    paradas = por_loja[por_loja["clientes"] > 0]
    paradas = paradas[paradas["dias_sem_atividade"].isna() | (paradas["dias_sem_atividade"] >= dias_alerta)]

    abas = st.tabs(["Por loja", "Por coordenador", "Por regional", "Lojas paradas", "Atividade", "Status"])
    with abas[0]:
        st.dataframe(por_loja.sort_values("pct_trabalhado"), hide_index=True, width="stretch",
                     column_config=CONFIG_INDICADORES, height=520)
    with abas[1]:
        st.dataframe(indicadores(pas, trat, ["regional", "coordenador"]).sort_values("pct_trabalhado"),
                     hide_index=True, width="stretch", column_config=CONFIG_INDICADORES)
    with abas[2]:
        st.dataframe(indicadores(pas, trat, ["regional"]).sort_values("pct_trabalhado"),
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
        st.bar_chart(atividade_diaria(trat), y="registros", height=300)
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

    if not pode_extrair():  # só o ADMIN extrai: discador e Excel
        return
    _discador(r, u, est, camps)

    st.divider()
    if st.button("Preparar exportação em Excel"):
        cols = ["id_campanha", "regional", "coordenador", "loja_cod", "loja_nome", "id_cliente", "nome",
                "documento", "telefone1", "status_atual", "grupo", "tentativas", "teve_contato",
                "primeira_tratativa", "ultima_tratativa", "data_retorno", "consultor", "observacao"]
        nomes = r.nomes_consultores()
        est = est.assign(consultor_nome=est["consultor"].map(nomes).fillna(""))
        trat = trat[["id_evento", "data_hora", "id_cliente", "id_campanha", "loja_cod", "status", "observacao",
                     "data_retorno", "consultor", "usuario"]]
        trat = trat.assign(consultor_nome=trat["consultor"].map(nomes).fillna(""))
        transf = r.tabela("transferencias")
        transf = transf[transf["id_cliente"].isin(pas["id_cliente"])]
        cols.insert(cols.index("consultor") + 1, "consultor_nome")
        clientes_xl = pd.concat([est[cols], expandir_extras(est, reservados=cols)], axis=1)
        arq = para_excel({"resumo_lojas": por_loja, "status_clientes": clientes_xl, "tratativas": trat,
                          "transferencias": transf})
        st.download_button("Baixar Excel", arq, f"acompanhamento_bases_{agora():%Y%m%d_%H%M}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

"""Visão estratégica: para a Diretoria (e a Monitoria). Só leitura, sem dados de clientes."""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from core.comum import (CONFIG_INDICADORES, PCT, cabecalho, campanhas_visiveis, passagens_escopo, pode_extrair,
                        repo, usuario)
from core.metricas import (PROXIMO_MES, evolucao_semanal, indicadores_estrategicos, medir, para_excel)
from core.repo import agora

TODAS = "__todas__"
GRUPOS = ["CONVERTIDO", "EM ANDAMENTO", "AGENDADO", "TENTATIVA", "PERDIDO", PROXIMO_MES, "PENDENTE"]

CONFIG = CONFIG_INDICADORES | {
    "lojas": st.column_config.NumberColumn("Lojas"),
    "lojas_paradas": st.column_config.NumberColumn("Lojas paradas", help="Sem registro há N dias ou mais"),
    "em_aberto": st.column_config.NumberColumn("Em aberto", help="Agendados + em negociação"),
    "perdidos": st.column_config.NumberColumn("Perdidos"),
    "pct_perdido": st.column_config.NumberColumn("% perda", format="percent", help="Perdidos ÷ trabalhados"),
    "conv_sobre_contato": st.column_config.NumberColumn("Venda/contato", format="percent",
                                                        help="Vendas ÷ clientes com contato"),
    "dias_1a_tratativa": st.column_config.NumberColumn("Dias até 1º contato", format="%.1f",
                                                       help="Média de dias entre receber o cliente (carga ou transferência) e a 1ª tratativa"),
    "pct_venda_base": PCT,
}

COLS_RESUMO = ["clientes", "lojas", "lojas_paradas", "pct_trabalhado", "tent_por_cliente", "pct_contato",
               "convertidos", "pct_convertido", "conv_sobre_contato", "em_aberto", "pct_perdido",
               "retornos_vencidos", "dias_1a_tratativa", "recebidos", "cedidos", "cedidos_sem_trabalho",
               "ultima_atividade"]


def _n(v) -> str:
    return f"{int(v):,}".replace(",", ".")


def pagina():
    r = repo()
    u = usuario()
    cabecalho("Visão estratégica")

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
    camp = f[0].selectbox("Base / campanha", list(rot), format_func=rot.get, key="dir_camp")
    cli = (cli[cli["id_campanha"].isin(camps.loc[camps["ativa"] == "S", "id_campanha"])] if camp == TODAS
           else cli[cli["id_campanha"] == camp])
    reg_sel = f[1].multiselect("Regional", sorted(cli["regional"].unique()), key="dir_reg", placeholder="Todas")
    if reg_sel:
        cli = cli[cli["regional"].isin(reg_sel)]
    coord_sel = f[2].multiselect("Coordenador", sorted(cli["coordenador"].unique()), key="dir_coord",
                                 placeholder="Todos")
    if coord_sel:
        cli = cli[cli["coordenador"].isin(coord_sel)]
    dias = f[3].number_input("Loja parada: dias sem registro", 1, 30, 3, key="dir_dias")

    status = r.tabela("status")
    pas, trat = medir(cli, r.tabela("tratativas"), status)
    est = pas[pas["atual"]]
    if est.empty:
        st.info("Nenhum cliente com esses filtros.")
        return

    tot = indicadores_estrategicos(pas.assign(_t="Total"), trat, camps, ["_t"], dias).iloc[0]
    hoje = pd.Timestamp(agora().date())
    t7 = trat[pd.to_datetime(trat["data_hora"].str[:10], errors="coerce") > hoje - pd.Timedelta(days=7)]
    lojas_total = est["loja_cod"].nunique()

    # ---------------------------------------------------------------- números principais
    st.subheader("Resumo")
    c = st.columns(5)
    c[0].metric("Clientes na base", _n(tot["clientes"]), f"{lojas_total} lojas", delta_color="off", delta_arrow="off")
    c[1].metric("Base trabalhada", f"{tot['pct_trabalhado']:.0%}", f"{_n(tot['trabalhados'])} clientes",
                delta_color="off", delta_arrow="off")
    c[2].metric("Contato efetivo", f"{tot['pct_contato']:.0%}", "dos clientes trabalhados",
                delta_color="off", delta_arrow="off")
    c[3].metric("Vendas", _n(tot["convertidos"]), f"{tot['pct_convertido']:.1%} da base".replace(".", ","),
                delta_color="off", delta_arrow="off",
                help=f"{tot['conv_sobre_contato']:.0%} dos clientes com contato viraram venda.")
    c[4].metric("Em aberto", _n(tot["em_aberto"]), "agendado/negociação", delta_color="off", delta_arrow="off")
    c = st.columns(5)
    ativas = t7["loja_cod"].nunique()
    c[0].metric("Lojas ativas (7 dias)", f"{ativas} de {lojas_total}", f"{ativas / lojas_total:.0%} das lojas",
                delta_color="off", delta_arrow="off")
    c[1].metric("Lojas paradas", _n(tot["lojas_paradas"]), f"sem registro há {dias}+ dias",
                delta_color="off", delta_arrow="off")
    c[2].metric("Consultores ativos (7 dias)", _n(t7.loc[t7["consultor"] != "", "consultor"].nunique()),
                f"{len(t7):,} registros".replace(",", "."), delta_color="off", delta_arrow="off")
    dias1 = tot["dias_1a_tratativa"]
    c[3].metric("Dias até 1º contato", "–" if pd.isna(dias1) else f"{dias1:.1f}".replace(".", ","), "média após a carga da base",
                delta_color="off", delta_arrow="off")
    c[4].metric("Retornos vencidos", _n(tot["retornos_vencidos"]), "data de retorno passou",
                delta_color="off", delta_arrow="off")
    st.caption(f"Atualizado em {agora():%d/%m/%Y %H:%M}. Vendas = status declarado pela loja "
               "(cruzar com a produção real para confirmar).")

    # ---------------------------------------------------------------- funil e resultado
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Funil da base")
        funil = pd.DataFrame({
            "etapa": ["1. Base", "2. Trabalhados", "3. Com contato", "4. Negociando", "5. Vendas"],
            "clientes": [tot["clientes"], tot["trabalhados"], tot["com_contato"],
                         tot["em_aberto"] + tot["convertidos"], tot["convertidos"]],
        })
        funil["% da base"] = funil["clientes"] / max(tot["clientes"], 1)
        ch = alt.Chart(funil).mark_bar(color="#022669").encode(
            x=alt.X("clientes:Q", title=None), y=alt.Y("etapa:N", sort=None, title=None),
            tooltip=["etapa", "clientes", alt.Tooltip("% da base:Q", format=".1%")])
        txt = ch.mark_text(align="left", dx=4, color="#141b2d").encode(text=alt.Text("% da base:Q", format=".0%"))
        st.altair_chart(ch + txt, width="stretch")
    with col2:
        st.subheader("Situação dos clientes")
        g = est["grupo"].value_counts().reindex(GRUPOS, fill_value=0).rename_axis("grupo").reset_index(name="clientes")
        g["%"] = g["clientes"] / len(est)
        st.altair_chart(alt.Chart(g).mark_bar().encode(
            x=alt.X("clientes:Q", title=None), y=alt.Y("grupo:N", sort=GRUPOS, title=None),
            color=alt.Color("grupo:N", sort=GRUPOS, legend=None),
            tooltip=["grupo", "clientes", alt.Tooltip("%:Q", format=".1%")]), width="stretch")

    perdas = est[est["grupo"] == "PERDIDO"]["status_atual"].value_counts()
    if not perdas.empty:
        st.markdown(f"**Motivos de perda** ({tot['pct_perdido']:.0%} dos trabalhados)  " + "  ·  ".join(
            f"{k}: **{v}** ({v / perdas.sum():.0%})" for k, v in perdas.items()))

    # ---------------------------------------------------------------- comparativos
    st.subheader("Comparativo")
    abas = st.tabs(["Por regional", "Por coordenação", "Por loja", "Esforço × resultado", "Destaques",
                    "Evolução semanal", "Por base", "Consultores"])
    reg = indicadores_estrategicos(pas, trat, camps, ["regional"], dias)
    coord = indicadores_estrategicos(pas, trat, camps, ["regional", "coordenador"], dias)
    loja = indicadores_estrategicos(pas, trat, camps, ["regional", "coordenador", "loja_cod", "loja_nome"], dias)

    with abas[0]:
        st.dataframe(reg[["regional"] + COLS_RESUMO].sort_values("pct_trabalhado", ascending=False),
                     hide_index=True, width="stretch", column_config=CONFIG)
    with abas[1]:
        st.dataframe(coord[["regional", "coordenador"] + COLS_RESUMO].sort_values("pct_trabalhado", ascending=False),
                     hide_index=True, width="stretch", column_config=CONFIG)
    with abas[2]:
        cols = ["regional", "coordenador", "loja_cod", "loja_nome"] + [c for c in COLS_RESUMO if c not in
                                                                        ("lojas", "lojas_paradas")]
        st.dataframe(loja[cols + ["dias_sem_atividade"]].sort_values("pct_trabalhado", ascending=False),
                     hide_index=True, width="stretch", column_config=CONFIG, height=520)
    with abas[3]:
        st.caption("Cada ponto é uma loja (tamanho = clientes na base). Direita = trabalhou mais a base; "
                   "acima = vendeu mais. Lojas embaixo à esquerda precisam de atenção; embaixo à direita "
                   "trabalham, mas convertem pouco.")
        loja_todas = loja
        loja = loja[loja["clientes"] > 0]  # loja que cedeu toda a carteira fica só na aba Por loja
        med_x, med_y = loja["pct_trabalhado"].median(), loja["pct_convertido"].median()
        pontos = alt.Chart(loja).mark_circle(opacity=0.75).encode(
            x=alt.X("pct_trabalhado:Q", title="% da base trabalhada", axis=alt.Axis(format="%")),
            y=alt.Y("pct_convertido:Q", title="% de venda sobre a base", axis=alt.Axis(format="%")),
            size=alt.Size("clientes:Q", legend=None), color=alt.Color("regional:N", title="Regional"),
            tooltip=["loja_cod", "loja_nome", "coordenador", "regional", "clientes",
                     alt.Tooltip("pct_trabalhado:Q", format=".0%", title="% trabalhado"),
                     alt.Tooltip("pct_convertido:Q", format=".1%", title="% venda"), "convertidos"])
        linhas = (alt.Chart(pd.DataFrame({"x": [med_x]})).mark_rule(strokeDash=[4, 4], color="#9aa3b5").encode(x="x:Q")
                  + alt.Chart(pd.DataFrame({"y": [med_y]})).mark_rule(strokeDash=[4, 4], color="#9aa3b5").encode(y="y:Q"))
        st.altair_chart(pontos + linhas, width="stretch")
        st.caption(f"Linhas tracejadas = mediana das lojas ({med_x:.0%} trabalhado, {med_y:.1%} venda).")
    with abas[4]:
        minimo = st.number_input("Considerar lojas com pelo menos N clientes", 1, 10000, 20, key="dir_min")
        base_r = loja[loja["clientes"] >= minimo]
        if base_r.empty:
            st.info("Nenhuma loja com esse mínimo de clientes.")
        else:
            vis = ["loja_cod", "loja_nome", "coordenador", "regional", "clientes", "pct_trabalhado",
                   "pct_contato", "convertidos", "pct_convertido"]
            d1, d2 = st.columns(2)
            d1.markdown("**10 lojas que mais trabalharam a base**")
            d1.dataframe(base_r.nlargest(10, "pct_trabalhado")[vis], hide_index=True, width="stretch",
                         column_config=CONFIG)
            d2.markdown("**10 lojas que menos trabalharam a base**")
            d2.dataframe(base_r.nsmallest(10, "pct_trabalhado")[vis], hide_index=True, width="stretch",
                         column_config=CONFIG)
            d1.markdown("**10 lojas com maior % de venda**")
            d1.dataframe(base_r.nlargest(10, "pct_convertido")[vis], hide_index=True, width="stretch",
                         column_config=CONFIG)
            d2.markdown("**Lojas paradas há mais tempo**")
            par = loja[loja["dias_sem_atividade"].isna() | (loja["dias_sem_atividade"] >= dias)]
            d2.dataframe(par.sort_values("dias_sem_atividade", ascending=False, na_position="first")
                         [["loja_cod", "loja_nome", "coordenador", "regional", "clientes", "pct_trabalhado",
                           "ultima_atividade", "dias_sem_atividade"]].head(10),
                         hide_index=True, width="stretch", column_config=CONFIG)
    with abas[5]:
        sem = evolucao_semanal(pas, trat, status)
        if sem.empty:
            st.info("Ainda não há registros.")
        else:
            longo = sem.reset_index().melt("semana", var_name="indicador", value_name="quantidade")
            longo["indicador"] = longo["indicador"].map({"registros": "Registros (tentativas)",
                                                         "clientes_novos": "Clientes novos (1º registro)",
                                                         "vendas": "Vendas registradas"})
            st.altair_chart(alt.Chart(longo).mark_line(point=True).encode(
                x=alt.X("semana:T", title="Semana (início na segunda)", axis=alt.Axis(format="%d/%m")),
                y=alt.Y("quantidade:Q", title=None), color=alt.Color("indicador:N", title=None),
                tooltip=[alt.Tooltip("semana:T", format="%d/%m/%Y"), "indicador", "quantidade"]), width="stretch")
            st.dataframe(sem.sort_index(ascending=False).reset_index().assign(
                semana=lambda d: d["semana"].dt.strftime("%d/%m/%Y")), hide_index=True, width="stretch",
                column_config={"semana": "Semana", "registros": "Registros", "clientes_novos": "Clientes novos",
                               "vendas": "Vendas"})
    with abas[6]:
        por_base = indicadores_estrategicos(pas, trat, camps, ["id_campanha"], dias).merge(
            camps[["id_campanha", "nome", "data_carga", "ativa"]], on="id_campanha", how="left")
        por_base["dias_no_ar"] = (hoje - pd.to_datetime(por_base["data_carga"].str[:10])).dt.days
        st.caption("Compara as bases carregadas (use o filtro *Base / campanha* para incluir as encerradas).")
        st.dataframe(por_base[["nome", "data_carga", "ativa", "dias_no_ar"] + COLS_RESUMO]
                     .sort_values("data_carga", ascending=False), hide_index=True, width="stretch",
                     column_config=CONFIG | {"nome": "Base", "data_carga": "Carregada em", "ativa": "Ativa",
                                             "dias_no_ar": st.column_config.NumberColumn("Dias no ar")})
    with abas[7]:
        if trat.empty:
            st.info("Ainda não há registros.")
        else:
            conv = status.set_index("status")["convertido"].str.upper().eq("S")
            t = trat.assign(venda=trat["status"].map(conv).fillna(False).astype(bool))
            pc = t[t["consultor"] != ""].groupby(["loja_cod", "consultor"]).agg(
                registros=("id_evento", "size"), clientes=("id_cliente", "nunique"), vendas=("venda", "sum"),
                ultimo=("data_hora", "max")).reset_index()
            pc.insert(2, "nome", pc["consultor"].map(r.nomes_consultores()).fillna("(fora do cadastro)"))
            st.caption(f"{len(pc)} consultores com registro. Ordenado por clientes trabalhados.")
            st.dataframe(pc.sort_values("clientes", ascending=False), hide_index=True, width="stretch", height=420,
                         column_config={"loja_cod": "Cód. loja", "consultor": "Código", "nome": "Consultor",
                                        "registros": "Registros", "clientes": "Clientes trabalhados",
                                        "vendas": "Vendas", "ultimo": "Último registro"})

    if not pode_extrair():
        return
    st.divider()
    if st.button("Preparar resumo em Excel"):
        arq = para_excel({"regional": reg, "coordenacao": coord, "lojas": loja_todas,
                          "evolucao_semanal": evolucao_semanal(pas, trat, status).reset_index()})
        st.download_button("Baixar Excel", arq, f"visao_estrategica_{agora():%Y%m%d_%H%M}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

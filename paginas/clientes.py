"""Clientes das lojas: Coordenador, Regional, Diretoria e Monitoria veem o trabalho cliente a cliente.
Só leitura (quem tabula é a loja)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core.comum import cabecalho, campanhas_visiveis, passagens_escopo, pode_extrair, repo, usuario
from core.metricas import expandir_extras, medir, para_excel, ultima_observacao
from core.repo import agora
from paginas.loja_base import ficha_cliente


def pagina():
    r = repo()
    u = usuario()
    cabecalho("Clientes das lojas")

    cli = passagens_escopo(r, u)
    cli = cli[cli["atual"]]
    camps = campanhas_visiveis(r, cli, incluir_inativas=True)
    if camps.empty:
        st.info("Nenhuma base carregada ainda.")
        return
    rot = {c.id_campanha: f"{c.nome} · {c.data_carga[:10]}" + ("" if c.ativa == "S" else " (encerrada)")
           for c in camps.itertuples()}
    f = st.columns([2, 1, 1, 1])
    id_camp = f[0].selectbox("Base / campanha", list(rot), format_func=rot.get, key="cli_camp")
    cli = cli[cli["id_campanha"] == id_camp]
    reg = f[1].multiselect("Regional", sorted(cli["regional"].unique()), key="cli_reg", placeholder="Todas")
    if reg:
        cli = cli[cli["regional"].isin(reg)]
    coord = f[2].multiselect("Coordenador", sorted(cli["coordenador"].unique()), key="cli_coord",
                             placeholder="Todos")
    if coord:
        cli = cli[cli["coordenador"].isin(coord)]
    lojas = cli[["loja_cod", "loja_nome"]].drop_duplicates().sort_values("loja_cod")
    nome_loja = dict(zip(lojas["loja_cod"], lojas["loja_cod"] + " – " + lojas["loja_nome"]))
    loja = f[3].multiselect("Loja", list(nome_loja), format_func=nome_loja.get, key="cli_loja", placeholder="Todas")
    if loja:
        cli = cli[cli["loja_cod"].isin(loja)]

    trat = r.tabela("tratativas")
    est = medir(cli, trat, r.tabela("status"))[0]
    g1, g2 = st.columns([2, 1])
    sts = g1.multiselect("Status atual", sorted(est["status_atual"].unique()), key="cli_status", placeholder="Todos")
    busca = g2.text_input("Buscar", placeholder="nome, CPF ou telefone", key="cli_busca")
    vis = est[est["status_atual"].isin(sts)] if sts else est
    if busca:
        b = busca.strip().upper()
        txt = (vis["nome"] + " " + vis["documento"] + " " + vis["telefone1"] + " " + vis["telefone2"]
               + " " + vis["telefone3"]).str.upper()
        vis = vis[txt.str.contains(b, regex=False)]

    nomes = r.nomes_consultores()
    obs = ultima_observacao(trat, vis["id_cliente"])
    tabela = pd.DataFrame({
        "loja": vis["loja_cod"] + " – " + vis["loja_nome"],
        "nome": vis["nome"], "documento": vis["documento"], "telefone1": vis["telefone1"],
        "status": vis["status_atual"], "tentativas": vis["tentativas"],
        "ultima": vis["ultima_tratativa"].str[:16],
        "consultor": vis["consultor"].map(lambda c: f"{c} – {nomes[c]}" if c in nomes else c),
        "recebido": (vis["recebido_cod"] + " em " + vis["inicio"].str[:10]).where(vis["n"] > 0, ""),
        "retorno": vis["data_retorno"], "obs": vis["id_cliente"].map(obs).fillna(""),
    })
    if (vis["n"] == 0).all():
        tabela = tabela.drop(columns="recebido")
    extras = expandir_extras(vis, reservados=tabela.columns)
    tabela = pd.concat([tabela, extras], axis=1)

    trab = int(vis["trabalhado"].sum())
    st.caption(f"{len(vis):,} clientes · {trab:,} trabalhados · {int(vis['retorno_vencido'].sum())} com retorno "
               "vencido. Só visualização: quem registra é a loja.".replace(",", "."))
    st.dataframe(tabela, hide_index=True, width="stretch", height=520, column_config={
        "loja": "Loja", "nome": "Cliente", "documento": "CPF", "telefone1": "Telefone",
        "status": "Status atual", "tentativas": st.column_config.NumberColumn("Tent."),
        "ultima": "Última tratativa", "consultor": "Último consultor", "retorno": "Retorno",
        "recebido": "Recebido da loja", "obs": "Última observação"})

    if pode_extrair() and st.button("Preparar Excel desta lista", key="cli_excel"):
        st.download_button("Baixar Excel", para_excel({"clientes": tabela}),
                           f"clientes_{id_camp}_{agora():%Y%m%d_%H%M}.xlsx", key="cli_baixar",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           on_click=r.registrar_download,
                           args=(u.get("login", ""), u.get("perfil", ""), id_camp, rot[id_camp], len(tabela),
                                 "lista de clientes"))

    st.divider()
    ficha_cliente(r, est, vis, chave="ficha_gestor")

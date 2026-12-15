"""Troca de clientes entre lojas: Coordenador, Regional e Admin transferem; a Diretoria só acompanha.
As regras ficam em core/metricas.py (motivo_bloqueio) e em Administração → Status (Permite transferir)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core.comum import PCT, cabecalho, campanhas_visiveis, escopo_clientes, passagens_escopo, repo, usuario
from core.metricas import (LOJA_COLS, MAX_TRANSFERENCIAS, antes_depois, medir, motivo_bloqueio, passagens,
                           regra_transferir)
from core.repo import NAO_TRABALHADO, agora

MOTIVOS = ["Loja sem capacidade de atender", "Loja mais próxima do cliente", "Nova abordagem (outro consultor)",
           "Loja com melhor conversão", "Redistribuição de base parada"]
DIAS_PARADO = 5
TODAS = "__todas__"


def pagina():
    r = repo()
    u = usuario()
    pode = u.get("perfil") in ("COORDENADOR", "REGIONAL", "ADMIN")
    cabecalho("Transferir clientes" if pode else "Transferências de clientes")
    avisos = st.container()  # lugar fixo: se a mensagem empurrasse as abas, a tela voltaria para a primeira aba
    if msg := st.session_state.pop("msg_transf", None):
        avisos.success(msg, icon="✅")
    if msg := st.session_state.pop("msg_transf_aviso", None):
        avisos.warning(msg)
    nomes = (["Transferir"] if pode else []) + ["Acompanhamento", "Histórico", "O que pode ser transferido"]
    abas = dict(zip(nomes, st.tabs(nomes)))
    if pode:
        with abas["Transferir"]:
            _transferir(r, u)
    with abas["Acompanhamento"]:
        _acompanhamento(r, u)
    with abas["Histórico"]:
        _historico(r, u, pode)
    with abas["O que pode ser transferido"]:
        _regras(r)


def _lojas_destino(r, u: dict, id_camp: str) -> pd.DataFrame:
    """Lojas do escopo com login ativo (sem login ninguém atenderia o cliente). Se a hierarquia mudou entre
    as bases, vale a da base escolhida e, depois, a da carga mais recente."""
    c = r.tabela("clientes")[["id_campanha"] + LOJA_COLS].drop_duplicates()
    c = c.assign(_p=c["id_campanha"].eq(id_camp)).sort_values(["_p", "id_campanha"], ascending=False)
    c = escopo_clientes(c.drop_duplicates("loja_cod"), u)
    us = r.tabela("usuarios")
    com_login = us.loc[(us["perfil"] == "LOJA") & (us["ativo"] == "S"), "escopo"]
    return c[c["loja_cod"].isin(com_login)].sort_values("loja_cod").set_index("loja_cod", drop=False)


def _transferir(r, u: dict) -> None:
    pas = passagens_escopo(r, u)
    pas = pas[pas["atual"]]
    camps = campanhas_visiveis(r, pas)
    if camps.empty:
        st.info("Nenhuma base ativa no momento.")
        return
    versao = st.session_state.setdefault("versao_transf", 0)  # muda depois de confirmar: limpa a seleção

    st.markdown("##### 1. Escolha os clientes")
    f = st.columns([2, 2, 2])
    rot = {c.id_campanha: f"{c.nome} · {c.data_carga[:10]}" for c in camps.itertuples()}
    id_camp = f[0].selectbox("Base / campanha", list(rot), format_func=rot.get, key="tr_camp")
    status = r.tabela("status")
    est = medir(pas[pas["id_campanha"] == id_camp], r.tabela("tratativas"), status)[0]
    lojas = est[["loja_cod", "loja_nome"]].drop_duplicates("loja_cod").sort_values("loja_cod")
    nome_loja = dict(zip(lojas["loja_cod"], lojas["loja_cod"] + " – " + lojas["loja_nome"]))
    origem = f[1].multiselect("Loja de origem", list(nome_loja), format_func=nome_loja.get, key="tr_origem",
                              placeholder="Escolha de onde os clientes saem")
    if not origem:
        st.info("Escolha a **loja de origem** para ver os clientes que podem ser transferidos.")
        return
    est = est[est["loja_cod"].isin(origem)]
    est = est.assign(bloqueio=motivo_bloqueio(est, status))
    livres, presos = est[est["bloqueio"] == ""], est[est["bloqueio"] != ""]
    qtd = livres["status_atual"].value_counts()
    sts = f[2].multiselect("Status atual", list(qtd.index), format_func=lambda s: f"{s} ({qtd.get(s, 0)})",
                           key=f"tr_status_{'_'.join(origem)}", placeholder="Todos os liberados")
    if not presos.empty:
        partes = " · ".join(f"{n} {k}" for k, n in presos["bloqueio"].value_counts().items())
        st.caption(f"🔒 **{len(presos)} não podem ser transferidos:** {partes}")
    vis = livres[livres["status_atual"].isin(sts)] if sts else livres
    vis = vis.sort_values(["loja_cod", "tentativas", "nome"]).reset_index(drop=True)
    if vis.empty:
        st.info("Nenhum cliente liberado com esses filtros.")
        return

    modo = st.radio("Como selecionar", ["Marcar na lista", "Por quantidade", f"Todos os {len(vis)} da lista"],
                    horizontal=True, key="tr_modo")
    tab = pd.DataFrame({
        "loja": vis["loja_cod"] + " – " + vis["loja_nome"], "nome": vis["nome"], "documento": vis["documento"],
        "status": vis["status_atual"], "tentativas": vis["tentativas"], "ultima": vis["ultima_tratativa"].str[:16],
        "retorno": vis["data_retorno"],
    })
    cfg = {"loja": "Loja atual", "nome": "Cliente", "documento": "CPF", "status": "Status atual",
           "tentativas": st.column_config.NumberColumn("Tent.", width="small"), "ultima": "Última tratativa",
           "retorno": "Retorno (vencido)"}
    alt = min(38 + 35 * len(tab), 330)
    if modo == "Marcar na lista":
        st.caption("Marque a caixa no começo da linha. A caixa do cabeçalho marca todos.")
        # a seleção é por posição: a chave muda com a lista, para nunca apontar para outro cliente
        sel = st.dataframe(tab, hide_index=True, width="stretch", height=alt, column_config=cfg,
                           on_select="rerun", selection_mode="multi-row",
                           key=f"tr_sel_{versao}_{hash(tuple(vis['id_cliente']))}")
        esc = vis.iloc[[i for i in sel.selection.rows if i < len(vis)]]
    else:
        n = len(vis)
        if modo == "Por quantidade":
            n = st.number_input("Quantos clientes (na ordem da lista: menos tentativas primeiro)", 1, len(vis),
                                min(10, len(vis)), key=f"tr_qtd_{versao}_{len(vis)}")
        esc = vis.head(int(n))
        st.dataframe(tab.head(int(n)), hide_index=True, width="stretch", height=alt, column_config=cfg)

    st.markdown("##### 2. Para onde e por quê")
    dest = _lojas_destino(r, u, id_camp)
    if len(origem) == 1:
        dest = dest[dest["loja_cod"] != origem[0]]
    carteira = pas[pas["id_campanha"] == id_camp]["loja_cod"].value_counts()
    g = st.columns([2, 2, 2])
    para = g[0].multiselect(
        "Loja de destino", dest["loja_cod"].tolist(), key=f"tr_dest_{versao}", placeholder="Uma ou mais lojas",
        format_func=lambda c: f"{c} – {dest.at[c, 'loja_nome']} ({carteira.get(c, 0)} clientes)",
        help="Com mais de uma loja, os clientes são divididos em partes iguais.")
    motivo = g[1].selectbox("Motivo", MOTIVOS, index=None, key=f"tr_motivo_{versao}", placeholder="Escolha o motivo",
                            help="Usado para comparar depois qual estratégia deu mais resultado.")
    obs = g[2].text_input("Observação (opcional)", key=f"tr_obs_{versao}", max_chars=200)

    if esc.empty or not para or not motivo:
        falta = [t for t, ok in (("clientes", not esc.empty), ("loja de destino", para), ("motivo", motivo)) if not ok]
        st.info("Falta escolher: **" + ", ".join(falta) + "**.")
        return
    pares = _dividir(esc, para)
    if not pares:
        st.warning("Os clientes escolhidos já estão na loja de destino.")
        return

    st.markdown("##### 3. Confira e confirme")
    res = esc[["id_cliente", "loja_cod", "status_atual"]].assign(destino=esc["id_cliente"].map(dict(pares)))
    res = res[res["destino"].notna()]
    res = res.groupby(["loja_cod", "destino", "status_atual"]).size().rename("clientes").reset_index()
    todas = nome_loja | {c: f"{c} – {dest.at[c, 'loja_nome']}" for c in para}
    res["loja_cod"], res["destino"] = res["loja_cod"].map(todas), res["destino"].map(todas)
    st.dataframe(res, hide_index=True, width="stretch", column_config={
        "loja_cod": "Sai da loja", "destino": "Vai para a loja", "status_atual": "Status na saída",
        "clientes": st.column_config.NumberColumn("Clientes")})
    st.caption("Na loja nova o cliente aparece como **Recebido (a trabalhar)**, com o histórico anterior. O trabalho "
               "já feito continua contando para a loja de origem. Dá para desfazer enquanto a loja nova não registrar "
               "nada.")
    if st.button(f"Confirmar transferência de {len(pares)} cliente(s)", type="primary", key=f"tr_ok_{versao}"):
        destinos = {c: dest.loc[c, LOJA_COLS].to_dict() for c in para}
        with st.spinner("Gravando..."):
            ok, nao = r.transferir([(i, destinos[c]) for i, c in pares], motivo, obs or "", u)
        st.session_state["versao_transf"] = versao + 1
        if ok:
            st.session_state["msg_transf"] = f"{ok} cliente(s) transferido(s). As lojas já veem a mudança."
        if nao:
            st.session_state["msg_transf_aviso"] = (f"{nao} cliente(s) não foram transferidos: a situação deles mudou "
                                                    "enquanto você escolhia. Confira a lista de novo.")
        st.rerun()


def _dividir(esc: pd.DataFrame, para: list[str]) -> list[tuple[str, str]]:
    """Divide em partes iguais entre as lojas, pulando a loja em que o cliente já está."""
    total = dict.fromkeys(para, 0)
    pares = []
    for i, atual in zip(esc["id_cliente"], esc["loja_cod"]):
        opcoes = [c for c in para if c != atual]
        if opcoes:
            c = min(opcoes, key=total.get)
            total[c] += 1
            pares.append((i, c))
    return pares


def _pares_escopo(r, u: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(passagens, registros) dos clientes transferidos em que a origem ou o destino é do escopo do login.
    Vem a história inteira do cliente: o antes pode ser de uma loja de outra coordenação."""
    t = r.tabela("transferencias")
    cli = r.tabela("clientes")
    pas = passagens(cli[cli["id_cliente"].isin(t["id_cliente"])], t)
    pas = pas[pas["id_cliente"].isin(escopo_clientes(pas, u)["id_cliente"])]
    return medir(pas, r.tabela("tratativas"), r.tabela("status"))


def _pct(num, den) -> float:
    return float(num) / float(den) if den else 0.0


def _resumo(p: pd.DataFrame, por: str) -> pd.DataFrame:
    g = p.groupby(por).agg(clientes=("id_cliente", "size"), trab_ant=("trab_ant", "mean"), cont_ant=("cont_ant", "mean"),
                           trab_dep=("trab_dep", "mean"), cont_dep=("cont_dep", "mean"), vendas=("venda_dep", "sum"),
                           pct_venda=("venda_dep", "mean"), dias=("dias_1a_dep", "mean"), parados=("parado", "sum"))
    return g.sort_values("clientes", ascending=False).reset_index()


CFG_RESUMO = {
    "clientes": st.column_config.NumberColumn("Transferidos"),
    "trab_ant": st.column_config.NumberColumn("Antes: % trabalhado", format="percent"),
    "cont_ant": st.column_config.NumberColumn("Antes: % contato", format="percent"),
    "trab_dep": st.column_config.NumberColumn("Depois: % trabalhado", format="percent"),
    "cont_dep": st.column_config.NumberColumn("Depois: % contato", format="percent"),
    "vendas": st.column_config.NumberColumn("Vendas depois"), "pct_venda": st.column_config.NumberColumn(
        "% venda", format="percent"),
    "dias": st.column_config.NumberColumn("Dias até 1º contato", format="%.1f"),
    "parados": st.column_config.NumberColumn(f"Parados {DIAS_PARADO}+ dias"),
}


def _acompanhamento(r, u: dict) -> None:
    pas, ev = _pares_escopo(r, u)
    if pas.empty or not (pas["n"] > 0).any():
        st.info("Nenhuma transferência feita ainda. Os resultados de antes e depois aparecem aqui.")
        return
    camps = r.tabela("campanhas")
    f = st.columns([2, 1, 1])
    nomes = {TODAS: "Todas as bases"} | {c.id_campanha: c.nome for c in camps.itertuples()
                                         if c.id_campanha in set(pas["id_campanha"])}
    camp = f[0].selectbox("Base / campanha", list(nomes), format_func=nomes.get, key="ac_camp")
    prazos = {0: "Todo o período", 7: "Primeiros 7 dias", 15: "Primeiros 15 dias", 30: "Primeiros 30 dias"}
    prazo = f[1].selectbox("Comparar", list(prazos), format_func=prazos.get, key="ac_prazo",
                           help="Compara prazos iguais: conta só os primeiros dias de cada loja com o cliente, e só "
                                "os clientes que já completaram esse prazo nas duas.")
    motivo = f[2].multiselect("Motivo", sorted(pas.loc[pas["n"] > 0, "motivo"].unique()), key="ac_motivo",
                              placeholder="Todos")
    if camp != TODAS:
        pas = pas[pas["id_campanha"] == camp]
    p = antes_depois(pas, ev, camps, r.tabela("status"), prazo)
    if motivo:
        p = p[p["motivo"].isin(motivo)]
    if p.empty:
        st.info("Nenhuma transferência com esses filtros" + (f" completou {prazo} dias nas duas lojas." if prazo else "."))
        return
    p["parado"] = p["atual"] & ~p["trab_dep"] & (p["dias_dep"] >= DIAS_PARADO)

    n = len(p)
    c = st.columns(5)
    c[0].metric("Transferências", n)
    c[1].metric("Já trabalhados na loja nova", f"{p['trab_dep'].mean():.0%}", f"{int(p['trab_dep'].sum())} clientes",
                delta_color="off", delta_arrow="off")
    d1 = p["dias_1a_dep"].mean()
    c[2].metric("Dias até o 1º contato", "–" if pd.isna(d1) else f"{d1:.1f}".replace(".", ","), "após a transferência",
                delta_color="off", delta_arrow="off")
    c[3].metric("Vendas após a troca", int(p["venda_dep"].sum()), f"{p['venda_dep'].mean():.1%} dos transferidos"
                .replace(".", ","), delta_color="off", delta_arrow="off")
    c[4].metric(f"Parados há {DIAS_PARADO}+ dias", int(p["parado"].sum()), "sem registro da loja nova",
                delta_color="off", delta_arrow="off")

    st.markdown("##### Antes × depois da transferência")
    linhas = []
    for rotulo, s in (("Antes (loja de origem)", "ant"), ("Depois (loja de destino)", "dep")):
        trab = p[f"trab_{s}"].sum()
        linhas.append({"quando": rotulo, "clientes": n, "dias": p[f"dias_{s}"].mean(), "trab": int(trab),
                       "pct_trab": _pct(trab, n), "tent": _pct(p[f"tent_{s}"].sum(), trab),
                       "pct_cont": _pct(p[f"cont_{s}"].sum(), n),
                       "vendas": str(int(p["venda_dep"].sum())) if s == "dep" else "–"})
    st.dataframe(pd.DataFrame(linhas), hide_index=True, width="stretch", column_config={
        "quando": "Período", "clientes": st.column_config.NumberColumn("Clientes"),
        "dias": st.column_config.NumberColumn("Dias com o cliente (média)", format="%.1f"),
        "trab": st.column_config.NumberColumn("Trabalhados"), "pct_trab": st.column_config.NumberColumn(
            "% trabalhado", format="percent"),
        "tent": st.column_config.NumberColumn("Tentativas por trabalhado", format="%.1f"),
        "pct_cont": st.column_config.NumberColumn("% com contato", format="percent"),
        "vendas": st.column_config.TextColumn("Vendas", help="Cliente fechado não é transferido, por isso não "
                                                               "há venda antes.")})

    p["destino"] = p["loja_cod"] + " – " + p["loja_nome"]
    p["origem"] = p["recebido_cod"] + " – " + p["recebido_nome"]
    visoes = {"Por motivo": "motivo", "Por status na saída": "status_saida", "Por loja de destino": "destino",
              "Por loja de origem": "origem", "Por coordenação": "coordenador"}
    abas = st.tabs(list(visoes) + ["Valeu a pena?", "Cliente a cliente"])
    for aba, col in zip(abas, visoes.values()):
        with aba:
            st.dataframe(_resumo(p, col), hide_index=True, width="stretch", column_config=CFG_RESUMO | {
                "motivo": "Motivo", "status_saida": "Status na saída", "destino": "Loja de destino",
                "origem": "Loja de origem", "coordenador": "Coordenação de destino"})
    with abas[-2]:
        _valeu_a_pena(r, p, prazo)
    with abas[-1]:
        st.dataframe(p.sort_values("inicio", ascending=False)[
            ["inicio", "nome", "origem", "status_saida", "tent_ant", "destino", "status_atual", "tent_dep", "motivo"]],
            hide_index=True, width="stretch", height=420, column_config={
                "inicio": "Transferido em", "nome": "Cliente", "origem": "De", "status_saida": "Status na saída",
                "tent_ant": st.column_config.NumberColumn("Tent. antes"), "destino": "Para",
                "status_atual": "Último status na loja nova", "tent_dep": st.column_config.NumberColumn("Tent. depois"),
                "motivo": "Motivo"})


def _valeu_a_pena(r, p: pd.DataFrame, prazo: int) -> None:
    """Não trabalhados que foram transferidos × não trabalhados que ficaram na mesma loja, no mesmo período."""
    if prazo:
        st.info("Escolha **Todo o período** em *Comparar* para ver esta análise.")
        return
    t = p[(p["status_saida"] == NAO_TRABALHADO) & (p["n"] == 1)]
    if t.empty:
        st.info("Esta análise usa os clientes transferidos como NAO TRABALHADO. Ainda não há nenhum.")
        return
    corte = t.groupby(["id_campanha", "recebido_cod"])["inicio"].min().rename("corte").reset_index()
    cli, trat, transf = r.tabela("clientes"), r.tabela("tratativas"), r.tabela("transferencias")
    fica = cli[~cli["id_cliente"].isin(transf["id_cliente"])].merge(
        corte, left_on=["id_campanha", "loja_cod"], right_on=["id_campanha", "recebido_cod"])
    ev = trat.merge(fica[["id_cliente", "corte"]], on="id_cliente")
    fica = fica[~fica["id_cliente"].isin(ev.loc[ev["data_hora"] <= ev["corte"], "id_cliente"])]
    fica = medir(passagens(fica[cli.columns], transf), trat, r.tabela("status"))[0]
    linhas = [("Transferidos", len(t), t["trab_dep"].sum(), t["cont_dep"].sum(), t["venda_dep"].sum()),
              ("Ficaram na loja de origem", len(fica), fica["trabalhado"].sum(), fica["teve_contato"].sum(),
               fica["convertido"].sum())]
    st.caption("Compara clientes que ninguém tinha trabalhado: os transferidos e os que ficaram na mesma loja de "
               "origem, contando só o que aconteceu depois da transferência.")
    st.dataframe(pd.DataFrame([{"grupo": g, "clientes": n, "pct_trab": _pct(a, n), "pct_cont": _pct(b, n),
                                "vendas": int(v), "pct_venda": _pct(v, n)} for g, n, a, b, v in linhas]),
                 hide_index=True, width="stretch", column_config={
                     "grupo": "Clientes não trabalhados", "clientes": st.column_config.NumberColumn("Clientes"),
                     "pct_trab": st.column_config.NumberColumn("% trabalhado depois", format="percent"),
                     "pct_cont": st.column_config.NumberColumn("% com contato", format="percent"),
                     "vendas": st.column_config.NumberColumn("Vendas"),
                     "pct_venda": st.column_config.NumberColumn("% venda", format="percent")})
    st.caption("É um indicativo, não uma prova: quem transfere escolhe os clientes, e os grupos podem ser diferentes.")


def _historico(r, u: dict, pode: bool) -> None:
    pas, _ = _pares_escopo(r, u)
    t = r.tabela("transferencias")
    t = t[t["id_cliente"].isin(pas["id_cliente"])] if not pas.empty else t.iloc[:0]
    if t.empty:
        st.info("Nenhuma transferência feita ainda.")
        return
    desfeitas = set(t["desfaz"]) - {""}
    v = t[t["desfaz"] == ""].sort_values("data_hora", ascending=False).reset_index(drop=True)
    livres = set(pas.loc[pas["atual"] & pas["ultima_tratativa"].eq(""), "id_transf"])
    nomes = dict(zip(pas["id_cliente"], pas["nome"]))

    def situacao(i: str) -> str:
        return "Desfeita" if i in desfeitas else "Aguardando a loja nova" if i in livres else "Em vigor"

    v["situacao"] = v["id_transf"].map(situacao)
    v["nome"] = v["id_cliente"].map(nomes)
    v["de"], v["para"] = v["origem_cod"] + " – " + v["origem_nome"], v["destino_cod"] + " – " + v["destino_nome"]
    if pode:
        st.caption("Para **desfazer**, marque as linhas com situação *Aguardando a loja nova*. O cliente volta para a "
                   "loja de origem com o status que tinha.")
    sel = st.dataframe(
        v[["data_hora", "nome", "de", "para", "status_saida", "situacao", "motivo", "usuario", "observacao"]],
        hide_index=True, width="stretch", height=min(38 + 35 * len(v), 460),
        on_select="rerun" if pode else "ignore", selection_mode="multi-row",
        key=f"hist_{len(t)}" if pode else None,
        column_config={"data_hora": "Quando", "nome": "Cliente", "de": "De", "para": "Para",
                       "status_saida": "Status na saída", "motivo": "Motivo", "observacao": "Observação",
                       "usuario": "Quem fez", "situacao": "Situação"})
    if not pode:
        return
    marc = v.iloc[[i for i in sel.selection.rows if i < len(v)]]
    ok = marc[marc["situacao"] == "Aguardando a loja nova"]
    if len(marc) > len(ok):
        st.warning(f"{len(marc) - len(ok)} linha(s) marcada(s) não podem ser desfeitas: a loja nova já registrou "
                   "trabalho ou a transferência já foi desfeita.")
    if st.button(f"Desfazer {len(ok)} transferência(s)", disabled=ok.empty, key="hist_desfazer"):
        feitas, nao = r.desfazer_transferencias(ok["id_transf"].tolist(), u)
        if feitas:
            st.session_state["msg_transf"] = f"{feitas} transferência(s) desfeita(s)."
        if nao:
            st.session_state["msg_transf_aviso"] = (f"{nao} não foram desfeitas: a loja nova já registrou trabalho "
                                                    "ou a loja é de outra coordenação.")
        st.rerun()


def _regras(r) -> None:
    status = r.tabela("status")
    ativos = status[status["ativo"] == "S"].assign(o=lambda d: pd.to_numeric(d["ordem"], errors="coerce"))
    regra = regra_transferir(status)
    texto = {"S": "✅ Sim", "N": "❌ Não", "V": "⏳ Só com o retorno vencido"}
    tab = pd.DataFrame([{"status": NAO_TRABALHADO, "pode": texto["S"]}] + [
        {"status": s, "pode": texto[regra[s]]} for s in ativos.sort_values("o")["status"]])
    st.dataframe(tab, hide_index=True, width="stretch", height=38 + 35 * len(tab),
                 column_config={"status": "Status atual do cliente", "pode": "Pode ser transferido?"})
    st.markdown(f"""
- **Coordenador** transfere entre as lojas da sua coordenação; **Regional**, entre as lojas da sua regional.
- Cada cliente pode ser transferido no máximo **{MAX_TRANSFERENCIAS} vezes** em cada base.
- Só aparecem como destino as lojas com login ativo no sistema.
""")
    st.caption(f"Regra consultada em {agora():%d/%m/%Y %H:%M}. Quem altera é a Monitoria, em Administração → Status.")

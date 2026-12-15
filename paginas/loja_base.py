"""Página da loja: lista de clientes e registro das tratativas."""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from core.comum import cabecalho, escolher_campanha, passagens_escopo, repo, usuario
from core.metricas import PROXIMO_MES, expandir_extras, medir, ultima_observacao
from core.repo import NAO_TRABALHADO, extras_para_dict

FILAS = {
    "Todos": lambda e: e,
    "Não trabalhados": lambda e: e[~e["trabalhado"] & e["grupo"].ne(PROXIMO_MES)],
    "Recebidos": lambda e: e[e["n"].gt(0) & ~e["trabalhado"]],
    "Retornos de hoje e vencidos": lambda e: e[e["retorno_hoje"] | e["retorno_vencido"]],
    "Em andamento": lambda e: e[e["trabalhado"] & ~e["final"] & e["grupo"].ne(PROXIMO_MES)],
    "Próximo mês": lambda e: e[e["grupo"].eq(PROXIMO_MES)],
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

    cli = passagens_escopo(r, u)
    cli = cli[cli["atual"]]
    id_camp = escolher_campanha(r, cli, "camp_loja")
    if not id_camp:
        return
    cli = cli[cli["id_campanha"] == id_camp]

    consultor = campo_consultor(r, cli["loja_cod"].iat[0] if not cli.empty else u.get("escopo", ""))

    status = r.tabela("status")
    ativos = status[status["ativo"] == "S"].assign(o=lambda d: pd.to_numeric(d["ordem"], errors="coerce"))
    ativos = ativos.sort_values("o")
    exige = set(ativos.loc[ativos["exige_retorno"] == "S", "status"])
    est = medir(cli, r.tabela("tratativas"), status)[0]

    c = st.columns(4)
    c[0].metric("Clientes", len(est))
    c[1].metric("Não trabalhados", int((~est["trabalhado"]).sum()),
                help="Inclui os clientes marcados para o próximo mês sem ligação antes: eles não contam como "
                     "trabalhados.")
    c[2].metric("Retornos para hoje", int(est["retorno_hoje"].sum()))
    c[3].metric("Retornos vencidos", int(est["retorno_vencido"].sum()))

    f1, f2 = st.columns([3, 1])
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

    versao = st.session_state.setdefault("versao_editor", 0)
    vis, novos = _congelar_lista(est, vis, (id_camp, fila, busca, versao))
    if novos:
        c1, c2 = st.columns([4, 1])
        c1.info(f"{novos} cliente(s) entraram nesta lista agora. Salve o que já preencheu e clique em "
                "**Atualizar lista** para vê-los.")
        if c2.button("Atualizar lista", width="stretch"):
            st.session_state["versao_editor"] += 1
            st.rerun()
    if (rec := int((est["n"].gt(0) & ~est["trabalhado"]).sum())) and fila != "Recebidos":
        st.info(f"Sua loja recebeu **{rec}** cliente(s) de outra loja que ainda não foram trabalhados. "
                "Veja na lista **Recebidos**.", icon="🔁")

    st.caption(f"{len(vis)} clientes nesta lista. Para tabular, clique no **Status** do cliente e troque. "
               "Ligou de novo e o status é o mesmo? Marque **Nova tent.** A **Observação** mostra a última "
               "registrada: escreva por cima para uma nova. Depois clique em **Salvar tratativas** "
               "(em cima ou embaixo da tabela): cada linha salva conta como uma tentativa.")

    def _iso(s: pd.Series) -> pd.Series:  # data (ou vazio) -> "AAAA-MM-DD" (ou "")
        return pd.to_datetime(s, errors="coerce").dt.strftime("%Y-%m-%d").fillna("")

    tabela = pd.DataFrame({
        "id_cliente": vis["id_cliente"],
        "nome": vis["nome"],
        "documento": vis["documento"],
        "telefone1": vis["telefone1"],
        "telefone2": vis["telefone2"],
        "telefone3": vis["telefone3"],
        "status": vis["status_atual"],
        "recebido": (vis["recebido_cod"] + " em " + pd.to_datetime(vis["inicio"], errors="coerce")
                     .dt.strftime("%d/%m/%Y").fillna("")).where(vis["n"] > 0, ""),
        "repetir": False,
        "obs": vis["id_cliente"].map(ultima_observacao(r.tabela("tratativas"), vis["id_cliente"])).fillna(""),
        "retorno": pd.to_datetime(vis["data_retorno"], format="%Y-%m-%d", errors="coerce"),
        "tentativas": vis["tentativas"],
        "ultima": vis["ultima_tratativa"].str[:16],
        "ult_consultor": vis["consultor"].map(
            lambda c, n=r.nomes_consultores(): f"{c} – {n[c]}" if c in n else c),
    }).reset_index(drop=True)
    tabela["status"] = tabela["status"].astype("object")
    for col in ["telefone2", "telefone3", "recebido"]:
        if (tabela[col] == "").all():
            tabela = tabela.drop(columns=col)
    # colunas a mais da base (produto, margem...): só leitura, depois dos campos de tabulação
    extras = expandir_extras(vis.reset_index(drop=True), reservados=tabela.columns)
    tabela = pd.concat([tabela, extras], axis=1)
    original = tabela.copy()
    # opções: ativos + o que já aparece na lista (NÃO TRABALHADO, status desativado), só para exibir
    opcoes = ativos["status"].tolist()
    opcoes = [NAO_TRABALHADO] + opcoes + sorted(set(tabela["status"]) - set(opcoes) - {NAO_TRABALHADO})

    aviso = st.container()  # mensagens do salvar aparecem aqui, em cima da tabela (base longa: ninguém rola até o fim)
    with st.form("form_tratativas", border=False):
        salvar_topo = st.form_submit_button("Salvar tratativas", type="primary", key="salvar_topo")
        editado = st.data_editor(
            tabela,
            key=f"ed_{id_camp}_{fila}_{versao}",
            hide_index=True,
            width="stretch",
            height=min(38 + 35 * len(tabela), 560),
            column_order=[c for c in ["nome", "documento", "telefone1", "telefone2", "telefone3", "status",
                                      "recebido", "repetir", "obs", "retorno"] if c in tabela.columns]
                         + ["ult_consultor", "ultima"] + list(extras.columns) + ["tentativas"],
            disabled=[c for c in tabela.columns if c not in ("status", "repetir", "obs", "retorno")],
            column_config={
                "nome": st.column_config.TextColumn("Cliente", width="medium"),
                "documento": "CPF",
                "telefone1": "Telefone 1",
                "telefone2": "Telefone 2",
                "telefone3": "Telefone 3",
                "status": st.column_config.SelectboxColumn(
                    "Status", options=opcoes, width="medium", required=True,
                    help="Status atual do cliente. Para tabular, clique e escolha o novo status."),
                "recebido": st.column_config.TextColumn(
                    "Recebido da loja", help="Loja de onde o cliente veio e quando. O histórico "
                    "anterior está na ficha do cliente, embaixo da tabela."),
                "repetir": st.column_config.CheckboxColumn(
                    "Nova tent.", width="small",
                    help="Marque para registrar outra tentativa com o MESMO status "
                         "(ex.: ligou de novo e continuou sem contato)."),
                "obs": st.column_config.TextColumn(
                    "Observação", width="medium", max_chars=300,
                    help="Mostra a última observação registrada. Para registrar uma nova, escreva por cima e salve."),
                "retorno": st.column_config.DateColumn(
                    "Retornar em", format="DD/MM/YYYY", width="small",
                    help="Clique para abrir o calendário. Obrigatório para agendamento, negociação e retorno."),
                "tentativas": st.column_config.NumberColumn("Tent.", width="small"),
                "ultima": "Última tratativa",
                "ult_consultor": st.column_config.TextColumn(
                    "Último consultor", width="medium",
                    help="Quem salvou a última tratativa deste cliente (código – nome do cadastro)."),
            },
        )
        salvar = st.form_submit_button("Salvar tratativas", type="primary", key="salvar_fim") or salvar_topo

    if salvar:
        ed = editado.fillna({"obs": "", "status": ""})
        ed["obs"] = ed["obs"].astype(str).str.strip()
        ed["obs_nova"] = ed["obs"] != original["obs"].astype(str).str.strip()
        ed["retorno"] = _iso(ed["retorno"])
        mudou = ((ed["status"] != original["status"]) | ed["repetir"].fillna(False).astype(bool)
                 | ed["obs_nova"] | (ed["retorno"] != _iso(original["retorno"])))
        feitos = ed[mudou].copy()
        # cliente transferido enquanto a pessoa preenchia: não grava na loja errada, salva os demais
        sairam = feitos[~feitos["id_cliente"].isin(est["id_cliente"])]
        feitos = feitos[feitos["id_cliente"].isin(est["id_cliente"])].copy()
        feitos["data"] = pd.to_datetime(feitos["retorno"], format="%Y-%m-%d", errors="coerce")
        validos = set(ativos["status"])

        def _nomes(df):
            return ", ".join(df["nome"].head(5)) + ("..." if len(df) > 5 else "")

        sem_status = feitos[~feitos["status"].isin(validos)]
        sem_data = feitos[feitos["status"].isin(exige) & feitos["data"].isna()]
        # data passada só é barrada se a pessoa MUDOU a data ou o status; só incluir observação/nova tentativa
        # num cliente com retorno vencido mantém a data que já estava
        data_mexida = ((ed["retorno"] != _iso(original["retorno"])) | (ed["status"] != original["status"])).loc[feitos.index]
        data_ruim = feitos[feitos["status"].isin(exige) & feitos["data"].notna() & data_mexida
                           & (feitos["data"] < pd.Timestamp(date.today()))]
        if feitos.empty and not sairam.empty:
            aviso.error("**Nada foi salvo.** Transferido(s) para outra loja: " + _nomes(sairam))
        elif feitos.empty:
            aviso.warning("Nenhuma alteração. Troque o **Status** do cliente (ou marque **Nova tent.**) "
                          "e salve de novo.")
        elif not consultor:
            aviso.error("Informe na barra lateral o **código do consultor** (só números) antes de salvar.")
        elif not sem_status.empty:
            aviso.error("**Nada foi salvo.** Escolha um status válido para: " + _nomes(sem_status))
        elif not data_ruim.empty:
            aviso.error("**Nada foi salvo.** A data de retorno escolhida já passou. Escolha de hoje em diante "
                        "para: " + _nomes(data_ruim))
        elif not sem_data.empty:
            aviso.error("**Nada foi salvo.** Estes clientes estão com status que exige data de retorno: "
                        + _nomes(sem_data))
        else:
            linhas = [{
                "id_cliente": row.id_cliente, "id_campanha": id_camp, "loja_cod": u["escopo"]
                if u.get("perfil") == "LOJA" else cli.loc[cli["id_cliente"] == row.id_cliente, "loja_cod"].iat[0],
                "status": row.status, "observacao": row.obs if row.obs_nova else "",
                "data_retorno": "" if row.status not in exige or pd.isna(row.data)
                else row.data.strftime("%Y-%m-%d"),
            } for row in feitos.itertuples()]
            n = r.registrar_tratativas(linhas, usuario=u["login"], consultor=consultor)
            st.session_state["versao_editor"] = versao + 1
            st.session_state["msg_ok"] = f"{n} tratativa(s) registrada(s)."
            if not sairam.empty:
                st.session_state["msg_sairam"] = ("Não salvo, porque foi transferido para outra loja: "
                                                  + _nomes(sairam))
            st.rerun()

    if msg := st.session_state.pop("msg_ok", None):
        st.toast(msg, icon="✅")
    if msg := st.session_state.pop("msg_sairam", None):
        aviso.warning(msg)

    st.divider()
    ficha_cliente(r, est, vis)


def _congelar_lista(est: pd.DataFrame, vis: pd.DataFrame, chave: tuple) -> tuple[pd.DataFrame, int]:
    """Mantém os mesmos clientes na mesma ordem até salvar, trocar o filtro ou atualizar a lista.
    O st.data_editor guarda as edições pela POSIÇÃO da linha: se a lista mudasse de ordem enquanto a pessoa
    digita (outro consultor salvou, cliente transferido), a edição cairia em outro cliente.
    Os valores continuam atualizados. Devolve (lista, quantos clientes novos ficaram de fora)."""
    foto = st.session_state.get("foto_lista")
    if not foto or foto["chave"] != chave:
        st.session_state["foto_lista"] = {"chave": chave, "linhas": vis}
        return vis, 0
    ids = foto["linhas"]["id_cliente"]
    sumiu = foto["linhas"][~ids.isin(est["id_cliente"])]
    lista = pd.concat([est[est["id_cliente"].isin(ids)], sumiu]).set_index("id_cliente", drop=False)
    lista.index.name = None
    return lista.loc[ids.tolist()], int((~vis["id_cliente"].isin(ids)).sum())


def ficha_cliente(r, est: pd.DataFrame, vis: pd.DataFrame, chave: str = "ficha") -> None:
    """Dados do cliente (inclusive colunas extras) e histórico de tratativas."""
    st.subheader("Ficha do cliente")
    opcoes = vis["id_cliente"].tolist()
    nomes = dict(zip(vis["id_cliente"], vis["nome"] + "  ·  " + vis["documento"]))
    escolhido = st.selectbox("Cliente", opcoes, format_func=nomes.get, index=None, key=chave,
                             placeholder="Escolha um cliente para ver dados e histórico")
    if escolhido:
        reg = est[est["id_cliente"] == escolhido].iloc[0]
        a, b = st.columns([1, 2])
        with a:
            dados = {"Cliente": reg["nome"], "CPF": reg["documento"], "Telefone 1": reg["telefone1"],
                     "Telefone 2": reg["telefone2"], "Telefone 3": reg["telefone3"],
                     "Status atual": reg["status_atual"]}
            if reg["n"]:
                dados |= {"Recebido da loja": f"{reg['recebido_cod']} – {reg['recebido_nome']}",
                          "Recebido em": reg["inicio"][:16], "Status na saída": reg["status_saida"],
                          "Motivo da troca": reg["motivo"]}
            dados.update(extras_para_dict(reg["extras"]))
            st.dataframe(pd.Series({k: v for k, v in dados.items() if v not in ("", None)}, name="valor"),
                         width="stretch")
        with b:
            hist = r.tabela("tratativas")
            hist = hist[hist["id_cliente"] == escolhido].sort_values("data_hora", ascending=False)
            if hist.empty:
                st.info("Nenhuma tratativa registrada ainda.")
            else:
                nomes = r.nomes_consultores()
                hist["consultor"] = hist["consultor"].map(lambda c: f"{c} – {nomes[c]}" if c in nomes else c)
                st.dataframe(
                    hist[["data_hora", "loja_cod", "status", "observacao", "data_retorno", "consultor"]],
                    hide_index=True, width="stretch",
                    column_config={"data_hora": "Quando", "loja_cod": "Loja", "status": "Status", "observacao": "Observação",
                                   "data_retorno": "Retorno", "consultor": "Consultor"},
                )

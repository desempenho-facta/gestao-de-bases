"""Administração: campanhas, usuários, status e sistema."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core.comum import cabecalho, repo, usuario
from core.metricas import PROXIMO_MES, para_excel, regra_transferir
from core.storage import TABELAS

TRANSFERIR = {"S": "Sim", "N": "Não", "V": "Só com retorno vencido"}
PERFIS = ["LOJA", "COORDENADOR", "REGIONAL", "DIRETORIA", "ADMIN"]


def pagina():
    r = repo()
    cabecalho("Administração")
    if r.senha_admin_padrao:
        st.warning("O login **admin** está com a senha inicial. Troque na aba **Usuários**.")
    abas = st.tabs(["Bases / campanhas", "Usuários", "Lojas", "Consultores", "Status", "Sistema"])
    with abas[0]:
        _campanhas(r)
    with abas[1]:
        _usuarios(r)
    with abas[2]:
        _lojas(r)
    with abas[3]:
        _consultores(r)
    with abas[4]:
        _status(r)
    with abas[5]:
        _sistema(r)


def _lojas(r):
    from core.repo import agora_txt
    from paginas.carregar_base import _ler

    if msg := st.session_state.pop("msg_lojas", None):
        st.success(msg)
    st.markdown(
        "Lojas da **Hierarquia Matriz**. Com este cadastro, a loja nova pode ter **login** e **receber clientes por "
        "transferência** antes de ter clientes em alguma base. O arquivo novo **substitui** o cadastro inteiro.")
    atual = r.tabela("lojas")
    if atual.empty:
        st.info("Nenhuma loja cadastrada ainda. Por enquanto, só aparecem as lojas que têm clientes em alguma base.")
    else:
        st.caption(f"{len(atual)} lojas · atualizado em {atual['atualizado_em'].max()}")
    todas = r.lojas()
    us = r.tabela("usuarios")
    sem = todas[~todas["loja_cod"].isin(us.loc[us["perfil"] == "LOJA", "escopo"])]
    if not todas.empty:
        st.markdown(f"**Lojas sem login: {len(sem)}**" + (" · crie em **Usuários → Criar login**" if len(sem) else ""))
    if not sem.empty:
        st.dataframe(sem, hide_index=True, width="stretch", height=min(38 + 35 * len(sem), 280), column_config={
            "loja_cod": "Código", "loja_nome": "Loja", "coordenador": "Coordenador", "regional": "Regional"})

    versao = st.session_state.setdefault("versao_lojas", 0)
    arq = st.file_uploader("Subir cadastro de lojas (substitui o atual)", type=["xlsx", "xls", "csv"],
                           key=f"up_lojas_{versao}")
    if not arq:
        return
    df = _ler(arq.name, arq.getvalue())
    campos = {"loja_cod": "COD_LOJA", "loja_nome": "NOME_LOJA", "coordenador": "COORDENADOR", "regional": "REGIONAL"}
    falta = [c for c in campos.values() if c not in df.columns]
    if falta:
        st.error("O arquivo não tem a(s) coluna(s) **" + ", ".join(falta) + "**. Use o arquivo **lojas_** gerado "
                 "pelo atualizar_consultores.bat.")
        return
    novo = pd.DataFrame({k: df[v].fillna("").astype(str).str.strip() for k, v in campos.items()})
    novo["loja_cod"] = novo["loja_cod"].str.replace(r"\.0$", "", regex=True)
    novo = novo[novo["loja_cod"] != ""].drop_duplicates("loja_cod")
    incompleta = novo[novo[["loja_nome", "coordenador", "regional"]].eq("").any(axis=1)]
    novo = novo.drop(incompleta.index)
    if not incompleta.empty:
        st.warning(f"{len(incompleta)} loja(s) sem nome, coordenador ou regional ficam de fora: "
                   + ", ".join(incompleta["loja_cod"].head(8)))
    st.caption(f"{len(novo)} lojas no arquivo.")
    st.dataframe(novo.head(10), hide_index=True, width="stretch")
    if st.button("Substituir cadastro de lojas", type="primary", disabled=novo.empty):
        r.salvar_tabela("lojas", novo.assign(atualizado_em=agora_txt())[TABELAS["lojas"]])
        st.session_state["versao_lojas"] = versao + 1
        st.session_state["msg_lojas"] = f"Cadastro atualizado: {len(novo)} lojas."
        st.rerun()


def _consultores(r):
    from paginas.carregar_base import _ler, _sugerir

    atual = r.tabela("consultores")
    st.markdown(
        "Cadastro usado para **sugerir o código do consultor** na tela da loja (aparece código e nome). "
        "Quem não está no cadastro ainda pode digitar o código: o cadastro é atualizado **semanalmente**, "
        "então consultor novo pode levar até 5 dias para aparecer.\n\n"
        "Formato: Excel ou CSV com uma linha por consultor e as colunas **COD_CONSULTOR**, "
        "**NOME_CONSULTOR** e **COD_LOJA** (o código da loja igual ao da base). O arquivo novo "
        "**substitui** o cadastro inteiro: suba sempre a lista completa."
    )
    if atual.empty:
        st.info("Nenhum consultor cadastrado ainda.")
    else:
        st.caption(f"{len(atual)} consultores · {atual['loja_cod'].nunique()} lojas · "
                   f"atualizado em {atual['atualizado_em'].max()}")
        st.dataframe(atual, hide_index=True, width="stretch", height=240)

    arq = st.file_uploader("Subir base atualizada de consultores (substitui a atual)",
                           type=["xlsx", "xls", "csv", "txt"], key="up_consultores")
    if not arq:
        return
    df = _ler(arq.name, arq.getvalue())
    cols = list(df.columns)
    c = st.columns(3)
    campos = {"codigo": ["COD_CONSULTOR", "CODIGO_CONSULTOR", "COD_VENDEDOR", "MATRICULA", "CODIGO"],
              "nome": ["NOME_CONSULTOR", "CONSULTOR", "NOME_VENDEDOR", "NOME"],
              "loja_cod": ["COD_LOJA", "CODIGO_LOJA", "LOJA_COD", "LOJA"]}
    rotulos = {"codigo": "Código do consultor", "nome": "Nome", "loja_cod": "Código da loja"}
    mapa, usadas = {}, set()
    for i, (campo, palavras) in enumerate(campos.items()):
        sug = _sugerir(cols, palavras, usadas)
        mapa[campo] = c[i].selectbox(rotulos[campo], cols, index=cols.index(sug) if sug in cols else 0,
                                     key=f"cons_{campo}")
        usadas.add(mapa[campo])
    novo = pd.DataFrame({k: df[v].astype(str).str.replace(r"\.0$", "", regex=True).str.strip()
                         for k, v in mapa.items()})
    novo["codigo"] = novo["codigo"].str.replace(r"\D", "", regex=True)
    novo = novo[novo["codigo"] != ""].drop_duplicates(["codigo", "loja_cod"])
    st.caption(f"{len(novo)} consultores em {novo['loja_cod'].nunique()} lojas.")
    lojas_base = set(r.lojas()["loja_cod"])
    if lojas_base:
        fora = sorted(set(novo["loja_cod"]) - lojas_base)
        if fora:
            st.warning(f"{len(fora)} código(s) de loja do cadastro não existem nas bases nem no cadastro de lojas "
                       f"(ex.: {', '.join(fora[:8])}). Confira se o código está no mesmo formato da base "
                       "(ex.: zero à esquerda). Os consultores dessas lojas não serão sugeridos.")
    st.dataframe(novo.head(10), hide_index=True, width="stretch")
    if st.button("Substituir cadastro de consultores", type="primary"):
        from core.repo import agora_txt

        r.salvar_tabela("consultores", novo.assign(atualizado_em=agora_txt())[TABELAS["consultores"]])
        st.success("Cadastro atualizado.")


def _campanhas(r):
    c = r.tabela("campanhas").sort_values("data_carga", ascending=False)
    if c.empty:
        st.info("Nenhuma base carregada.")
        return
    st.caption("Desmarque **Ativa** para encerrar uma base: as lojas deixam de vê-la para trabalhar, "
               "mas o histórico continua nos painéis. **Canal** Call Center libera o download para o discador.")
    c["ativa"] = c["ativa"] == "S"
    c["canal"] = c["canal"].replace("", "LOJA")
    ed = st.data_editor(c, hide_index=True, width="stretch", key="ed_camp",
                        disabled=[x for x in c.columns if x not in ("ativa", "nome", "descricao", "canal")],
                        column_config={"ativa": st.column_config.CheckboxColumn("Ativa"),
                                       "canal": st.column_config.SelectboxColumn(
                                           "Canal", options=["LOJA", "CALL CENTER"], required=True,
                                           help="Call Center libera o download da base para o discador.")})
    if st.button("Salvar bases"):
        ed["ativa"] = ed["ativa"].map({True: "S", False: "N"})
        r.salvar_tabela("campanhas", ed[TABELAS["campanhas"]])
        st.success("Salvo.")

    if msg := st.session_state.pop("msg_exclusao", None):
        st.success(msg)
    with st.expander("Corrigir coluna de uma base já carregada (ex.: CPF que ficou no fim da tabela)"):
        _corrigir_coluna(r, c)
    with st.expander("Excluir base ou zerar histórico (apaga da planilha, sem volta)"):
        _excluir_base(r, c)


def _corrigir_coluna(r, camps: pd.DataFrame):
    from core.metricas import expandir_extras

    st.caption("Quando a coluna do CPF (ou de um telefone) não foi reconhecida na carga, ela vai para as "
               "colunas a mais e aparece no fim da tabela. Aqui ela é movida para o campo certo, sem recarregar "
               "a base e sem perder as tratativas.")
    rot = {row.id_campanha: f"{row.nome} · carregada em {row.data_carga[:10]}" for row in camps.itertuples()}
    id_camp = st.selectbox("Base", list(rot), format_func=rot.get, index=None, key="cor_camp",
                           placeholder="Escolha a base")
    if not id_camp:
        return
    cli = r.tabela("clientes")
    cli = cli[cli["id_campanha"] == id_camp]
    ex = expandir_extras(cli)
    if ex.empty or not len(ex.columns):
        st.info("Esta base não tem colunas a mais.")
        return
    a, b = st.columns(2)
    coluna = a.selectbox("Coluna que está no fim da tabela", list(ex.columns), key="cor_col")
    campos = {"documento": "CPF", "telefone1": "Telefone 1", "telefone2": "Telefone 2", "telefone3": "Telefone 3"}
    campo = b.selectbox("Mover para o campo", list(campos), format_func=campos.get, key="cor_campo")
    previa = pd.DataFrame({"Cliente": cli["nome"], f"{campos[campo]} hoje": cli[campo],
                           f"{coluna} (vai para {campos[campo]})": ex[coluna]}).head(8)
    st.dataframe(previa, hide_index=True, width="stretch")
    preenchidos = (ex[coluna].str.strip() != "").sum()
    st.caption(f"{preenchidos} de {len(cli)} clientes têm valor em '{coluna}'. O valor atual de "
               f"{campos[campo]} desses clientes será substituído.")
    if st.button(f"Mover '{coluna}' para {campos[campo]}", type="primary", key="cor_ok"):
        with st.spinner("Gravando na planilha..."):
            n = r.corrigir_campo(id_camp, campo, coluna)
        st.session_state["msg_exclusao"] = f"{n} cliente(s) corrigido(s): '{coluna}' agora é {campos[campo]}."
        for k in ("cor_camp", "cor_col", "cor_campo"):
            st.session_state.pop(k, None)
        st.rerun()


def _excluir_base(r, camps: pd.DataFrame):
    rot = {row.id_campanha: f"{row.nome} · carregada em {row.data_carga[:10]} · {row.qtd_clientes} clientes"
           for row in camps.itertuples()}
    id_camp = st.selectbox("Base", list(rot), format_func=rot.get, index=None, key="exc_camp",
                           placeholder="Escolha a base")
    if not id_camp:
        return
    acao = st.radio("O que fazer", ["Excluir a base inteira", "Só zerar o histórico de tratativas"],
                    key="exc_acao", captions=[
                        "Apaga os clientes, as tratativas e a própria base. Some de todas as telas e painéis.",
                        "A base continua; nenhum cliente terá trabalho registrado. Quem foi transferido fica na loja atual.",
                    ])
    so_trat = acao.startswith("Só")
    cli = r.tabela("clientes")
    cli = cli[cli["id_campanha"] == id_camp]
    trat = r.tabela("tratativas")
    trat = trat[trat["id_campanha"] == id_camp]
    transf = r.tabela("transferencias")
    transf = transf[transf["id_campanha"] == id_camp]
    st.warning(f"Vai apagar da planilha: **{len(trat):,} tratativas**".replace(",", ".")
               + ("" if so_trat else f" e **{len(cli):,} clientes**".replace(",", "."))
               + ". Não tem como desfazer. Os logins das lojas continuam.")

    st.download_button("1. Baixar cópia de segurança (Excel)", para_excel({"clientes": cli, "tratativas": trat, "transferencias": transf}),
                       f"copia_base_{id_camp}.xlsx", key="exc_copia",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    nome = camps.loc[camps["id_campanha"] == id_camp, "nome"].iat[0]
    digitado = st.text_input(f"2. Para confirmar, digite o nome da base: **{nome}**", key="exc_nome")
    if st.button("3. " + ("Zerar histórico" if so_trat else "Excluir base"), type="primary",
                 disabled=digitado.strip() != nome.strip()):
        with st.spinner("Apagando da planilha..."):
            n = r.excluir_campanha(id_camp, so_tratativas=so_trat)
        st.session_state["msg_exclusao"] = (
            f"Apagado da planilha: {n.get('tratativas', 0)} tratativa(s)"
            + ("" if so_trat else f", {n.get('clientes', 0)} cliente(s) e a base '{nome}'") + ".")
        for k in ("exc_camp", "exc_nome"):
            st.session_state.pop(k, None)
        st.rerun()


def _usuarios(r):
    u = r.tabela("usuarios")
    st.dataframe(u.drop(columns="senha_hash"), hide_index=True, width="stretch", height=280)

    a, b = st.columns(2)
    with a.container(border=True):
        st.markdown("**Redefinir senha / ativar ou desativar**")
        login = st.selectbox("Login", u["login"].tolist(), key="adm_login")
        nova = st.text_input("Nova senha (vazio = gerar uma)", type="password", key="adm_nova")
        c1, c2 = st.columns(2)
        if c1.button("Redefinir senha"):
            senha = r.redefinir_senha(login, nova or None)
            if login == "admin":
                r.senha_admin_padrao = False
            st.success(f"Senha de **{login}** redefinida" + ("." if nova else f": `{senha}`"))
        ativo = u.loc[u["login"] == login, "ativo"].iat[0] == "S" if login else False
        if c2.button("Desativar" if ativo else "Reativar", disabled=login == usuario().get("login")):
            u.loc[u["login"] == login, "ativo"] = "N" if ativo else "S"
            r.salvar_tabela("usuarios", u)
            st.rerun()

    with b.container(border=True):
        st.markdown("**Criar login**")
        perfil = st.selectbox("Perfil", PERFIS, key="adm_perfil")
        clientes = r.tabela("clientes")
        if perfil == "LOJA":
            lojas = r.lojas()
            opcoes = lojas["loja_cod"].tolist()
        elif perfil == "COORDENADOR":
            opcoes = sorted(clientes["coordenador"].unique())
        elif perfil == "REGIONAL":
            opcoes = sorted(clientes["regional"].unique())
        else:
            opcoes = ["*"]
        nomes = dict(zip(lojas["loja_cod"], lojas["loja_nome"])) if perfil == "LOJA" else {}
        # começa vazio: com uma loja já escolhida, um código não encontrado deixava a loja errada no campo
        escopo = st.selectbox("O que ele enxerga", opcoes, key=f"adm_escopo_{perfil}",
                              index=0 if opcoes == ["*"] else None, placeholder="Digite o código ou o nome",
                              format_func=lambda e: f"{e} – {nomes[e]}" if e in nomes else e,
                              help="Loja: código da loja. Coordenador/Regional: nome como está na base. "
                                   "Diretoria e Admin: todas as lojas (*). Diretoria só visualiza: "
                                   "não carrega bases nem acessa a Administração.")
        if perfil == "LOJA":
            if not escopo:
                st.caption("A loja não aparece? Atualize o cadastro na aba **Lojas**.")
            # o login da loja é sempre o código dela; a chave muda com a loja para o campo acompanhar a escolha
            novo_login = st.text_input("Login", value=escopo or "", key=f"adm_novo_login_{escopo}", disabled=True,
                                       help="O login da loja é sempre o código dela.")
        else:
            novo_login = st.text_input("Login", key="adm_novo_login")
        nome = st.text_input("Nome para exibição", value=nomes.get(escopo, ""), key=f"adm_nome_{perfil}_{escopo}")
        if st.button("Criar login", disabled=not (novo_login and escopo)):
            criado = r.criar_logins(pd.DataFrame([{"login": novo_login.strip(), "perfil": perfil,
                                                   "escopo": escopo, "nome": nome or escopo}]))
            if criado.empty:
                st.error("Esse login já existe.")
            else:
                st.success(f"Login **{novo_login}** criado com a senha `{criado['senha'].iat[0]}`. Anote agora.")

    with st.container(border=True):
        st.markdown("**Criar logins em lote para coordenadores e regionais da base**")
        clientes = r.tabela("clientes")
        lista = pd.concat([
            pd.DataFrame({"escopo": clientes["coordenador"].unique(), "perfil": "COORDENADOR"}),
            pd.DataFrame({"escopo": clientes["regional"].unique(), "perfil": "REGIONAL"}),
        ])
        lista = lista[lista["escopo"] != ""]
        lista["login"] = lista["escopo"].str.lower().str.split().str[0] + "." + lista["perfil"].str[:5].str.lower()
        lista["nome"] = lista["escopo"]
        ja = set(zip(u["perfil"], u["escopo"].str.upper()))
        lista = lista[[(p, e.upper()) not in ja for p, e in zip(lista["perfil"], lista["escopo"])]]
        st.caption(f"{len(lista)} sem login. Login sugerido: primeiro nome + .coord / .regio")
        if st.button("Criar logins de coordenadores e regionais", disabled=lista.empty):
            st.session_state["lote_logins"] = r.criar_logins(lista[["login", "perfil", "escopo", "nome"]])
        if (lote := st.session_state.get("lote_logins")) is not None and not lote.empty:
            st.dataframe(lote, hide_index=True, width="stretch")
            st.download_button("Baixar logins (Excel)", para_excel({"logins": lote}), "logins_lideranca.xlsx",
                               on_click=lambda: st.session_state.pop("lote_logins", None))


def _status(r):
    st.markdown(
        "Lista de status que as lojas escolhem. **Não renomeie** um status já usado: crie um novo e desative "
        "o antigo, senão o histórico perde a ligação.\n\n"
        "- **Conta contato**: falou com o cliente.  \n- **Convertido**: venda.  \n"
        "- **Final**: encerra o cliente (sai da fila de trabalho).  \n"
        "- **Exige retorno**: a loja tem que informar a data de retorno.  \n"
        f"- Grupo **{PROXIMO_MES}**: cliente que só pode ser trabalhado no mês seguinte. Esse registro não "
        "conta como trabalho (nem tentativa) e fica fora de perdas e da carteira em aberto.  \n"
        "- **Permite transferir**: se o coordenador pode passar o cliente para outra loja. "
        "'Só com retorno vencido' protege quem a loja ainda está atendendo."
    )
    s = r.tabela("status")
    for c in ["conta_contato", "convertido", "final", "exige_retorno", "ativo"]:
        s[c] = s[c] == "S"
    s["permite_transferir"] = s["status"].map(regra_transferir(r.tabela("status"))).map(TRANSFERIR)
    s["ordem"] = pd.to_numeric(s["ordem"], errors="coerce")
    ed = st.data_editor(
        s.sort_values("ordem"), hide_index=True, width="stretch", num_rows="dynamic", key="ed_status",
        column_config={
            "ordem": st.column_config.NumberColumn("Ordem", step=1),
            "status": st.column_config.TextColumn("Status", required=True),
            "grupo": st.column_config.SelectboxColumn(
                "Grupo", options=["TENTATIVA", "SEM CONTATO", "AGENDADO", "EM ANDAMENTO", "PERDIDO", "CONVERTIDO",
                                  PROXIMO_MES],
                required=True),
            "conta_contato": st.column_config.CheckboxColumn("Conta contato"),
            "convertido": st.column_config.CheckboxColumn("Convertido"),
            "final": st.column_config.CheckboxColumn("Final"),
            "exige_retorno": st.column_config.CheckboxColumn("Exige retorno"),
            "ativo": st.column_config.CheckboxColumn("Ativo"),
            "permite_transferir": st.column_config.SelectboxColumn(
                "Permite transferir", options=list(TRANSFERIR.values()), width="medium"),
        },
    )
    if st.button("Salvar status"):
        ed = ed.dropna(subset=["status"])
        ed["status"] = ed["status"].str.strip().str.upper()
        if ed["status"].duplicated().any():
            st.error("Há status repetidos.")
            return
        for c in ["conta_contato", "convertido", "final", "exige_retorno", "ativo"]:
            ed[c] = ed[c].fillna(False).map({True: "S", False: "N"})
        ed["permite_transferir"] = ed["permite_transferir"].map({v: k for k, v in TRANSFERIR.items()}).fillna("")
        ed["ordem"] = ed["ordem"].fillna(99).astype(int).astype(str)
        r.salvar_tabela("status", ed[TABELAS["status"]])
        st.success("Status salvos.")


def _sistema(r):
    st.markdown(f"**Armazenamento:** {r.s.descricao}")
    c = st.columns(3)
    c[0].metric("Clientes carregados", f"{len(r.t['clientes']):,}".replace(",", "."))
    c[1].metric("Tratativas registradas", f"{len(r.t['tratativas']):,}".replace(",", "."))
    c[2].metric("Na fila para gravar", r.fila())
    if r.s.remoto:
        st.caption(f"Última gravação em lote: {r.ultima_gravacao or '—'}")
        if r.erro_gravacao:
            st.error(f"Último erro de gravação (vai tentar de novo sozinho): {r.erro_gravacao}")
        celulas = sum(len(r.tabela(n)) * len(TABELAS[n]) for n in TABELAS)
        st.progress(min(celulas / 10_000_000, 1.0),
                    text=f"Uso da planilha: {celulas:,} de 10.000.000 células".replace(",", "."))
    a, b = st.columns(2)
    if a.button("Gravar fila agora", disabled=not r.s.remoto):
        r.gravar_pendentes_agora()
        st.success("Gravado.")
    if b.button("Recarregar tudo do armazenamento",
                help="Use se alguém editou a planilha direto. Tratativas da fila não se perdem."):
        r.recarregar()
        st.success("Recarregado.")

    st.subheader("Downloads de bases (discador)")
    d = r.tabela("downloads")
    if d.empty:
        st.caption("Nenhum download registrado.")
    else:
        st.dataframe(d.sort_values("data_hora", ascending=False), hide_index=True, width="stretch", height=260,
                     column_config={"data_hora": "Quando", "login": "Login", "perfil": "Perfil",
                                    "id_campanha": "Cód. base", "nome_base": "Base",
                                    "qtd_clientes": "Clientes", "filtro": "Filtro"})

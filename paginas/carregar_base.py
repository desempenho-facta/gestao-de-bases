"""Carga de uma base única (todas as lojas). A distribuição é feita pela coluna de loja."""
from __future__ import annotations

import json
import unicodedata

import pandas as pd
import streamlit as st

from core.comum import cabecalho, repo, usuario
from core.metricas import para_excel

NENHUMA = "(nenhuma)"

CAMPOS = {
    # campo: (rótulo, obrigatório, palavras para sugerir a coluna)
    "loja_cod": ("Loja – código (vira o login da loja)", True, ["COD_LOJA", "CODIGO_LOJA", "LOJA_COD", "ID_LOJA", "COD LOJA", "CODIGO"]),
    "loja_nome": ("Loja – nome", False, ["NOME_LOJA", "LOJA_NOME", "LOJA"]),
    "coordenador": ("Coordenador", True, ["COORDENADOR", "COORD"]),
    "regional": ("Regional", True, ["REGIONAL", "GERENTE_REGIONAL"]),
    "nome": ("Nome do cliente", True, ["NOME_CLIENTE", "NOME", "CLIENTE"]),
    "documento": ("CPF / documento", False, ["CPF", "DOCUMENTO", "CPF_CLIENTE"]),
    "telefone1": ("Telefone 1", True, ["TELEFONE1", "TELEFONE_1", "TELEFONE", "CELULAR", "FONE1", "FONE"]),
    "telefone2": ("Telefone 2", False, ["TELEFONE2", "TELEFONE_2", "FONE2", "CELULAR2"]),
    "telefone3": ("Telefone 3", False, ["TELEFONE3", "TELEFONE_3", "FONE3", "CELULAR3"]),
}


def _norm(txt: str) -> str:
    t = unicodedata.normalize("NFKD", str(txt)).encode("ascii", "ignore").decode().upper().strip()
    return t.replace(" ", "_").replace("-", "_")


def _sugerir(colunas: list[str], palavras: list[str], usadas: set[str]) -> str:
    norm = {c: _norm(c) for c in colunas if c not in usadas}
    for p in palavras:
        for c, n in norm.items():
            if n == _norm(p):
                return c
    for p in palavras:
        for c, n in norm.items():
            if _norm(p) in n:
                return c
    return NENHUMA


@st.cache_data(show_spinner="Lendo arquivo...")
def _ler(nome: str, conteudo: bytes) -> pd.DataFrame:
    import io

    if nome.lower().endswith((".xlsx", ".xls")):
        df = pd.read_excel(io.BytesIO(conteudo), dtype=str)
    else:
        txt = conteudo.decode("utf-8-sig", errors="replace")
        df = pd.read_csv(io.StringIO(txt), dtype=str, sep=None, engine="python")
    df.columns = [str(c).strip() for c in df.columns]
    return df.fillna("").apply(lambda s: s.str.strip())


def _limpar_numero(s: pd.Series) -> pd.Series:
    s = s.str.replace(r"\.0$", "", regex=True)
    return s.str.replace(r"\D", "", regex=True)


def pagina():
    r = repo()
    u = usuario()
    cabecalho("Carregar base")
    st.markdown(
        "Suba **um arquivo único** com os clientes de todas as lojas. Cada linha precisa ter a loja, "
        "o coordenador e a regional. O sistema separa os clientes por loja: cada loja só enxerga os seus."
    )

    arq = st.file_uploader("Arquivo Excel ou CSV", type=["xlsx", "xls", "csv", "txt"])
    if not arq:
        return
    df = _ler(arq.name, arq.getvalue())
    st.caption(f"{len(df):,} linhas · {len(df.columns)} colunas".replace(",", "."))
    st.dataframe(df.head(20), hide_index=True, width="stretch")

    st.subheader("1. Quais colunas são o quê")
    colunas = list(df.columns)
    mapa, usadas = {}, set()
    grade = st.columns(3)
    for i, (campo, (rotulo, obrig, palavras)) in enumerate(CAMPOS.items()):
        sug = _sugerir(colunas, palavras, usadas)
        opcoes = ([] if obrig else [NENHUMA]) + colunas
        idx = opcoes.index(sug) if sug in opcoes else 0
        mapa[campo] = grade[i % 3].selectbox(rotulo + (" *" if obrig else ""), opcoes, index=idx, key=f"map_{campo}")
        usadas.add(mapa[campo])

    restantes = [c for c in colunas if c not in mapa.values()]
    extras = st.multiselect("Outras colunas para mostrar na ficha do cliente (produto, margem, valor etc.)",
                            restantes, default=restantes)

    base = pd.DataFrame({campo: (df[col] if col != NENHUMA else "") for campo, col in mapa.items()})
    base["loja_cod"] = base["loja_cod"].astype(str).str.replace(r"\.0$", "", regex=True)
    for c in ["documento", "telefone1", "telefone2", "telefone3"]:
        base[c] = _limpar_numero(base[c].astype(str))
    curto = base["documento"].str.len().between(8, 10)  # CPF que perdeu o zero à esquerda no Excel
    base.loc[curto, "documento"] = base.loc[curto, "documento"].str.zfill(11)
    if mapa["loja_nome"] == NENHUMA:
        base["loja_nome"] = base["loja_cod"]
    base["extras"] = (df[extras].apply(lambda row: json.dumps({k: v for k, v in row.items() if v != ""},
                                                              ensure_ascii=False), axis=1)
                      if extras else "")

    st.subheader("2. Conferência")
    problemas = []
    for campo in ["loja_cod", "coordenador", "regional", "nome", "telefone1"]:
        n = (base[campo].astype(str).str.strip() == "").sum()
        if n:
            problemas.append(f"{n} linha(s) sem **{CAMPOS[campo][0]}**")
    lojas = (base.groupby(["loja_cod", "loja_nome", "coordenador", "regional"]).size()
             .rename("clientes").reset_index())
    dup_loja = lojas["loja_cod"].duplicated(keep=False)
    if dup_loja.any():
        problemas.append(f"{lojas.loc[dup_loja, 'loja_cod'].nunique()} loja(s) com mais de um nome, "
                         "coordenador ou regional na mesma base")
    usuarios = r.tabela("usuarios")
    sem_login = lojas[~lojas["loja_cod"].isin(usuarios.loc[usuarios["perfil"] == "LOJA", "escopo"])]

    c = st.columns(4)
    c[0].metric("Clientes", f"{len(base):,}".replace(",", "."))
    c[1].metric("Lojas", lojas["loja_cod"].nunique())
    c[2].metric("Coordenadores", base["coordenador"].nunique())
    c[3].metric("Lojas sem login", sem_login["loja_cod"].nunique())
    with st.expander("Clientes por loja"):
        st.dataframe(lojas.sort_values("clientes", ascending=False), hide_index=True, width="stretch")
    for p in problemas:
        st.warning(p)

    st.subheader("3. Publicar")
    nome = st.text_input("Nome da base / campanha *", placeholder="Ex.: Refin CLT – dezembro/26")
    canal = st.radio("Canal", ["LOJA", "CALL CENTER"], horizontal=True, key="canal_base",
                     format_func={"LOJA": "Loja", "CALL CENTER": "Call Center"}.get,
                     help="Call Center: o coordenador e o regional podem baixar a base em Excel "
                          "(nome, CPF e telefones) para o discador, pelo Painel das lojas.")
    desc = st.text_area("Descrição (aparece só para a Monitoria)", height=68)
    criar = st.checkbox(f"Criar login para as {sem_login['loja_cod'].nunique()} loja(s) sem login",
                        value=not sem_login.empty, disabled=sem_login.empty)
    descartar = st.checkbox("Descartar as linhas sem loja", value=True)

    assinatura = (arq.name, arq.size, nome.strip())
    ja_publicada = st.session_state.get("ultima_publicacao") == assinatura
    if ja_publicada:
        st.caption("Esta base já foi publicada com este nome nesta sessão.")
    if st.button("Publicar base para as lojas", type="primary", disabled=not nome.strip() or ja_publicada):
        st.session_state["ultima_publicacao"] = assinatura
        if descartar:
            base = base[base["loja_cod"].str.strip() != ""]
        id_camp = r.carregar_campanha(nome, desc, base, u["login"], canal=canal)
        st.success(f"Base **{nome}** publicada ({len(base):,} clientes, código {id_camp}).".replace(",", "."))
        if criar and not sem_login.empty:
            novos = sem_login.drop_duplicates("loja_cod").rename(columns={"loja_cod": "login"})
            novos = novos.assign(perfil="LOJA", escopo=novos["login"], nome=novos["loja_nome"])
            criados = r.criar_logins(novos[["login", "perfil", "escopo", "nome"]])
            st.session_state["logins_criados"] = criados

    if (criados := st.session_state.get("logins_criados")) is not None and not criados.empty:
        st.info("Logins criados. **Baixe agora**: as senhas não ficam guardadas e não aparecem de novo.")
        st.dataframe(criados, hide_index=True, width="stretch")
        st.download_button("Baixar logins (Excel)", para_excel({"logins": criados}), "logins_lojas.xlsx",
                           on_click=lambda: st.session_state.pop("logins_criados", None))

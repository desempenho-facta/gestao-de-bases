"""Gestão de Bases das Lojas — entrada do Streamlit.

Rodar local:  streamlit run app.py
"""
import streamlit as st

from core.comum import (RAIZ, VERSAO, bloquear_download_tabelas, cabecalho, eh_teste, estilo, gerar_token,
                        ler_token, repo, usuario)
from paginas import (admin, carregar_base, clientes, diretoria, loja_base, loja_painel, painel_geral,
                     transferencias)

from PIL import Image  # noqa: E402  (caminho de rede M:\ não é aceito como page_icon; passa a imagem)

st.set_page_config(page_title="Gestão de Bases das Lojas", page_icon=Image.open(RAIZ / "assets" / "icone_facta.png"),
                   layout="wide")
estilo()


def tela_login():
    _, meio, _ = st.columns([1, 1.2, 1])
    with meio:
        st.write("")
        cabecalho("Gestão de Bases das Lojas", ["Monitoria e Desempenho Comercial"])
        with st.form("login"):
            login = st.text_input("Login", placeholder="Código da loja")
            senha = st.text_input("Senha", type="password")
            ok = st.form_submit_button("Entrar", type="primary", width="stretch")
        if ok:
            u = repo().login(login, senha)
            if u:
                entrar(u)
                st.rerun()
            st.error("Login ou senha inválidos.")


def entrar(u: dict) -> None:
    st.session_state["usuario"] = {k: u[k] for k in ("login", "perfil", "escopo", "nome")}


def restaurar_sessao(r) -> None:
    """Depois de um F5 a sessão do Streamlit é nova; o token da URL devolve o login."""
    login = ler_token(st.query_params.get("s", ""))
    if not login:
        return
    us = r.tabela("usuarios")
    us = us[(us["login"] == login) & (us["ativo"] == "S")]
    if not us.empty:
        entrar(us.iloc[0].to_dict())


def main():
    r = repo()
    r.recarregar_se_preciso()
    if not usuario():
        restaurar_sessao(r)
    u = usuario()
    if not u:
        st.navigation([st.Page(tela_login, title="Entrar")], position="hidden").run()
        return

    if "token" not in st.session_state:
        st.session_state["token"] = gerar_token(u["login"])
    st.query_params["s"] = st.session_state["token"]  # trocar de página limpa a URL; repõe a cada execução
    bloquear_download_tabelas()

    with st.sidebar:
        st.markdown(f"**{u['nome']}**  \n{u['perfil'].title()} · `{u['login']}`")
        if st.button("Sair"):
            st.session_state.clear()
            st.query_params.clear()
            st.rerun()
        st.caption(f"Versão {VERSAO}" + ("  ·  **AMBIENTE DE TESTE**" if eh_teste() else ""))

    if u["perfil"] == "LOJA":
        paginas = [
            st.Page(loja_base.pagina, title="Minha base", icon="📞", url_path="base", default=True),
            st.Page(loja_painel.pagina, title="Meu painel", icon="📊", url_path="painel"),
        ]
    elif u["perfil"] in ("COORDENADOR", "REGIONAL"):
        paginas = [
            st.Page(painel_geral.pagina, title="Painel das lojas", icon="📊", url_path="painel", default=True),
            st.Page(clientes.pagina, title="Clientes", icon="👥", url_path="clientes"),
            st.Page(transferencias.pagina, title="Transferir clientes", icon="🔁", url_path="transferencias"),
        ]
    elif u["perfil"] == "DIRETORIA":
        paginas = [
            st.Page(diretoria.pagina, title="Visão estratégica", icon="🧭", url_path="estrategica", default=True),
            st.Page(painel_geral.pagina, title="Painel das lojas", icon="📊", url_path="painel"),
            st.Page(clientes.pagina, title="Clientes", icon="👥", url_path="clientes"),
            st.Page(transferencias.pagina, title="Transferências", icon="🔁", url_path="transferencias"),
        ]
    elif u["perfil"] == "ADMIN":
        paginas = {
            "Acompanhamento": [
                st.Page(painel_geral.pagina, title="Painel das lojas", icon="📊", url_path="painel", default=True),
                st.Page(diretoria.pagina, title="Visão estratégica", icon="🧭", url_path="estrategica"),
                st.Page(clientes.pagina, title="Clientes", icon="👥", url_path="clientes"),
                st.Page(transferencias.pagina, title="Transferir clientes", icon="🔁", url_path="transferencias"),
            ],
            "Gestão": [
                st.Page(carregar_base.pagina, title="Carregar base", icon="📤", url_path="carregar"),
                st.Page(admin.pagina, title="Administração", icon="⚙️", url_path="admin"),
            ],
        }
    else:
        st.error("Perfil de acesso não reconhecido. Fale com a Monitoria.")
        return
    st.navigation(paginas).run()


main()

"""Funções compartilhadas pelas páginas do Streamlit."""
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import streamlit as st

from .repo import Repo
from .storage import GSheetsStorage, LocalStorage

RAIZ = Path(__file__).resolve().parent.parent

# Aumente a cada envio para o GitHub e registre a mudança em VERSOES.md
VERSAO = "1.5.3"


def _segredo(chave: str, padrao=None):
    try:
        return st.secrets[chave]
    except Exception:
        return padrao


def eh_teste() -> bool:
    """ambiente = "teste" no secrets.toml local; no Streamlit Cloud a chave não existe (produção)."""
    amb = _segredo("ambiente") or (_segredo("gsheets") or {}).get("ambiente", "producao")
    return str(amb).strip().lower() == "teste"


@st.cache_resource(show_spinner="Carregando dados...")
def repo() -> Repo:
    gs = _segredo("gsheets")
    if gs:
        storage = GSheetsStorage(dict(_segredo("gcp_service_account")), gs["spreadsheet_key"])
    else:
        pasta = os.environ.get("GESTAO_BASES_DADOS") or (RAIZ / "dados")
        storage = LocalStorage(Path(pasta))
    return Repo(storage, senha_admin_inicial=_segredo("admin_senha_inicial", "admin123"))


def usuario() -> dict:
    return st.session_state.get("usuario") or {}


def pode_extrair() -> bool:
    """Só o ADMIN extrai dados do sistema (Excel, discador, CSV das tabelas)."""
    return usuario().get("perfil") == "ADMIN"


# esconde, para quem não é ADMIN, os botões da barra das tabelas e gráficos (aparece ao passar o mouse)
# que extraem dados: "baixar CSV", "mostrar dados" e "copiar especificação" (leva os dados junto)
CSS_SEM_DOWNLOAD = """
<style>
[data-testid="stElementToolbar"] button[aria-label*="Download" i],
[data-testid="stElementToolbar"] button[aria-label*="Baixar" i],
[data-testid="stElementToolbar"] button[aria-label*="Show data" i],
[data-testid="stElementToolbar"] button[aria-label*="Vega" i]{display:none!important}
</style>
"""


def bloquear_download_tabelas() -> None:
    if not pode_extrair():
        st.markdown(CSS_SEM_DOWNLOAD, unsafe_allow_html=True)


# ---- visual: mesma identidade dos relatórios Facta (AUTOMACOES_RELATORIOS)
@st.cache_data
def _b64(nome: str) -> str:
    import base64

    return base64.b64encode((RAIZ / "assets" / nome).read_bytes()).decode()


CSS = """
<style>
.block-container{padding-top:1.4rem;max-width:1600px}
header[data-testid="stHeader"]{background:transparent}
.brandbar{background:#022669;color:#fff;border-radius:10px;padding:14px 18px;display:flex;align-items:center;
  gap:18px;flex-wrap:wrap;margin-bottom:6px;box-shadow:0 1px 2px rgba(2,38,105,.08)}
.brandbar .logo{height:34px;width:auto;display:block}
.brandbar .sep{width:1px;align-self:stretch;background:rgba(255,255,255,.3)}
.brandbar .tt{font-size:19px;font-weight:650;letter-spacing:-.01em;color:#fff;line-height:1.3}
.brandbar .sub{color:rgba(255,255,255,.72);font-size:13px;margin-top:2px;display:flex;flex-wrap:wrap;gap:4px 14px}
.brandbar .sub b{color:#fff;font-weight:600}
@media (max-width:640px){.brandbar .sep{display:none}.brandbar .logo{height:28px}}
[data-testid="stMetric"]{background:#fff;border:1px solid #dde2ec;border-radius:10px;padding:12px 14px;
  box-shadow:0 1px 2px rgba(2,38,105,.08)}
[data-testid="stMetricLabel"] *{white-space:normal!important;overflow:visible!important;text-overflow:clip!important}
[data-testid="stForm"]{background:#fff;border-color:#dde2ec;box-shadow:0 1px 2px rgba(2,38,105,.08)}
[data-testid="stMetricLabel"] p{color:#58627a;font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.04em}
[data-testid="stMetricValue"]{font-size:22px;font-weight:650;font-variant-numeric:tabular-nums;color:#141b2d}
[data-testid="stMetricDelta"]{color:#58627a}
h2,h3{color:#022669!important;font-weight:650!important}
[data-testid="stSidebar"]{border-right:1px solid #dde2ec}
.stButton button[kind="primary"],.stFormSubmitButton button[kind="primaryFormSubmit"]{font-weight:600}
</style>
"""


def estilo() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def cabecalho(titulo: str, sub: list[str] | None = None) -> None:
    """Faixa azul-marinho com o logo, igual ao topo dos relatórios."""
    from html import escape

    from .repo import agora

    u = usuario()
    if sub is None:
        sub = []
        if u:
            sub.append(f"<b>{escape(u.get('nome', ''))}</b>")
            sub.append(escape(u.get("perfil", "").title()))
        sub.append(f"{agora():%d/%m/%Y %H:%M}")
    if eh_teste():
        sub = ['<b style="background:#c62828;color:#fff;padding:1px 8px;border-radius:4px">'
               'AMBIENTE DE TESTE · planilha de teste</b>'] + list(sub)
    st.markdown(
        f'<div class="brandbar"><img class="logo" alt="Facta" src="data:image/png;base64,{_b64("logo_facta.png")}">'
        f'<span class="sep"></span><div><div class="tt">{escape(titulo)}</div>'
        f'<div class="sub">{"".join(f"<span>{s}</span>" for s in sub)}</div></div></div>',
        unsafe_allow_html=True,
    )


# ---- sessão que sobrevive ao F5: token assinado na URL (?s=...), válido por 12h
@st.cache_resource
def _chave_sessao() -> bytes:
    import secrets

    return str(_segredo("chave_sessao", "")).encode() or secrets.token_bytes(32)


def gerar_token(login: str, horas: int = 12) -> str:
    import base64
    import hashlib
    import hmac
    import time

    corpo = f"{login}|{int(time.time()) + horas * 3600}"
    assin = hmac.new(_chave_sessao(), corpo.encode(), hashlib.sha256).hexdigest()[:32]
    return base64.urlsafe_b64encode(f"{corpo}|{assin}".encode()).decode().rstrip("=")


def ler_token(token: str) -> str | None:
    import base64
    import hashlib
    import hmac
    import time

    try:
        txt = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)).decode()
        login, validade, assin = txt.rsplit("|", 2)
        certo = hmac.new(_chave_sessao(), f"{login}|{validade}".encode(), hashlib.sha256).hexdigest()[:32]
        if hmac.compare_digest(assin, certo) and int(validade) > time.time():
            return login
    except Exception:
        pass
    return None


def escopo_clientes(clientes: pd.DataFrame, u: dict) -> pd.DataFrame:
    """Restringe os clientes ao que o login pode ver."""
    perfil, esc = u.get("perfil"), u.get("escopo", "")
    if perfil == "LOJA":
        return clientes[clientes["loja_cod"] == esc]
    if perfil == "COORDENADOR":
        return clientes[clientes["coordenador"].str.upper() == esc.upper()]
    if perfil == "REGIONAL":
        return clientes[clientes["regional"].str.upper() == esc.upper()]
    return clientes


def passagens_escopo(r: Repo, u: dict) -> pd.DataFrame:
    """Passagens (cliente × loja × período) que o login enxerga, inclusive de clientes que já saíram.
    Filtre pela base/loja e depois use metricas.medir()."""
    from .metricas import passagens

    return escopo_clientes(passagens(r.tabela("clientes"), r.tabela("transferencias")), u)


def campanhas_visiveis(r: Repo, clientes_escopo: pd.DataFrame, incluir_inativas: bool = False) -> pd.DataFrame:
    c = r.tabela("campanhas")
    c = c[c["id_campanha"].isin(clientes_escopo["id_campanha"].unique())]
    if not incluir_inativas:
        c = c[c["ativa"] == "S"]
    return c.sort_values("data_carga", ascending=False)


def escolher_campanha(r: Repo, clientes_escopo: pd.DataFrame, chave: str, incluir_inativas=False) -> str | None:
    camps = campanhas_visiveis(r, clientes_escopo, incluir_inativas)
    if camps.empty:
        st.info("Nenhuma base disponível no momento.")
        return None
    rotulos = {
        row.id_campanha: f"{row.nome}  ·  carregada em {row.data_carga[:10]}"
        + ("" if row.ativa == "S" else "  (encerrada)")
        for row in camps.itertuples()
    }
    return st.selectbox("Base / campanha", list(rotulos), format_func=rotulos.get, key=chave)


PCT = st.column_config.NumberColumn(format="percent")

CONFIG_INDICADORES = {
    "loja_cod": "Cód. loja",
    "loja_nome": "Loja",
    "coordenador": "Coordenador",
    "regional": "Regional",
    "clientes": st.column_config.NumberColumn("Clientes"),
    "trabalhados": st.column_config.NumberColumn("Trabalhados"),
    "pct_trabalhado": st.column_config.ProgressColumn("% trabalhado", format="percent", min_value=0, max_value=1),
    "tentativas": st.column_config.NumberColumn("Tentativas"),
    "tent_por_cliente": st.column_config.NumberColumn("Tent./cliente", format="%.1f"),
    "com_contato": st.column_config.NumberColumn("Com contato"),
    "pct_contato": st.column_config.NumberColumn("% contato", format="percent"),
    "finalizados": st.column_config.NumberColumn("Finalizados"),
    "convertidos": st.column_config.NumberColumn("Vendas"),
    "pct_convertido": st.column_config.NumberColumn("% venda", format="percent"),
    "retornos_vencidos": st.column_config.NumberColumn("Retornos vencidos"),
    "recebidos": st.column_config.NumberColumn("Recebidos", help="Clientes que vieram por transferência"),
    "cedidos": st.column_config.NumberColumn("Cedidos", help="Clientes que saíram por transferência"),
    "cedidos_sem_trabalho": st.column_config.NumberColumn(
        "Cedidos sem trabalhar", help="Saíram sem nenhuma tentativa. Se o % trabalhado subiu junto com este "
                                      "número, subiu por saída de clientes, não por trabalho."),
    "registros_hoje": st.column_config.NumberColumn("Registros hoje"),
    "ultima_atividade": "Última atividade",
    "dias_sem_atividade": st.column_config.NumberColumn("Dias parada"),
}


def cartoes(ind: pd.Series) -> None:
    c = st.columns(6)
    c[0].metric("Clientes na base", f"{int(ind['clientes']):,}".replace(",", "."))
    c[1].metric("Trabalhados", f"{int(ind['trabalhados']):,}".replace(",", "."),
                f"{ind['pct_trabalhado']:.0%} da base", delta_color="off", delta_arrow="off")
    c[2].metric("Tentativas", f"{int(ind['tentativas']):,}".replace(",", "."),
                f"{ind['tent_por_cliente']:.1f} por cliente", delta_color="off", delta_arrow="off")
    c[3].metric("Com contato", f"{int(ind['com_contato']):,}".replace(",", "."),
                f"{ind['pct_contato']:.0%} dos trabalhados", delta_color="off", delta_arrow="off")
    c[4].metric("Vendas", f"{int(ind['convertidos']):,}".replace(",", "."),
                f"{ind['pct_convertido']:.1%} da base", delta_color="off", delta_arrow="off")
    c[5].metric("Retornos vencidos", int(ind["retornos_vencidos"]),
                f"{int(ind['registros_hoje'])} registros hoje", delta_color="off", delta_arrow="off")

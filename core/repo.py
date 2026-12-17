"""Camada de dados em memória sobre o armazenamento (CSV ou Google Sheets).

Por que em memória:
- O Google Sheets aceita cerca de 60 gravações por minuto por conta. Com 250 lojas
  gravando ao mesmo tempo, gravar direto estouraria a cota.
- Aqui todas as sessões do Streamlit compartilham um único objeto (st.cache_resource).
  As tratativas entram na memória na hora (painel em tempo real) e vão para a
  planilha em lote a cada poucos segundos, numa única chamada.
- A aba "tratativas" é só de acréscimo (log). O status atual de cada cliente é o
  último evento dele. Assim duas lojas nunca sobrescrevem a linha uma da outra.
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from . import auth
from .storage import TABELAS

FUSO = ZoneInfo("America/Sao_Paulo")

STATUS_PADRAO = [
    # ordem, status, grupo, conta_contato, convertido, final, exige_retorno
    ("1", "SEM CONTATO", "TENTATIVA", "N", "N", "N", "N"),
    ("2", "NÃO LOCALIZADO", "TENTATIVA", "N", "N", "N", "N"),  # visita sem achar o cliente
    ("3", "AGENDAMENTO", "AGENDADO", "S", "N", "N", "S"),
    ("4", "FECHADO", "CONVERTIDO", "S", "S", "S", "N"),
    ("5", "EM NEGOCIAÇÃO", "EM ANDAMENTO", "S", "N", "N", "S"),
    ("6", "SEM INTERESSE", "PERDIDO", "S", "N", "S", "N"),
    ("7", "POLITICA INTERNA", "PERDIDO", "N", "N", "S", "N"),
    ("8", "SEM OPERAÇÕES DISPONÍVEIS", "PERDIDO", "N", "N", "S", "N"),
    ("9", "RETORNO CONTATO", "AGENDADO", "S", "N", "N", "S"),
]

NAO_TRABALHADO = "NAO TRABALHADO"


def agora() -> datetime:
    return datetime.now(FUSO).replace(tzinfo=None)


def agora_txt() -> str:
    return agora().strftime("%Y-%m-%d %H:%M:%S")


class Repo:
    INTERVALO_GRAVACAO = 5  # segundos entre gravações em lote no Sheets
    RECARGA_AUTOMATICA = 15 * 60  # relê tudo do armazenamento a cada 15 min

    def __init__(self, storage, senha_admin_inicial: str = "admin123"):
        self.s = storage
        self.lock = threading.RLock()
        self.t: dict[str, pd.DataFrame] = {}
        self.pendentes: list[dict] = []  # tratativas ainda não gravadas
        self.em_voo: list[dict] = []  # tratativas sendo gravadas agora
        self.transf_recentes: list[dict] = []  # já gravadas; protege de uma recarga que leu a aba antes
        self.ultima_recarga = 0.0
        self.ultima_gravacao: str | None = None
        self.erro_gravacao: str | None = None
        self.senha_admin_padrao = False
        self.recarregar()
        self._inicializar(senha_admin_inicial)
        if self.s.remoto:
            threading.Thread(target=self._laco_gravacao, daemon=True).start()

    # ------------------------------------------------------------------ carga
    def _inicializar(self, senha_admin: str) -> None:
        if self.t["status"].empty:
            df = pd.DataFrame(STATUS_PADRAO, columns=[c for c in TABELAS["status"]
                                                        if c not in ("ativo", "permite_transferir")])
            df["ativo"] = "S"
            self.salvar_tabela("status", df)
        if self.t["usuarios"].empty:
            self.salvar_tabela("usuarios", pd.DataFrame([{
                "login": "admin", "senha_hash": auth.gerar_hash(senha_admin), "perfil": "ADMIN",
                "escopo": "*", "nome": "Monitoria e Desempenho", "ativo": "S", "criado_em": agora_txt(),
            }]))
        adm = self.t["usuarios"]
        adm = adm[adm["login"] == "admin"]
        self.senha_admin_padrao = not adm.empty and auth.conferir(senha_admin, adm["senha_hash"].iat[0])

    def recarregar(self) -> None:
        novos = {nome: self.s.ler(nome) for nome in TABELAS}
        with self.lock:
            nao_gravadas = self.pendentes + self.em_voo
            if nao_gravadas:
                extra = pd.DataFrame(nao_gravadas, columns=TABELAS["tratativas"])
                tr = pd.concat([novos["tratativas"], extra], ignore_index=True)
                novos["tratativas"] = tr.drop_duplicates("id_evento", keep="first")
            if self.transf_recentes:
                extra = pd.DataFrame(self.transf_recentes, columns=TABELAS["transferencias"])
                novos["transferencias"] = pd.concat([novos["transferencias"], extra], ignore_index=True) \
                    .drop_duplicates("id_transf", keep="first")
                self.transf_recentes = self.transf_recentes[-5000:]
            self.t = novos
            self.ultima_recarga = time.time()

    def recarregar_se_preciso(self) -> None:
        if time.time() - self.ultima_recarga > self.RECARGA_AUTOMATICA:
            self.recarregar()

    def tabela(self, nome: str) -> pd.DataFrame:
        with self.lock:
            if nome not in self.t:  # tabela nova criada depois que o app subiu
                self.t[nome] = self.s.ler(nome)
            return self.t[nome].copy()

    def salvar_tabela(self, nome: str, df: pd.DataFrame) -> None:
        """Sobrescreve uma tabela pequena (usuarios, status, campanhas)."""
        df = df.fillna("").astype(str)
        self.s.sobrescrever(nome, df)
        with self.lock:
            self.t[nome] = df.reset_index(drop=True)

    # ------------------------------------------------------------ tratativas
    def registrar_tratativas(self, linhas: list[dict], usuario: str, consultor: str) -> int:
        if not linhas:
            return 0
        momento = agora_txt()
        eventos = []
        for l in linhas:
            eventos.append({
                "id_evento": uuid.uuid4().hex[:16],
                "data_hora": momento,
                "id_cliente": l["id_cliente"],
                "id_campanha": l["id_campanha"],
                "loja_cod": l["loja_cod"],
                "status": l["status"],
                "observacao": (l.get("observacao") or "").strip(),
                "data_retorno": l.get("data_retorno") or "",
                "consultor": consultor.strip(),
                "usuario": usuario,
            })
        df = pd.DataFrame(eventos, columns=TABELAS["tratativas"])
        if not self.s.remoto:
            self.s.acrescentar("tratativas", df)
        with self.lock:
            self.t["tratativas"] = pd.concat([self.t["tratativas"], df], ignore_index=True)
            if self.s.remoto:
                self.pendentes.extend(eventos)
        return len(eventos)

    # -------------------------------------------------------- transferências
    def lojas_atuais(self, ids) -> dict[str, str]:
        """{id_cliente: código da loja onde ele está agora}."""
        from .metricas import transferencias_ativas

        ids = set(ids)
        with self.lock:
            c, t = self.t["clientes"], self.tabela("transferencias")
        c = c[c["id_cliente"].isin(ids)]
        t = transferencias_ativas(t[t["id_cliente"].isin(ids)])
        return dict(zip(c["id_cliente"], c["loja_cod"])) | dict(zip(t["id_cliente"], t["destino_cod"]))

    def _carteira(self, ids) -> pd.DataFrame:
        from .metricas import medir, passagens

        c = self.t["clientes"]
        pas = passagens(c[c["id_cliente"].isin(set(ids))], self.tabela("transferencias"))
        return medir(pas, self.t["tratativas"], self.t["status"])[0]

    def _gravar_transferencias(self, regs: list[dict]) -> None:
        """Grava na hora (não entra na fila): só muda a memória se a planilha aceitou. Chamar com o lock."""
        df = pd.DataFrame(regs, columns=TABELAS["transferencias"])
        self.s.acrescentar("transferencias", df)
        self.t["transferencias"] = pd.concat([self.tabela("transferencias"), df], ignore_index=True)
        self.transf_recentes.extend(regs)

    def transferir(self, pares: list[tuple[str, dict]], motivo: str, observacao: str, u: dict) -> tuple[int, int]:
        """pares: (id_cliente, {loja_cod, loja_nome, coordenador, regional} de destino).
        Confere tudo de novo na hora de gravar (a loja pode ter tabulado enquanto o coordenador escolhia).
        Devolve (transferidos, recusados)."""
        from .metricas import motivo_bloqueio

        if not pares:
            return 0, 0
        with self.lock:
            est = self._carteira([i for i, _ in pares])
            est = est[est["atual"]]
            est["bloqueio"] = motivo_bloqueio(est, self.t["status"])
            est = est.set_index("id_cliente")
            momento, lote, regs = agora_txt(), uuid.uuid4().hex[:10], []
            for i, d in dict(pares).items():
                if i not in est.index:
                    continue
                o = est.loc[i]
                if o["bloqueio"] or o["loja_cod"] == d["loja_cod"] or not _no_escopo(o, u) or not _no_escopo(d, u):
                    continue
                regs.append({
                    "id_transf": uuid.uuid4().hex[:16], "data_hora": momento, "id_lote": lote, "id_cliente": i,
                    "id_campanha": o["id_campanha"], "status_saida": o["status_atual"], "motivo": motivo,
                    "observacao": observacao.strip(), "origem_cod": o["loja_cod"], "origem_nome": o["loja_nome"],
                    "origem_coord": o["coordenador"], "origem_regional": o["regional"],
                    "destino_cod": d["loja_cod"], "destino_nome": d["loja_nome"], "destino_coord": d["coordenador"],
                    "destino_regional": d["regional"], "usuario": u["login"], "perfil": u["perfil"], "desfaz": ""})
            if regs:
                self._gravar_transferencias(regs)
        return len(regs), len(pares) - len(regs)

    def desfazer_transferencias(self, ids_transf: list[str], u: dict) -> tuple[int, int]:
        """Cancela transferências enquanto a loja nova não registrou nada. Devolve (desfeitas, recusadas)."""
        with self.lock:
            t = self.tabela("transferencias")
            t = t[t["id_transf"].isin(set(ids_transf)) & (t["desfaz"] == "")]
            pas = self._carteira(t["id_cliente"])
            livres = set(pas.loc[pas["atual"] & pas["ultima_tratativa"].eq(""), "id_transf"]) - {""}
            momento, regs = agora_txt(), []
            for x in t[t["id_transf"].isin(livres)].to_dict("records"):
                origem = {"coordenador": x["origem_coord"], "regional": x["origem_regional"]}
                destino = {"coordenador": x["destino_coord"], "regional": x["destino_regional"]}
                if _no_escopo(origem, u) and _no_escopo(destino, u):
                    regs.append(x | {"id_transf": uuid.uuid4().hex[:16], "data_hora": momento,
                                     "usuario": u["login"], "perfil": u["perfil"], "desfaz": x["id_transf"]})
            if regs:
                self._gravar_transferencias(regs)
        return len(regs), len(set(ids_transf)) - len(regs)

    def _laco_gravacao(self) -> None:
        espera = self.INTERVALO_GRAVACAO
        while True:
            time.sleep(espera)
            with self.lock:
                if not self.pendentes:
                    continue
                self.em_voo, self.pendentes = self.pendentes, []
            try:
                self.s.acrescentar("tratativas", pd.DataFrame(self.em_voo, columns=TABELAS["tratativas"]))
                with self.lock:
                    self.ultima_gravacao = f"{agora_txt()} ({len(self.em_voo)} registros)"
                    self.em_voo = []
                    self.erro_gravacao = None
                espera = self.INTERVALO_GRAVACAO
            except Exception as e:  # cota, rede: devolve para a fila e tenta de novo
                with self.lock:
                    self.pendentes = self.em_voo + self.pendentes
                    self.em_voo = []
                    self.erro_gravacao = f"{agora_txt()}: {e}"
                espera = min(espera * 2, 120)

    def gravar_pendentes_agora(self) -> None:
        if not self.s.remoto:
            return
        with self.lock:
            lote, self.pendentes = self.pendentes, []
        if lote:
            try:
                self.s.acrescentar("tratativas", pd.DataFrame(lote, columns=TABELAS["tratativas"]))
            except Exception:
                with self.lock:
                    self.pendentes = lote + self.pendentes
                raise

    def excluir_campanha(self, id_camp: str, so_tratativas: bool = False) -> dict[str, int]:
        """Apaga de vez uma base: tratativas, clientes e a linha da campanha (ou só as tratativas).
        Lê cada aba do armazenamento antes de regravar, para não perder o que já foi gravado.
        Devolve quantas linhas saíram de cada aba."""
        # zerar só o histórico mantém cada cliente na loja em que está hoje
        tabelas = ["tratativas"] + ([] if so_tratativas else ["clientes", "campanhas", "transferencias"])
        removidas = {}
        with self.lock:  # segura novos registros enquanto regrava
            self.pendentes = [e for e in self.pendentes if e["id_campanha"] != id_camp]
            if not so_tratativas:
                self.transf_recentes = [e for e in self.transf_recentes if e["id_campanha"] != id_camp]
            for nome in tabelas:
                df = self.s.ler(nome)
                fica = df[df["id_campanha"] != id_camp]
                removidas[nome] = len(df) - len(fica)
                if removidas[nome]:
                    self.s.sobrescrever(nome, fica)
                if nome == "tratativas":  # memória = gravado + o que ainda está na fila
                    extra = pd.DataFrame(self.pendentes + self.em_voo, columns=TABELAS["tratativas"])
                    extra = extra[extra["id_campanha"] != id_camp]
                    fica = pd.concat([fica, extra], ignore_index=True).drop_duplicates("id_evento")
                self.t[nome] = fica.reset_index(drop=True)
        return removidas

    def corrigir_campo(self, id_camp: str, campo: str, coluna_extra: str) -> int:
        """Base já carregada com uma coluna no lugar errado (ex.: CPF foi parar nas colunas a mais):
        copia `coluna_extra` (dentro de extras) para `campo` (documento/telefone) e tira de extras.
        Devolve quantos clientes foram corrigidos."""
        import re

        def _mover(txt: str):
            ex = extras_para_dict(txt)
            valor = str(ex.pop(coluna_extra, "") or "")
            return valor, (json.dumps(ex, ensure_ascii=False) if ex else "")

        with self.lock:
            df = self.s.ler("clientes")
            m = df["id_campanha"] == id_camp
            mov = df.loc[m, "extras"].map(_mover)
            valor = mov.str[0].map(lambda v: re.sub(r"\D", "", re.sub(r"\.0$", "", v)))
            if campo == "documento":  # CPF que perdeu o zero à esquerda no Excel
                valor = valor.where(~valor.str.len().between(8, 10), valor.str.zfill(11))
            tem = valor != ""
            idx = valor[tem].index
            df.loc[idx, campo] = valor[tem]
            df.loc[m, "extras"] = mov.str[1]
            self.s.sobrescrever("clientes", df)
            self.t["clientes"] = df.reset_index(drop=True)
        return len(idx)

    def fila(self) -> int:
        with self.lock:
            return len(self.pendentes) + len(self.em_voo)

    # ------------------------------------------------------------- campanhas
    def registrar_download(self, login: str, perfil: str, id_campanha: str, nome_base: str,
                           qtd: int, filtro: str) -> None:
        reg = pd.DataFrame([{"data_hora": agora_txt(), "login": login, "perfil": perfil, "id_campanha": id_campanha,
                             "nome_base": nome_base, "qtd_clientes": str(qtd), "filtro": filtro}])
        self.s.acrescentar("downloads", reg)
        with self.lock:
            self.t["downloads"] = pd.concat([self.tabela("downloads"), reg], ignore_index=True)

    def carregar_campanha(self, nome: str, descricao: str, base: pd.DataFrame, usuario: str,
                          canal: str = "LOJA") -> str:
        """base já mapeada com as colunas de 'clientes' (sem id_cliente/id_campanha)."""
        id_camp = "C" + agora().strftime("%Y%m%d%H%M%S")
        base = base.reset_index(drop=True).copy()
        base["id_campanha"] = id_camp
        base["id_cliente"] = [f"{id_camp}-{i + 1:06d}" for i in range(len(base))]
        cols = TABELAS["clientes"]
        base = base.reindex(columns=cols).fillna("").astype(str)
        self.s.acrescentar("clientes", base)
        camp = pd.DataFrame([{
            "id_campanha": id_camp, "nome": nome.strip(), "descricao": descricao.strip(),
            "data_carga": agora_txt(), "carregado_por": usuario, "qtd_clientes": str(len(base)), "ativa": "S",
            "canal": canal,
        }])
        self.s.acrescentar("campanhas", camp)
        with self.lock:
            self.t["clientes"] = pd.concat([self.t["clientes"], base], ignore_index=True)
            self.t["campanhas"] = pd.concat([self.t["campanhas"], camp], ignore_index=True)
        return id_camp

    # ----------------------------------------------------------------- lojas
    def lojas(self, id_camp: str = "") -> pd.DataFrame:
        """Uma linha por loja (código, nome, coordenador, regional). Se a hierarquia mudou entre as bases, vale a da
        base `id_camp`, depois a da carga mais recente. Loja sem clientes em nenhuma base vem do cadastro de lojas."""
        cols = ["loja_cod", "loja_nome", "coordenador", "regional"]
        c = self.tabela("clientes")[["id_campanha"] + cols].drop_duplicates()
        c = c.assign(_p=c["id_campanha"].eq(id_camp)).sort_values(["_p", "id_campanha"], ascending=False)
        c = pd.concat([c[cols], self.tabela("lojas")[cols]], ignore_index=True)
        return c[c["loja_cod"] != ""].drop_duplicates("loja_cod").sort_values("loja_cod", ignore_index=True)

    # ----------------------------------------------------------- consultores
    def nomes_consultores(self) -> dict[str, str]:
        c = self.tabela("consultores")
        return dict(zip(c["codigo"], c["nome"]))

    # -------------------------------------------------------------- usuários
    def login(self, login: str, senha: str) -> dict | None:
        u = self.tabela("usuarios")
        u = u[(u["login"].str.strip().str.lower() == login.strip().lower()) & (u["ativo"] == "S")]
        if u.empty:
            return None
        reg = u.iloc[0].to_dict()
        return reg if auth.conferir(senha, reg["senha_hash"]) else None

    def criar_logins(self, novos: pd.DataFrame) -> pd.DataFrame:
        """novos: login, perfil, escopo, nome. Devolve a lista com as senhas em texto
        (única vez em que aparecem). Logins já existentes são ignorados."""
        u = self.tabela("usuarios")
        existentes = set(u["login"].str.lower())
        novos = novos[~novos["login"].str.lower().isin(existentes)].drop_duplicates("login").copy()
        if novos.empty:
            return novos.assign(senha="")
        novos["senha"] = [auth.senha_aleatoria() for _ in range(len(novos))]
        gravar = novos.assign(
            senha_hash=novos["senha"].map(auth.gerar_hash), ativo="S", criado_em=agora_txt()
        )
        self.salvar_tabela("usuarios", pd.concat([u, gravar[TABELAS["usuarios"]]], ignore_index=True))
        return novos[["login", "senha", "perfil", "escopo", "nome"]]

    def redefinir_senha(self, login: str, senha: str | None = None) -> str:
        senha = senha or auth.senha_aleatoria()
        u = self.tabela("usuarios")
        u.loc[u["login"] == login, "senha_hash"] = auth.gerar_hash(senha)
        self.salvar_tabela("usuarios", u)
        return senha


def _no_escopo(loja, u: dict) -> bool:
    """O login pode mexer nesta loja? Coordenador: a coordenação dele; Regional: a regional; Admin: todas."""
    esc = str(u.get("escopo", "")).upper()
    return {"ADMIN": True, "COORDENADOR": str(loja["coordenador"]).upper() == esc,
            "REGIONAL": str(loja["regional"]).upper() == esc}.get(u.get("perfil"), False)


def extras_para_dict(txt: str) -> dict:
    if not txt:
        return {}
    try:
        return json.loads(txt)
    except Exception:
        return {"extras": txt}

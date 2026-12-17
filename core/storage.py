"""Armazenamento em tabelas simples (sem banco de dados).

Dois back-ends com a mesma interface:
- LocalStorage: arquivos CSV numa pasta (para testes e uso interno).
- GSheetsStorage: uma planilha Google com uma aba por tabela (produção no Streamlit Cloud).

Tudo é gravado como texto, para não perder zero à esquerda de CPF, telefone e código de loja.
"""
from __future__ import annotations

import threading
from pathlib import Path

import pandas as pd

TABELAS: dict[str, list[str]] = {
    "usuarios": ["login", "senha_hash", "perfil", "escopo", "nome", "ativo", "criado_em"],
    "status": ["ordem", "status", "grupo", "conta_contato", "convertido", "final", "exige_retorno", "ativo",
               "permite_transferir"],  # S, N ou V (só com retorno vencido); vazio = regra padrão (metricas.regra_transferir)
    "campanhas": ["id_campanha", "nome", "descricao", "data_carga", "carregado_por", "qtd_clientes", "ativa",
                  "canal"],  # canal: LOJA (vazio = LOJA) ou CALL CENTER
    "clientes": [
        "id_cliente", "id_campanha", "loja_cod", "loja_nome", "coordenador", "regional",
        "nome", "documento", "telefone1", "telefone2", "telefone3", "extras",
    ],
    "consultores": ["codigo", "nome", "loja_cod", "atualizado_em"],
    # lojas da Hierarquia Matriz: permite login e transferência para loja que ainda não tem clientes em nenhuma base
    "lojas": ["loja_cod", "loja_nome", "coordenador", "regional", "atualizado_em"],
    "tratativas": [
        "id_evento", "data_hora", "id_cliente", "id_campanha", "loja_cod",
        "status", "observacao", "data_retorno", "consultor", "usuario",
    ],
    # troca de clientes entre lojas: só acréscimo. A aba "clientes" nunca muda; a loja atual é o destino da
    # última transferência válida. Linha com `desfaz` preenchido cancela a transferência daquele id.
    "transferencias": [
        "id_transf", "data_hora", "id_lote", "id_cliente", "id_campanha", "status_saida", "motivo", "observacao",
        "origem_cod", "origem_nome", "origem_coord", "origem_regional",
        "destino_cod", "destino_nome", "destino_coord", "destino_regional", "usuario", "perfil", "desfaz",
    ],
    # quem baixou base com dados de clientes (arquivo do discador)
    "downloads": ["data_hora", "login", "perfil", "id_campanha", "nome_base", "qtd_clientes", "filtro"],
}


def _vazio(tabela: str) -> pd.DataFrame:
    return pd.DataFrame(columns=TABELAS[tabela], dtype=str)


def _normalizar(df: pd.DataFrame, tabela: str) -> pd.DataFrame:
    cols = TABELAS[tabela]
    df = df.copy()
    for c in cols:
        if c not in df.columns:
            df[c] = ""
    return df[cols].fillna("").astype(str)


class LocalStorage:
    remoto = False

    def __init__(self, pasta: Path):
        self.pasta = Path(pasta)
        self.pasta.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.descricao = f"Arquivos CSV em {self.pasta}"

    def _arq(self, tabela: str) -> Path:
        return self.pasta / f"{tabela}.csv"

    def ler(self, tabela: str) -> pd.DataFrame:
        arq = self._arq(tabela)
        if not arq.exists():
            return _vazio(tabela)
        df = pd.read_csv(arq, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        return _normalizar(df, tabela)

    def acrescentar(self, tabela: str, df: pd.DataFrame) -> None:
        if df.empty:
            return
        df = _normalizar(df, tabela)
        arq = self._arq(tabela)
        with self._lock:
            novo = not arq.exists()
            if not novo:  # arquivo de versão anterior, com menos colunas: regrava no formato atual
                with open(arq, encoding="utf-8-sig") as f:
                    cab = f.readline().strip().split(",")
                if cab != TABELAS[tabela]:
                    antigo = pd.read_csv(arq, dtype=str, keep_default_na=False, encoding="utf-8-sig")
                    _normalizar(antigo, tabela).to_csv(arq, index=False, encoding="utf-8-sig")
            df.to_csv(arq, mode="a", header=novo, index=False, encoding="utf-8-sig")

    def sobrescrever(self, tabela: str, df: pd.DataFrame) -> None:
        df = _normalizar(df, tabela)
        with self._lock:
            df.to_csv(self._arq(tabela), index=False, encoding="utf-8-sig")


class GSheetsStorage:
    """Uma planilha Google, uma aba por tabela. Acesso por conta de serviço."""

    remoto = True
    LOTE = 5000  # linhas por chamada de API

    def __init__(self, credenciais: dict, chave_planilha: str):
        import gspread

        self._gc = gspread.service_account_from_dict(credenciais)
        self._sh = self._gc.open_by_key(chave_planilha)
        self._abas: dict[str, object] = {}
        self._lock = threading.Lock()
        self.descricao = f"Google Sheets: {self._sh.title}"

    def _aba(self, tabela: str):
        if tabela in self._abas:
            return self._abas[tabela]
        import gspread

        cols = TABELAS[tabela]
        try:
            ws = self._sh.worksheet(tabela)
            cab = [c for c in ws.row_values(1) if c != ""]
            if cab != cols and cab == cols[: len(cab)]:
                # aba de versão anterior: acrescenta no cabeçalho as colunas novas (sempre no fim)
                if ws.col_count < len(cols):
                    ws.resize(cols=len(cols))
                ws.update([cols], "A1", value_input_option="RAW")
        except gspread.WorksheetNotFound:
            ws = self._sh.add_worksheet(title=tabela, rows=1, cols=len(cols))
            ws.update([cols], "A1", value_input_option="RAW")
        self._abas[tabela] = ws
        return ws

    def ler(self, tabela: str) -> pd.DataFrame:
        valores = self._aba(tabela).get_all_values()
        if len(valores) <= 1:
            return _vazio(tabela)
        cab, linhas = valores[0], valores[1:]
        largura = len(cab)
        linhas = [(l + [""] * largura)[:largura] for l in linhas]
        return _normalizar(pd.DataFrame(linhas, columns=cab), tabela)

    def acrescentar(self, tabela: str, df: pd.DataFrame) -> None:
        if df.empty:
            return
        df = _normalizar(df, tabela)
        ws = self._aba(tabela)
        valores = df.values.tolist()
        with self._lock:
            for i in range(0, len(valores), self.LOTE):
                ws.append_rows(valores[i : i + self.LOTE], value_input_option="RAW",
                               insert_data_option="INSERT_ROWS", table_range="A1")

    def sobrescrever(self, tabela: str, df: pd.DataFrame) -> None:
        df = _normalizar(df, tabela)
        ws = self._aba(tabela)
        valores = [TABELAS[tabela]] + df.values.tolist()
        linhas = max(len(valores), 2)
        with self._lock:
            # grava por cima e só depois corta as linhas que sobraram: a aba nunca fica vazia no meio do caminho
            if ws.row_count < linhas:
                ws.resize(rows=linhas)
            for i in range(0, len(valores), self.LOTE):
                ws.update(valores[i : i + self.LOTE], f"A{i + 1}", value_input_option="RAW")
            if len(valores) < 2:
                ws.batch_clear([f"A2:{chr(64 + len(TABELAS[tabela]))}2"])
            ws.resize(rows=linhas, cols=len(TABELAS[tabela]))

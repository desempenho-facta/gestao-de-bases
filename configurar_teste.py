"""Monta o .streamlit/secrets.toml do SEU computador para o ambiente de teste.

Uso:
    python configurar_teste.py "C:\\caminho\\chave-conta-teste.json" "URL ou ID da planilha de teste"

- Usa a chave JSON da conta de serviço de TESTE e a planilha de TESTE.
- Mantém admin_senha_inicial e chave_sessao do secrets.toml atual.
- Guarda o secrets.toml anterior em .streamlit/secrets_anterior_<data>.toml (não vai para o GitHub).
- Testa a conexão e confirma que a conta de teste NÃO abre a planilha anterior (isolamento).
Não mostra a chave privada na tela.
"""
import json
import re
import shutil
import sys
import tomllib
from datetime import datetime
from pathlib import Path

PASTA = Path(__file__).resolve().parent / ".streamlit"
SECRETS = PASTA / "secrets.toml"


def _id_planilha(txt: str) -> str:
    m = re.search(r"/d/([A-Za-z0-9_-]{20,})", txt)
    return m.group(1) if m else txt.strip()


def _toml(v) -> str:
    return json.dumps(str(v), ensure_ascii=False)  # string JSON é válida como string TOML


def main() -> None:
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    chave = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    id_teste = _id_planilha(sys.argv[2])
    if chave.get("type") != "service_account":
        sys.exit("O arquivo informado não é uma chave JSON de conta de serviço.")

    atual = tomllib.loads(SECRETS.read_text(encoding="utf-8")) if SECRETS.exists() else {}
    id_anterior = atual.get("gsheets", {}).get("spreadsheet_key", "")
    if id_anterior == id_teste:
        id_anterior = ""

    linhas = [
        "# Ambiente de TESTE (só neste computador). Gerado por configurar_teste.py",
        'ambiente = "teste"',
        "",
        f"admin_senha_inicial = {_toml(atual.get('admin_senha_inicial', 'admin123'))}",
        f"chave_sessao = {_toml(atual.get('chave_sessao', 'teste-' + datetime.now().strftime('%Y%m%d%H%M%S')))}",
        "",
        "[gsheets]",
        f"spreadsheet_key = {_toml(id_teste)}",
        "",
        "[gcp_service_account]",
    ] + [f"{k} = {_toml(v)}" for k, v in chave.items()]
    novo = "\n".join(linhas) + "\n"
    tomllib.loads(novo)  # garante que o arquivo é válido antes de gravar

    if SECRETS.exists():
        copia = PASTA / f"secrets_anterior_{datetime.now():%Y%m%d_%H%M%S}.toml"
        shutil.copy2(SECRETS, copia)
        print(f"secrets.toml anterior guardado em {copia.name}")
    SECRETS.write_text(novo, encoding="utf-8")
    print(f"secrets.toml de TESTE gravado (conta {chave['client_email']}).")

    import gspread

    gc = gspread.service_account_from_dict(chave)
    try:
        sh = gc.open_by_key(id_teste)
        print(f"OK: a conta de teste abre a planilha '{sh.title}'.")
    except Exception as e:  # noqa: BLE001
        print(f"ERRO ao abrir a planilha de teste: {type(e).__name__}. Ela foi compartilhada com "
              f"{chave['client_email']} como Editor? O ID está certo?")
        return
    if id_anterior:
        try:
            gc.open_by_key(id_anterior)
            print("ATENÇÃO: a conta de teste também abre a planilha anterior (produção?). "
                  "Tire o compartilhamento dela com a conta de teste.")
        except Exception:  # noqa: BLE001
            print("OK: a conta de teste NÃO abre a planilha anterior (isolamento confirmado).")


if __name__ == "__main__":
    main()

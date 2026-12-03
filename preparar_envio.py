"""Monta a pasta envio_github/ só com os arquivos que podem ir para o GitHub.

Pelo site do GitHub o .gitignore não vale: tudo o que for arrastado sobe. Por isso o envio
sai desta pasta limpa, que nunca tem credenciais (secrets.toml) nem dados (pasta dados/).

Uso:  python preparar_envio.py
"""
import shutil
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
DESTINO = RAIZ / "envio_github"

ARQUIVOS = [
    "app.py", "requirements.txt", "README.md", ".gitignore", "gerar_base_exemplo.py", "preparar_envio.py",
    ".streamlit/config.toml", ".streamlit/secrets.toml.example",
    "exemplo/base_exemplo.xlsx",
]
PASTAS = {"core": "*.py", "paginas": "*.py", "assets": "*.png"}

if DESTINO.exists():
    shutil.rmtree(DESTINO)

copiados = []
for rel in ARQUIVOS:
    origem = RAIZ / rel
    if origem.exists():
        (DESTINO / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(origem, DESTINO / rel)
        copiados.append(rel)
for pasta, padrao in PASTAS.items():
    for origem in sorted((RAIZ / pasta).glob(padrao)):
        rel = f"{pasta}/{origem.name}"
        (DESTINO / pasta).mkdir(parents=True, exist_ok=True)
        shutil.copy2(origem, DESTINO / rel)
        copiados.append(rel)

proibidos = [p for p in DESTINO.rglob("*") if p.name == "secrets.toml" or "dados" in p.parts]
assert not proibidos, f"Arquivo que não pode subir: {proibidos}"

print(f"{len(copiados)} arquivos em {DESTINO}")
for rel in copiados:
    print("  ", rel)
print("\nArraste o CONTEÚDO desta pasta (não a pasta em si) para a página de upload do GitHub.")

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
    "app.py", "requirements.txt", "README.md", ".gitignore", "gerar_base_exemplo.py", "preparar_envio.py", "configurar_teste.py",
    ".streamlit/config.toml", ".streamlit/secrets.toml.example",
    "exemplo/base_exemplo.xlsx", "exemplo/modelo_consultores.xlsx",
    "VERSOES.md",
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

proibidos = [p for p in DESTINO.rglob("*")
             if (p.name.startswith("secrets") and p.suffix == ".toml") or p.suffix == ".json" or "dados" in p.parts]
assert not proibidos, f"Arquivo que não pode subir: {proibidos}"

print(f"{len(copiados)} arquivos em {DESTINO}")
for rel in copiados:
    print("  ", rel)

# cópia de segurança desta versão, para voltar atrás se a publicação der problema
import re  # noqa: E402

versao = re.search(r'VERSAO = "([^"]+)"', (RAIZ / "core" / "comum.py").read_text(encoding="utf-8")).group(1)
pasta_versoes = RAIZ / "versoes"
pasta_versoes.mkdir(exist_ok=True)
zip_versao = pasta_versoes / f"gestao-bases-lojas_v{versao}"
ja_existia = zip_versao.with_suffix(".zip").exists()
shutil.make_archive(str(zip_versao), "zip", DESTINO)
print(f"\nVersão {versao}: cópia guardada em {zip_versao}.zip")
if ja_existia:
    print("  (essa versão já tinha cópia e ela foi substituída; se a anterior já estava no ar, "
          "aumente VERSAO em core/comum.py e rode de novo)")
if "## " + versao not in (RAIZ / "VERSOES.md").read_text(encoding="utf-8"):
    print(f"  ATENÇÃO: registre a versão {versao} em VERSOES.md antes de enviar.")
print("\nArraste o CONTEÚDO da pasta envio_github (não a pasta em si) para a página de upload do GitHub.")

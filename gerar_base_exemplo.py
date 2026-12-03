"""Gera uma base fictícia (dados inventados) para testar o sistema."""
import random
from pathlib import Path

import pandas as pd

random.seed(7)
REGIONAIS = {"ANA": ["CARLA", "BRUNO"], "PAULO": ["DIEGO", "ELISA"]}
NOMES = ["MARIA", "JOSE", "ANA", "JOAO", "ANTONIO", "FRANCISCA", "CARLOS", "PAULA", "LUCAS", "JULIANA"]
SOBRENOMES = ["SILVA", "SANTOS", "OLIVEIRA", "SOUZA", "PEREIRA", "LIMA", "COSTA", "RIBEIRO"]

linhas = []
cod = 9000
for regional, coords in REGIONAIS.items():
    for coord in coords:
        for _ in range(3):
            cod += 1
            for _ in range(random.randint(25, 45)):
                linhas.append({
                    "COD_LOJA": cod,
                    "LOJA": f"LOJA TESTE {cod}",
                    "COORDENADOR": coord,
                    "REGIONAL": regional,
                    "NOME_CLIENTE": f"{random.choice(NOMES)} {random.choice(SOBRENOMES)} {random.choice(SOBRENOMES)}",
                    "CPF": f"{random.randint(0, 99999999999):011d}",
                    "TELEFONE1": f"51 9{random.randint(10000000, 99999999)}",
                    "TELEFONE2": random.choice(["", f"51 9{random.randint(10000000, 99999999)}"]),
                    "PRODUTO": random.choice(["REFIN", "PORTABILIDADE", "NOVO"]),
                    "MARGEM_DISPONIVEL": round(random.uniform(50, 900), 2),
                })

saida = Path(__file__).parent / "exemplo" / "base_exemplo.xlsx"
saida.parent.mkdir(exist_ok=True)
pd.DataFrame(linhas).to_excel(saida, index=False)
print(f"{len(linhas)} clientes em {saida}")

# modelo do cadastro de consultores (Administração → Consultores): 2 consultores por loja de teste
consultores = []
cod_consultor = 8700
for loja in sorted({l["COD_LOJA"] for l in linhas}):
    for _ in range(2):
        cod_consultor += 1
        consultores.append({"COD_CONSULTOR": cod_consultor,
                            "NOME_CONSULTOR": f"{random.choice(NOMES)} {random.choice(SOBRENOMES)}",
                            "COD_LOJA": loja})
saida_c = saida.parent / "modelo_consultores.xlsx"
pd.DataFrame(consultores).to_excel(saida_c, index=False)
print(f"{len(consultores)} consultores em {saida_c}")

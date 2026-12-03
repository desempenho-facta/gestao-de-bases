"""Senhas com hash (PBKDF2). A senha em texto nunca é gravada."""
from __future__ import annotations

import hashlib
import hmac
import secrets

ITERACOES = 120_000
ALFABETO = "abcdefghjkmnpqrstuvwxyz23456789"  # sem 0/o/1/l/i para evitar confusão


def gerar_hash(senha: str) -> str:
    sal = secrets.token_hex(8)
    h = hashlib.pbkdf2_hmac("sha256", senha.encode(), sal.encode(), ITERACOES).hex()
    return f"{sal}${h}"


def conferir(senha: str, senha_hash: str) -> bool:
    try:
        sal, h = senha_hash.split("$", 1)
    except ValueError:
        return False
    calc = hashlib.pbkdf2_hmac("sha256", senha.encode(), sal.encode(), ITERACOES).hex()
    return hmac.compare_digest(calc, h)


def senha_aleatoria(tamanho: int = 7) -> str:
    return "".join(secrets.choice(ALFABETO) for _ in range(tamanho))

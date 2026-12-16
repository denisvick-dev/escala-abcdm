"""Normalização de texto compartilhada pelos módulos do portal."""

from __future__ import annotations

import unicodedata


def normalizar(texto: object) -> str:
    """Converte para maiúsculas, remove acentos e colapsa espaços.

    Usado para comparar nomes de colaboradores, títulos de abas e
    identificadores de login de forma independente de acentuação e caixa
    (ex.: "SÃO BERNARDO" == "SAO BERNARDO").
    """
    base = unicodedata.normalize("NFKD", str(texto if texto is not None else ""))
    sem_acento = "".join(c for c in base if not unicodedata.combining(c))
    return " ".join(sem_acento.upper().split())

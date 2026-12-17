"""Marca de "última atualização real" dos dados em cache.

As funções ``carregar_escala`` / ``carregar_equipe`` usam ``st.cache_data``
com TTL: quando o cache acerta, o corpo da função não roda. Este módulo
registra o instante em que a fonte foi **realmente** consultada, para as
páginas exibirem "atualizado há X min" e oferecerem um botão de atualizar
que limpa o cache e recarrega da planilha.
"""

from __future__ import annotations

import time

#: chave → timestamp (``time.time()``) da última consulta à fonte.
_MARCAS: dict[str, float] = {}


def registrar(chave: str) -> None:
    """Marca ``chave`` como recém-atualizada (chamar só após um fetch real)."""
    _MARCAS[chave] = time.time()


def texto(chave: str) -> str | None:
    """Rótulo legível da última atualização (``None`` se nunca buscou)."""
    marca = _MARCAS.get(chave)
    if not marca:
        return None
    minutos = int((time.time() - marca) // 60)
    if minutos < 1:
        return "atualizado agora"
    if minutos == 1:
        return "atualizado há 1 min"
    return f"atualizado há {minutos} min"

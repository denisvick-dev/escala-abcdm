"""Prévias da Visão Geral (``pages/home.py``).

As fontes oficiais de produção, consultivo e indicadores ainda não foram
conectadas a este repositório. Enquanto isso, as funções abaixo devolvem
``ok=False`` com um motivo claro, para que a página inicial degrade com
avisos em vez de quebrar.
"""

from __future__ import annotations

from typing import Any

_FONTE_PENDENTE = (
    "Fonte de dados ainda não conectada ao portal "
    "(implemente em utils/_home_data.py)."
)


def _indisponivel() -> dict[str, Any]:
    return {"ok": False, "motivo": _FONTE_PENDENTE}


def resumo_producao(
    nome: str = "", login: str = "", user: str = "", is_admin: bool = False
) -> dict[str, Any]:
    """Prévia de produção (pontos, O.S., projeção) do técnico/operacao."""
    return _indisponivel()


def resumo_consultivo(
    nome: str = "", login: str = "", user: str = "", is_admin: bool = False
) -> dict[str, Any]:
    """Prévia de consultivos/vendas do técnico/operacao."""
    return _indisponivel()


def resumo_indicadores(login: str = "", user: str = "") -> dict[str, Any]:
    """Prévia dos indicadores (KPIs) do técnico."""
    return _indisponivel()

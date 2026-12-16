"""Visão administrativa da escala (``Equipe inteira``).

Renderizado em ``pages/folgas.py`` para perfis administrativos: resumo do
dia de toda a equipe, tabela de folgas e detalhe dia a dia.
"""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from components.componentes import render_kpi, render_section_header
from ._folgas import FOLGAS
from ._texto import normalizar

_FUSO = ZoneInfo("America/Sao_Paulo")


def _status(registro: dict, hoje: date) -> str:
    return str(registro.get("dias", {}).get(hoje, "") or "").strip().upper()


def render_admin_dashboard(records: list[dict], datas: list[date]) -> None:
    """Renderiza o painel da equipe inteira."""
    hoje = datetime.now(_FUSO).date()

    render_section_header(
        "🛡️",
        "Escala da equipe inteira",
        badge=f"{len(records)} colaboradores no período",
    )

    em_folga = sum(1 for registro in records if _status(registro, hoje) in FOLGAS)
    trabalhando = sum(1 for registro in records if _status(registro, hoje) == "T")
    outros = len(records) - em_folga - trabalhando

    k1, k2, k3 = st.columns(3)
    render_kpi(
        k1, "Em folga hoje", str(em_folga), sub="F · FC · FF", tema="verde",
        colorida=True,
    )
    render_kpi(
        k2, "Trabalhando hoje", str(trabalhando), sub="Código T", tema="azul",
        colorida=True,
    )
    render_kpi(
        k3, "Outros status hoje", str(outros), sub="Férias, plantão, afastamento…",
        tema="laranja", colorida=True,
    )

    linhas: list[dict] = []
    for registro in sorted(records, key=lambda item: normalizar(item["nome"])):
        folgas_futuras = sorted(
            data
            for data, codigo in registro.get("dias", {}).items()
            if data >= hoje and str(codigo).upper() in FOLGAS
        )
        total_folgas = sum(
            1
            for codigo in registro.get("dias", {}).values()
            if str(codigo).upper() in FOLGAS
        )
        linhas.append(
            {
                "Colaborador": registro["nome"],
                "RE": registro["re"],
                "Função": registro["funcao"],
                "Grupo": registro["grupo"],
                "Hoje": _status(registro, hoje) or "—",
                "Próxima folga": (
                    folgas_futuras[0].strftime("%d/%m") if folgas_futuras else "—"
                ),
                "Folgas no período": total_folgas,
            }
        )

    st.dataframe(pd.DataFrame(linhas), hide_index=True, width="stretch")

    with st.expander("📋 Detalhe dia a dia de todos os colaboradores"):
        detalhe = pd.DataFrame(
            [
                {
                    "Colaborador": registro["nome"],
                    **{
                        data.strftime("%d/%m"): str(
                            registro.get("dias", {}).get(data, "")
                        ).upper()
                        for data in datas
                    },
                }
                for registro in sorted(
                    records, key=lambda item: normalizar(item["nome"])
                )
            ]
        )
        st.dataframe(detalhe, hide_index=True, width="stretch")

    st.caption(
        "Fonte: planilha da escala da operação. Confirme divergências com a liderança."
    )

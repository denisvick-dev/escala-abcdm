"""Acesso às planilhas do Google Sheets via service account.

As credenciais vêm de ``.streamlit/secrets.toml`` (seção
``gcp_service_account``). Toda falha de acesso é convertida em
:class:`PlanilhaError` para que as páginas mostrem mensagens amigáveis.
"""

from __future__ import annotations

import logging

import streamlit as st

from ._texto import normalizar

logger = logging.getLogger(__name__)

# Leitura e escrita: além de consultar as planilhas, o portal grava a
# nova senha (hash bcrypt) no cadastro quando o usuário troca a senha.
ESCALAS_GOOGLE = [
    "https://www.googleapis.com/auth/spreadsheets",
]


class PlanilhaError(RuntimeError):
    """Falha ao acessar ou ler uma planilha do Google Drive."""


def abrir_planilha(spreadsheet_id: str):
    """Abre a planilha pela chave e devolve o objeto ``gspread.Spreadsheet``."""
    try:
        import gspread
        from google.oauth2.service_account import Credentials
    except ImportError as exc:  # pragma: no cover
        raise PlanilhaError(
            "Dependências do Google (gspread) não estão instaladas."
        ) from exc

    try:
        info = dict(st.secrets["gcp_service_account"])
    except Exception as exc:
        raise PlanilhaError(
            "Credenciais da service account ausentes em .streamlit/secrets.toml."
        ) from exc

    try:
        credenciais = Credentials.from_service_account_info(info, scopes=ESCALAS_GOOGLE)
        cliente = gspread.authorize(credenciais)
        return cliente.open_by_key(spreadsheet_id)
    except Exception as exc:
        logger.exception("Falha ao abrir a planilha %s", spreadsheet_id)
        raise PlanilhaError(
            "Não foi possível conectar ao Google Sheets agora."
        ) from exc


def selecionar_aba(planilha, nome_aba: str | None = None):
    """Seleciona uma aba da planilha aberta.

    ``nome_aba=None`` retorna a primeira aba (gid=0). Quando o nome não é
    encontrado, tenta uma correspondência sem acentos/caixa e, por fim,
    cai na primeira aba da planilha.
    """
    import gspread

    if nome_aba is None:
        return planilha.sheet1

    try:
        return planilha.worksheet(nome_aba)
    except gspread.WorksheetNotFound:
        alvo = normalizar(nome_aba)
        for aba in planilha.worksheets():
            if normalizar(aba.title) == alvo:
                return aba
        # Nome não encontrado: usa a primeira aba como último recurso.
        return planilha.sheet1
    except Exception as exc:
        logger.exception("Falha ao abrir a aba %s", nome_aba)
        raise PlanilhaError(
            f"Não foi possível abrir a aba {nome_aba!r} da planilha."
        ) from exc


def abrir_aba(spreadsheet_id: str, nome_aba: str | None = None):
    """Abre a planilha e devolve a aba solicitada (ver ``selecionar_aba``)."""
    planilha = abrir_planilha(spreadsheet_id)
    return selecionar_aba(planilha, nome_aba)

"""Cadastro de logins do portal.

Fonte: planilha ``logins_portal``, aba ``LOGINS_OPERAÇÃO``
(colunas: Técnico, Login, User, Pass, Perfil).

O campo ``Pass`` aceita senha em texto perto ou hash bcrypt (``$2b$...``).
"""

from __future__ import annotations

import hmac
import logging
from typing import Any

import streamlit as st

from ._planilhas import PlanilhaError, abrir_aba
from ._texto import normalizar

logger = logging.getLogger(__name__)

SPREADSHEET_ID = "1MolnI0nY4SHWsuqqpa0QTKJ9Phuq1RH5YB2caWKuyVE"
ABA_LOGINS = "LOGINS_OPERAÇÃO"

PERFIS_ADMIN = {
    "ADMIN",
    "ADM",
    "ADMINISTRADOR",
    "GESTOR",
    "MANAGER",
    "SUPERVISOR",
    "COORDENADOR",
}


def _texto(valor: Any) -> str:
    """Converte valores da planilha em texto estável (evita '2628.0')."""
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return str(valor).strip()


def _campo(registro: dict, *nomes: str) -> Any:
    """Busca um campo por nome de coluna, ignorando acentos e caixa."""
    indice = {normalizar(chave): valor for chave, valor in registro.items()}
    for nome in nomes:
        alvo = normalizar(nome)
        if alvo in indice:
            return indice[alvo]
    return ""


def _senha_confere(cadastrada: str, informada: str) -> bool:
    """Compara a senha informada com a cadastrada (texto ou hash bcrypt)."""
    cadastrada = str(cadastrada or "").strip()
    informada = str(informada or "").strip()
    if not cadastrada or not informada:
        return False

    if cadastrada.startswith(("$2a$", "$2b$", "$2y$")):
        try:
            import bcrypt
        except ImportError:  # pragma: no cover
            logger.error("bcrypt não instalado; não é possível validar hash de senha.")
            return False
        try:
            return bcrypt.checkpw(
                informada.encode("utf-8"), cadastrada.encode("utf-8")
            )
        except (ValueError, TypeError):
            logger.warning("Hash bcrypt inválido no cadastro de logins.")
            return False

    return hmac.compare_digest(
        cadastrada.encode("utf-8"), informada.encode("utf-8")
    )


@st.cache_data(show_spinner=False, ttl=300)
def carregar_logins() -> list[dict[str, str]]:
    """Lê a aba ``LOGINS_OPERAÇÃO`` e devolve o cadastro normalizado.

    Levanta :class:`PlanilhaError` quando a planilha não pode ser lida;
    a exceção não fica em cache, então uma nova tentativa consulta a fonte
    de novo.
    """
    try:
        aba = abrir_aba(SPREADSHEET_ID, ABA_LOGINS)
        registros = aba.get_all_records()
    except PlanilhaError:
        raise
    except Exception as exc:
        logger.exception("Falha ao ler a aba %s", ABA_LOGINS)
        raise PlanilhaError("Não foi possível ler a planilha de logins.") from exc

    cadastro: list[dict[str, str]] = []
    for registro in registros or []:
        tecnico = _texto(_campo(registro, "Técnico", "Tecnico"))
        login = _texto(_campo(registro, "Login"))
        user = _texto(_campo(registro, "User"))
        senha = _texto(_campo(registro, "Pass", "Senha"))
        perfil = _texto(_campo(registro, "Perfil"))
        if not (tecnico or login or user):
            continue
        cadastro.append(
            {
                "tecnico": tecnico,
                "login": login,
                "user": user,
                "pass": senha,
                "perfil": perfil,
            }
        )
    return cadastro


def autenticar(identificador: object, senha: object) -> dict[str, str] | None:
    """Valida credenciais contra a planilha.

    O identificador pode ser o ``User`` (ex.: ``DENIS.ADMIN``), a matrícula
    da coluna ``Login`` (ex.: ``Z569935``) ou o nome do técnico.

    Retorna o ``user_info`` da sessão em caso de sucesso ou ``None`` quando
    usuário/senha não conferem. Pode levantar :class:`PlanilhaError`.
    """
    alvo = normalizar(identificador)
    informada = str(senha or "").strip()
    if not alvo or not informada:
        return None

    cadastro = carregar_logins()  # pode levantar PlanilhaError

    candidatos = [
        registro
        for registro in cadastro
        if alvo
        in {
            normalizar(registro["user"]),
            normalizar(registro["login"]),
            normalizar(registro["tecnico"]),
        }
    ]
    for registro in candidatos:
        if _senha_confere(registro["pass"], informada):
            return {
                "tecnico": registro["tecnico"],
                "login": registro["login"],
                "user": registro["user"],
                "perfil": registro["perfil"],
            }
    return None


def perfil_e_admin(perfil: object) -> bool:
    """Indica se o perfil habilita visão administrativa do portal."""
    return normalizar(perfil) in PERFIS_ADMIN

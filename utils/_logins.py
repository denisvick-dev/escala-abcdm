"""Cadastro de logins do portal.

Fonte: planilha ``logins_portal``. O cadastro é lido da aba
``LOGINS_OPERAÇÃO`` e, quando existe, também da primeira aba (``LOGINS``),
para valer para toda a operação.

Colunas reconhecidas (variações entre as abas):

* **Técnico** — nome do colaborador (usado como identificador e para
  vincular a escala);
* **Login/RE**, **Login RE**, **RE**, **Login TOA**, **Login** — colunas
  de login; a primeira não vazia (na ordem acima) vira o login canônico
  da sessão — normalmente o **RE**, que também aparece na escala;
* **User** — identificador usado no login;
* **Pass** (ou **Senha**) — senha em texto perto ou hash bcrypt
  (``$2b$...``);
* **Perfil** — ex.: ``ADMIN`` / ``TÉCNICO``.

Autenticação aceita o **User** ou o **Login/RE** (e, por segurança
reversa, as demais colunas de login e o nome do técnico).
"""

from __future__ import annotations

import hmac
import logging
from typing import Any

import streamlit as st

from ._planilhas import PlanilhaError, abrir_planilha, selecionar_aba
from ._texto import normalizar

logger = logging.getLogger(__name__)

SPREADSHEET_ID = "1MolnI0nY4SHWsuqqpa0QTKJ9Phuq1RH5YB2caWKuyVE"
ABA_LOGINS = "LOGINS_OPERAÇÃO"

#: Colunas de login na ordem de preferência para o login canônico.
COLUNAS_LOGIN = ("Login/RE", "Login RE", "RE", "Login TOA", "Login")

#: Valores usados como "vazio" nas colunas de login.
_LOGIN_VAZIO = {"", "-"}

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


def _abas_do_cadastro(planilha) -> list:
    """Abas lidas: a ``LOGINS_OPERAÇÃO`` (se existir) e a primeira aba.

    Abas repetidas (nomeado == primeira) aparecem uma única vez.
    """
    abas: list = []
    for nome in (ABA_LOGINS, None):
        aba = selecionar_aba(planilha, nome)
        if aba is not None and all(aba.id != outra.id for outra in abas):
            abas.append(aba)
    return abas


@st.cache_data(show_spinner=False, ttl=300)
def carregar_logins() -> list[dict[str, Any]]:
    """Lê o cadastro de logins (``LOGINS_OPERAÇÃO`` + primeira aba).

    Cada registro traz ``tecnico``, ``login`` (canônico), ``user``,
    ``pass``, ``perfil`` e ``identificadores`` (todos os valores aceitos
    na tela de login).

    Levanta :class:`PlanilhaError` quando nenhuma aba pôde ser lida; a
    exceção não fica em cache, então uma nova tentativa consulta a fonte
    de novo.
    """
    try:
        planilha = abrir_planilha(SPREADSHEET_ID)
        abas = _abas_do_cadastro(planilha)
    except PlanilhaError:
        raise
    except Exception as exc:
        logger.exception("Falha ao abrir a planilha de logins")
        raise PlanilhaError("Não foi possível ler a planilha de logins.") from exc

    cadastro: list[dict[str, Any]] = []
    alguma_aba_lida = False
    for aba in abas:
        try:
            registros = aba.get_all_records()
            alguma_aba_lida = True
        except Exception:
            # Uma aba com problema não invalida a outra.
            logger.exception("Falha ao ler a aba %r", getattr(aba, "title", aba))
            continue

        for registro in registros or []:
            tecnico = _texto(_campo(registro, "Técnico", "Tecnico"))
            user = _texto(_campo(registro, "User"))
            senha = _texto(_campo(registro, "Pass", "Senha"))
            perfil = _texto(_campo(registro, "Perfil"))

            # Colunas de login: a primeira não vazia vira o login canônico
            # (idealmente o Login/RE, que também aparece na escala).
            login = ""
            logins_encontrados: list[str] = []
            for coluna in COLUNAS_LOGIN:
                valor = _texto(_campo(registro, coluna))
                if valor in _LOGIN_VAZIO:
                    continue
                if not login:
                    login = valor
                logins_encontrados.append(valor)

            if not (tecnico or login or user):
                continue

            identificadores = [
                valor for valor in (user, tecnico, *logins_encontrados) if valor
            ]
            cadastro.append(
                {
                    "tecnico": tecnico,
                    "login": login,
                    "user": user,
                    "pass": senha,
                    "perfil": perfil,
                    "identificadores": identificadores,
                }
            )

    if not alguma_aba_lida:
        raise PlanilhaError("Não foi possível ler a planilha de logins.")
    return cadastro


def autenticar(identificador: object, senha: object) -> dict[str, str] | None:
    """Valida credenciais contra o cadastro.

    O identificador pode ser o ``User`` (ex.: ``denis.vick``) ou o
    ``Login/RE`` (ex.: ``7959``). Por compatibilidade também são aceitas
    as demais colunas de login (``Login TOA``/``Login``) e o nome do
    técnico.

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
            normalizar(alias)
            for alias in registro.get("identificadores")
            or [registro.get("user"), registro.get("login"), registro.get("tecnico")]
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

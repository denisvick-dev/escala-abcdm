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
* **Perfil** — ex.: ``ADMIN`` / ``TÉCNICO``;
* **User Admin** — ``Sim`` concede a visão administrativa do portal
  mesmo quando o Perfil da linha é o papel funcional (ex.: ``ANALISTA``,
  ``LÍDER``, ``GERENTE``).

Autenticação aceita o **User** ou o **Login/RE** (e, por segurança
reversa, as demais colunas de login e o nome do técnico).

A página ``pages/trocar_senha.py`` usa :func:`trocar_senha` para gravar
uma nova senha (sempre como hash bcrypt) em todas as linhas do usuário.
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

#: Tamanho mínimo aceito para uma senha nova.
TAMANHO_MINIMO_SENHA = 6

_COLUNAS_LOGIN_NORM = {normalizar(coluna) for coluna in COLUNAS_LOGIN}


class SenhaAtualIncorreta(ValueError):
    """A senha atual informada não confere com o cadastro."""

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
            # A coluna "User Admin" marca quem tem visão administrativa do
            # portal mesmo quando o Perfil da linha é o papel funcional
            # (ex.: ANALISTA, LÍDER, GERENTE). É o caso, por exemplo, do
            # denis.vick na aba LOGINS_OPERAÇÃO.
            if normalizar(_campo(registro, "User Admin")) == "SIM":
                perfil = "ADMIN"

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


def _linhas_da_pessoa(
    cadastro: list[dict[str, Any]], semente: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Linhas do mesmo colaborador: conexão transitiva por identificador.

    Cada linha carrega seus próprios ``identificadores`` (user, técnico e
    colunas de login); duas linhas são da mesma pessoa quando dividem ao
    menos um — é assim que as abas ``LOGINS`` e ``LOGINS_OPERAÇÃO`` se
    ligam (ex.: pelo RE ``7959``).
    """
    ligados = list(semente)
    visitados = {id(registro) for registro in semente}
    fila = list(semente)
    while fila:
        atual = fila.pop()
        ids_atual = {
            normalizar(alias) for alias in atual.get("identificadores") or []
        }
        if not ids_atual:
            continue
        for outro in cadastro:
            if id(outro) in visitados:
                continue
            ids_outro = {
                normalizar(alias) for alias in outro.get("identificadores") or []
            }
            if ids_atual & ids_outro:
                visitados.add(id(outro))
                ligados.append(outro)
                fila.append(outro)
    return ligados


def autenticar(identificador: object, senha: object) -> dict[str, str] | None:
    """Valida credenciais contra o cadastro.

    O identificador pode ser o ``User`` (ex.: ``denis.vick``) ou o
    ``Login/RE`` (ex.: ``7959``). Por compatibilidade também são aceitas
    as demais colunas de login (``Login TOA``/``Login``) e o nome do
    técnico.

    Quando a pessoa tem mais de uma linha no cadastro (uma por aba), o
    perfil administrativo vale para a sessão se **qualquer** linha
    vinculada for admin — assim o login por um papel funcional (ex.:
    ``ANALISTA``) também recebe a visão de Admin.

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
    if not candidatos:
        return None

    # Linhas da mesma pessoa em outras abas (identificador compartilhado):
    # usadas apenas para promover o perfil administrativo da sessão.
    ligados = _linhas_da_pessoa(cadastro, candidatos)

    for registro in candidatos:
        if _senha_confere(registro["pass"], informada):
            perfil = registro["perfil"]
            if not perfil_e_admin(perfil):
                perfil = next(
                    (
                        outra["perfil"]
                        for outra in ligados
                        if perfil_e_admin(outra["perfil"])
                    ),
                    perfil,
                )
            return {
                "tecnico": registro["tecnico"],
                "login": registro["login"],
                "user": registro["user"],
                "perfil": perfil,
            }
    return None


def perfil_e_admin(perfil: object) -> bool:
    """Indica se o perfil habilita visão administrativa do portal."""
    return normalizar(perfil) in PERFIS_ADMIN


def _indice_coluna(cabecalho: list[str], *nomes: str) -> int | None:
    """Índice da primeira coluna do cabeçalho que casa com algum nome."""
    for nome in nomes:
        alvo = normalizar(nome)
        if alvo in cabecalho:
            return cabecalho.index(alvo)
    return None


def trocar_senha(
    user: object,
    login: object,
    senha_atual: object,
    nova_senha: object,
) -> int:
    """Altera a senha do usuário em **todas** as linhas do cadastro.

    Localiza as linhas pela coluna ``User`` (ou pelo ``Login/RE`` quando o
    usuário da sessão está vazio), confere a senha atual em ao menos uma
    delas e grava a nova senha como **hash bcrypt** — assim a senha antiga
    deixa de valer em qualquer aba.

    Retorna o número de linhas atualizadas. Levanta
    :class:`SenhaAtualIncorreta` ou :class:`ValueError` para regras de
    negócio e :class:`PlanilhaError` quando a planilha não pode ser lida
    ou gravada.
    """
    atual = str(senha_atual or "").strip()
    nova = str(nova_senha or "").strip()
    alvo_user = normalizar(user)
    alvo_login = normalizar(login)

    if not alvo_user and not alvo_login:
        raise ValueError("Sessão sem usuário identificado. Entre novamente.")

    try:
        import bcrypt
    except ImportError as exc:  # pragma: no cover
        raise PlanilhaError("Dependência bcrypt não instalada.") from exc

    try:
        planilha = abrir_planilha(SPREADSHEET_ID)
        abas = _abas_do_cadastro(planilha)
    except PlanilhaError:
        raise
    except Exception as exc:
        logger.exception("Falha ao abrir a planilha para troca de senha")
        raise PlanilhaError(
            "Não foi possível acessar o cadastro de logins."
        ) from exc

    linhas_alvo: list[tuple[Any, int, int, str]] = []  # (aba, linha, col Pass, valor)
    for aba in abas:
        try:
            valores = aba.get_all_values()
        except Exception:
            logger.exception("Falha ao ler a aba %r", getattr(aba, "title", aba))
            continue
        if not valores:
            continue

        cabecalho = [normalizar(celula) for celula in valores[0]]
        col_pass = _indice_coluna(cabecalho, "Pass", "Senha")
        col_user = _indice_coluna(cabecalho, "User")
        cols_login = [
            indice
            for indice, titulo in enumerate(cabecalho)
            if titulo in _COLUNAS_LOGIN_NORM
        ]
        if col_pass is None:
            continue

        for numero_linha, linha in enumerate(valores[1:], start=2):
            celulas = [str(celula).strip() for celula in linha]
            celulas += [""] * max(0, len(cabecalho) - len(celulas))

            if alvo_user:
                if col_user is None or not celulas[col_user]:
                    continue
                if normalizar(celulas[col_user]) != alvo_user:
                    continue
            else:
                bate = any(
                    celulas[indice]
                    and normalizar(celulas[indice]) == alvo_login
                    for indice in cols_login
                )
                if not bate:
                    continue

            linhas_alvo.append((aba, numero_linha, col_pass, celulas[col_pass]))

    if not linhas_alvo:
        raise ValueError("Usuário não encontrado no cadastro de logins.")
    if not any(_senha_confere(valor, atual) for *_, valor in linhas_alvo):
        raise SenhaAtualIncorreta("Senha atual incorreta.")
    if nova == atual:
        raise ValueError("A nova senha deve ser diferente da atual.")
    if len(nova) < TAMANHO_MINIMO_SENHA:
        raise ValueError(
            f"A nova senha precisa de ao menos {TAMANHO_MINIMO_SENHA} caracteres."
        )

    try:
        nova_hash = bcrypt.hashpw(
            nova.encode("utf-8"), bcrypt.gensalt(rounds=12)
        ).decode("utf-8")
    except Exception as exc:  # pragma: no cover
        raise PlanilhaError("Não foi possível gerar a nova senha.") from exc

    atualizadas = 0
    try:
        for aba, numero_linha, col_pass, _ in linhas_alvo:
            try:
                aba.update_cell(numero_linha, col_pass + 1, nova_hash)
                atualizadas += 1
            except Exception as exc:
                logger.exception(
                    "Falha ao gravar nova senha na linha %s", numero_linha
                )
                raise PlanilhaError(
                    "Não foi possível gravar a nova senha na planilha."
                ) from exc
    finally:
        # A senha mudou: descarta o cache para o próximo login já valer
        # a nova (mesmo em caso de falha parcial).
        carregar_logins.clear()

    return atualizadas

"""Escala de folgas da operação — planilha ``Escala Operação ABCDM``.

A planilha pode usar um dos dois formatos::

    Colaborador | RE | Função / Grupo | QUA | QUI | ...   ← rótulos de dia
    (vazio)     |    |                |16/12|17/12| ...   ← datas (dd/mm)
    1. MONITORES DE CAMPO                                 ← seções
    NOME        | 123| Monitor        | T   | F   | ...   ← colaboradores

ou, nas abas mensais::

    RE | COLABORADOR | FUNÇÃO / GRUPO | 01/01 | 02/01 | ... ← datas
   (vazio)           |                | sex   | sáb   | ... ← rótulos de dia
    1. MONITORES DE CAMPO                                 ← seções

Os códigos diários (``T``, ``F``, ``FC``…) viram o campo ``dias`` de cada
registro, com as datas completas (mês/ano resolvidos).
"""

from __future__ import annotations

import logging
import re
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import streamlit as st

from . import _cache_info as cache_info
from ._logins import carregar_logins
from ._planilhas import PlanilhaError, abrir_aba
from ._texto import normalizar

logger = logging.getLogger(__name__)

SPREADSHEET_ID = "19oY147lhsl2yJPKlxTlv-8z7QorXr2XMd156fzordD4"
ABA_ESCALA: str | None = None  # primeira aba (gid=0)
MESES_ESCALA: dict[str, tuple[str | None, int, int]] = {
    "Dezembro 2026": ("Dezembro 2026", 2026, 12),
    "Janeiro 2027": ("Janeiro 2027", 2027, 1),
}

#: Descrição dos códigos usados na escala da operação.
CODIGOS: dict[str, str] = {
    "T": "Trabalho",
    "F": "Folga",
    "FC": "Folga compensatória",
    "FF": "Feriado / descanso",
    "FE": "Férias",
    "PD": "Plantão",
    "PF": "Plantão",
}

#: Códigos contados como folga nas páginas do portal.
FOLGAS: set[str] = {"F", "FC", "FF"}

_DIAS_SEMANA = {
    "SEG": 0,
    "TER": 1,
    "QUA": 2,
    "QUI": 3,
    "SEX": 4,
    "SAB": 5,
    "DOM": 6,
}
_RE_DATA = re.compile(r"^(\d{1,2})/(\d{1,2})$")
_RE_SECAO = re.compile(r"^\d+\s*[.)-]\s*(.+)$")
_FUSO = ZoneInfo("America/Sao_Paulo")


# ====================================================
# PARSING (puro — testável sem rede)
# ====================================================
def _linha_de_datas(valores: list[list[str]]) -> int | None:
    """Índice da linha que traz as datas (dd/mm) a partir da 4ª coluna."""
    for indice, linha in enumerate(valores):
        celulas = [str(celula).strip() for celula in linha[3:]]
        if sum(1 for celula in celulas if _RE_DATA.match(celula)) >= 3:
            return indice
    return None


def _datas_com_ano(
    pares: list[tuple[int, int]], hoje: date, rotulos: list[str]
) -> list[date]:
    """Resolve o ano das datas dd/mm.

    Escolhe o ano (hoje-1, hoje ou hoje+1) cuja montagem da sequência
    melhor confere com os rótulos de dia da semana do cabeçalho; em caso de
    empate, o ano mais próximo de hoje. O ano avança quando o mês recua
    (ex.: 31/12 → 01/01).
    """

    def montar(ano_inicial: int) -> list[date]:
        saida: list[date] = []
        ano = ano_inicial
        mes_anterior: int | None = None
        for dia, mes in pares:
            if mes_anterior is not None and mes < mes_anterior:
                ano += 1
            saida.append(date(ano, mes, dia))
            mes_anterior = mes
        return saida

    melhor: tuple[tuple[int, int], list[date]] | None = None
    for ano in (hoje.year - 1, hoje.year, hoje.year + 1):
        try:
            candidatas = montar(ano)
        except ValueError:
            continue
        acertos = 0
        for data, rotulo in zip(candidatas, rotulos):
            chave = normalizar(rotulo)
            if chave in _DIAS_SEMANA and _DIAS_SEMANA[chave] == data.weekday():
                acertos += 1
        pontuacao = (acertos, -abs((candidatas[0] - hoje).days))
        if melhor is None or pontuacao > melhor[0]:
            melhor = (pontuacao, candidatas)
    return melhor[1] if melhor else []


def _parsear_escala(
    valores: list[list[str]],
    hoje: date,
    login_por_nome: dict[str, str] | None = None,
    login_por_re: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Converte a grade bruta da planilha em ``records`` + ``dates``.

    Os rótulos dos dias podem estar na linha anterior ou seguinte à linha
    das datas, conforme o formato da aba.

    O campo ``login`` de cada registro é preenchido pelo RE do cadastro de
    logins (caso exista) e, na falta dele, pelo login vinculado ao nome do
    colaborador — é esse valor que a sessão do portal usa para localizar a
    escala do usuário.
    """
    indice_datas = _linha_de_datas(valores)
    if indice_datas is None:
        return {"records": [], "dates": []}

    linha_datas = valores[indice_datas]
    indice_rotulos = indice_datas - 1 if indice_datas > 0 else indice_datas + 1
    indice_cabecalho = max(indice_datas - 1, 0)
    indice_registros = indice_datas + 1 if indice_datas > 0 else indice_datas + 2
    if indice_rotulos >= len(valores):
        return {"records": [], "dates": []}
    rotulos = [str(celula).strip() for celula in valores[indice_rotulos][3:]]
    nomes_colunas = [
        normalizar(celula) for celula in valores[indice_cabecalho][:3]
    ]
    indice_nome = next(
        (
            indice
            for indice, nome_coluna in enumerate(nomes_colunas)
            if nome_coluna in {"COLABORADOR", "NOME"}
        ),
        0,
    )
    indice_re = next(
        (
            indice
            for indice, nome_coluna in enumerate(nomes_colunas)
            if nome_coluna in {"RE", "LOGIN/RE", "MATRICULA"}
        ),
        1,
    )
    indice_funcao = next(
        (
            indice
            for indice, nome_coluna in enumerate(nomes_colunas)
            if nome_coluna in {"FUNCAO", "FUNCAO / GRUPO", "FUNCAO/GRUPO"}
        ),
        2,
    )
    pares: list[tuple[int, int]] = []
    for celula in linha_datas[3:]:
        correspondencia = _RE_DATA.match(str(celula).strip())
        if not correspondencia:
            break
        pares.append((int(correspondencia.group(1)), int(correspondencia.group(2))))

    datas = _datas_com_ano(pares, hoje, rotulos)
    if not datas:
        return {"records": [], "dates": []}

    login_por_nome = login_por_nome or {}
    login_por_re = login_por_re or {}
    registros: list[dict[str, Any]] = []
    grupo = ""

    for linha in valores[indice_registros:]:
        celulas = [str(celula).strip() for celula in linha]
        celulas += [""] * (3 + len(datas) - len(celulas))
        nome = celulas[indice_nome]
        re_colaborador = celulas[indice_re]
        funcao = celulas[indice_funcao]
        codigos = [codigo.upper() for codigo in celulas[3 : 3 + len(datas)]]

        if not any(codigos):
            secao = next(
                (_RE_SECAO.match(celula) for celula in celulas[:3] if celula),
                None,
            )
            if secao:
                grupo = secao.group(1).strip()
                continue

        if not nome and not re_colaborador:
            continue

        dias = {
            data: codigo
            for data, codigo in zip(datas, codigos)
            if codigo
        }
        if not dias and not re_colaborador:
            continue

        registros.append(
            {
                "nome": nome,
                "re": re_colaborador,
                "funcao": funcao,
                "grupo": grupo,
                "login": login_por_re.get(normalizar(re_colaborador))
                or login_por_nome.get(normalizar(nome), ""),
                "dias": dias,
            }
        )

    return {"records": registros, "dates": datas}


# ====================================================
# FONTE DE DADOS (rede)
# ====================================================
def _baixar_valores(nome_aba: str | None = ABA_ESCALA) -> list[list[str]]:
    try:
        aba = abrir_aba(SPREADSHEET_ID, nome_aba)
        return aba.get_all_values()
    except PlanilhaError:
        raise
    except Exception as exc:
        logger.exception("Falha ao ler a planilha da escala")
        raise PlanilhaError("Não foi possível ler a planilha da escala.") from exc


@st.cache_data(show_spinner=False, ttl=300)
def carregar_escala(
    nome_aba: str | None = ABA_ESCALA,
) -> dict[str, Any] | None:
    """Carrega a escala da operação (``records`` + ``dates``).

    ``nome_aba=None`` seleciona a primeira aba; um nome informado seleciona
    essa aba da planilha.

    Retorna ``None`` quando a fonte está indisponível — as páginas tratam
    esse caso com mensagens próprias. O cache pode ser limpo com
    ``carregar_escala.clear()``.
    """
    try:
        valores = _baixar_valores(nome_aba)
    except PlanilhaError:
        return None

    try:
        cadastro = carregar_logins()
        login_por_re = {
            normalizar(registro["login"]): registro["login"]
            for registro in cadastro
            if registro.get("login")
        }
        login_por_nome = {
            normalizar(registro["tecnico"]): registro["login"]
            for registro in cadastro
            if registro["tecnico"]
        }
    except Exception:
        # Sem a base de logins a escala continua útil: as páginas caem na
        # comparação por nome do colaborador.
        logger.warning("Base de logins indisponível; escala sem vínculo de login.")
        login_por_re, login_por_nome = {}, None

    hoje = datetime.now(_FUSO).date()
    dados = _parsear_escala(valores, hoje, login_por_nome, login_por_re)
    if not dados["records"] or not dados["dates"]:
        return None
    cache_info.registrar("escala")
    return dados

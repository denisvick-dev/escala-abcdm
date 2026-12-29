"""Escala dos técnicos por monitor — planilha ``Escala ABCDM``.

A planilha é organizada assim::

    ESCALA CORRIGIDA 5x2 | 16/12/2026 A 03/01/2027        ← título
    (notas do ciclo)                                       ← regras
    RE | LOGIN | Colaborador | RE Monitor | Monitor | QUA | QUI | ...
    (vazio ×5)        | 16/12 | 17/12 | ...                ← datas (dd/mm)
    8666 | Z693598 | BEATRIZ ... | 7563 | MAICON ... | T | F | ...

A aba Janeiro 2027 usa ``RE | LOGIN | Colaborador | Monitor`` antes das
colunas diárias e não inclui ``RE Monitor``. Os vínculos existentes são
mantidos pelo RE do técnico a partir de dezembro; os demais ficam sem equipe.

Cada registro carrega o vínculo com o monitor (``re_monitor`` /
``monitor``) para que a página mostre apenas a equipe do monitor
logado. Os rodapés de totais e legenda são ignorados.
"""

from __future__ import annotations

import logging
import re
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import streamlit as st

from . import _cache_info as cache_info
from ._planilhas import PlanilhaError, abrir_aba
from ._texto import normalizar

logger = logging.getLogger(__name__)

SPREADSHEET_ID_EQUIPE = "1M4PURv2GlzpZkDu3_gfmIsU7hXxlzUwdgA3b91assiM"
ABA_EQUIPE: str | None = None  # primeira aba (gid=0)

#: Descrição dos códigos diários da escala dos técnicos.
CODIGOS: dict[str, str] = {
    "T": "Trabalho",
    "F": "Folga",
    "FC": "Folga compensatória",
    "FF": "Feriado / descanso",
    "PD": "Plantão domingo",
    "PF": "Plantão feriado",
    "ATEST.": "Atestado",
    "SUSP": "Suspenso",
    "INOP.": "Inapto / afastamento",
    "FÉRIAS": "Férias",
}

#: Códigos contados como descanso no período.
FOLGAS: set[str] = {"F", "FC", "FF"}

#: Códigos de ausência por atestado/suspensão/férias.
AFASTAMENTOS: set[str] = {"ATEST.", "SUSP", "INOP.", "FÉRIAS"}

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
_FUSO = ZoneInfo("America/Sao_Paulo")


# ====================================================
# PARSING (puro — testável sem rede)
# ====================================================
def _linha_de_datas(valores: list[list[str]]) -> int | None:
    """Índice da linha que traz as datas (dd/mm) soltas nas colunas."""
    for indice, linha in enumerate(valores):
        celulas = [str(celula).strip() for celula in linha]
        if sum(1 for celula in celulas if _RE_DATA.match(celula)) >= 3:
            return indice
    return None


def _datas_com_ano(
    pares: list[tuple[int, int]], hoje: date, rotulos: list[str]
) -> list[date]:
    """Resolve o ano das datas dd/mm.

    Escolhe o ano (hoje-1, hoje ou hoje+1) cuja montagem da sequência
    melhor confere com os rótulos de dia da semana do cabeçalho; em caso
    de empate, o ano mais próximo de hoje. O ano avança quando o mês
    recua (ex.: 31/12 → 01/01).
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


def _parsear(
    valores: list[list[str]],
    hoje: date,
    vinculos_por_re: dict[str, tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """Converte a grade bruta nos formatos de cinco ou quatro colunas fixas."""
    vazio = {"records": [], "dates": [], "monitores": []}
    indice_datas = _linha_de_datas(valores)
    if indice_datas is None or indice_datas == 0:
        return vazio

    linha_datas = valores[indice_datas]
    cabecalho = valores[indice_datas - 1]
    colunas_data = [
        indice
        for indice, celula in enumerate(linha_datas)
        if _RE_DATA.match(str(celula).strip())
    ]
    if len(colunas_data) < 3:
        return vazio

    indice_inicio_dias = colunas_data[0]
    nomes_colunas = [normalizar(celula) for celula in cabecalho[:indice_inicio_dias]]

    def indice_coluna(*nomes: str, padrao: int | None = None) -> int | None:
        return next(
            (
                indice
                for indice, nome_coluna in enumerate(nomes_colunas)
                if nome_coluna in nomes
            ),
            padrao,
        )

    indice_re = indice_coluna("RE", padrao=0)
    indice_login = indice_coluna("LOGIN", padrao=1)
    indice_nome = indice_coluna("COLABORADOR", "NOME", padrao=2)
    indice_re_monitor = indice_coluna("RE MONITOR", padrao=None)
    indice_monitor = indice_coluna("MONITOR", padrao=None)
    indice_campos = max(
        indice
        for indice in (
            indice_re,
            indice_login,
            indice_nome,
            indice_re_monitor,
            indice_monitor,
        )
        if indice is not None
    ) + 1

    pares = [
        (
            int(_RE_DATA.match(str(linha_datas[col]).strip()).group(1)),  # type: ignore[union-attr]
            int(_RE_DATA.match(str(linha_datas[col]).strip()).group(2)),  # type: ignore[union-attr]
        )
        for col in colunas_data
    ]
    rotulos = [
        str(cabecalho[col]).strip() if col < len(cabecalho) else ""
        for col in colunas_data
    ]
    datas = _datas_com_ano(pares, hoje, rotulos)
    if not datas:
        return vazio

    vinculos_por_re = vinculos_por_re or {}
    registros: list[dict[str, Any]] = []
    for linha in valores[indice_datas + 1 :]:
        celulas = [str(celula).strip() for celula in linha]
        celulas += [""] * max(
            0,
            max(indice_campos, indice_inicio_dias + len(datas)) - len(celulas),
        )

        def valor_coluna(indice: int | None) -> str:
            return celulas[indice] if indice is not None else ""

        re_tecnico = valor_coluna(indice_re)
        login = valor_coluna(indice_login)
        nome = valor_coluna(indice_nome)
        if not re_tecnico or not nome:
            continue
        re_monitor = valor_coluna(indice_re_monitor)
        monitor = valor_coluna(indice_monitor)
        vinculo = (
            vinculos_por_re.get(normalizar(re_tecnico))
            or vinculos_por_re.get(normalizar(login))
        )
        if vinculo:
            re_monitor, monitor = vinculo
        elif not re_monitor and monitor:
            re_monitor = normalizar(monitor)

        codigos = [
            codigo.upper()
            for codigo in celulas[
                indice_inicio_dias : indice_inicio_dias + len(datas)
            ]
        ]
        dias = {
            data: codigo
            for data, codigo in zip(datas, codigos)
            if codigo
        }
        registros.append(
            {
                "re": re_tecnico,
                "login": login,
                "nome": nome,
                "re_monitor": re_monitor,
                "monitor": monitor,
                "dias": dias,
            }
        )

    if not registros:
        return vazio

    monitores: dict[str, tuple[str, str]] = {}
    for registro in registros:
        if not registro["re_monitor"] or not registro["monitor"]:
            continue
        chave = normalizar(registro["re_monitor"])
        if chave not in monitores:
            monitores[chave] = (registro["re_monitor"], registro["monitor"])
    lista_monitores = sorted(
        ({"re": re_monitor, "nome": monitor} for re_monitor, monitor in monitores.values()),
        key=lambda monitor: normalizar(monitor["nome"]),
    )

    return {"records": registros, "dates": datas, "monitores": lista_monitores}


def identificar_monitor(
    dados: dict[str, Any], *, login: str = "", nome: str = ""
) -> str | None:
    """RE do monitor dono da equipe do usuário da sessão.

    Casa primeiro pelo RE da sessão (coluna ``RE Monitor``) e, na falta
    dele, pelo nome do colaborador. Retorna ``None`` quando a conta não
    corresponde a nenhum monitor da planilha.
    """
    alvo_login = normalizar(login)
    if alvo_login:
        for monitor in dados.get("monitores", []):
            if normalizar(monitor["re"]) == alvo_login:
                return monitor["re"]

    alvo_nome = normalizar(nome)
    if alvo_nome:
        for monitor in dados.get("monitores", []):
            if normalizar(monitor["nome"]) == alvo_nome:
                return monitor["re"]
    return None


def equipe_do_monitor(dados: dict[str, Any], re_monitor: str) -> list[dict[str, Any]]:
    """Registros dos técnicos vinculados ao monitor informado."""
    alvo = normalizar(re_monitor)
    if not alvo:
        return []
    return [
        registro
        for registro in dados.get("records", [])
        if normalizar(registro["re_monitor"]) == alvo
    ]


# ====================================================
# FONTE DE DADOS (rede)
# ====================================================
def _baixar_valores(nome_aba: str | None = ABA_EQUIPE) -> list[list[str]]:
    try:
        aba = abrir_aba(SPREADSHEET_ID_EQUIPE, nome_aba)
        return aba.get_all_values()
    except PlanilhaError:
        raise
    except Exception as exc:
        logger.exception("Falha ao ler a planilha da escala da equipe")
        raise PlanilhaError("Não foi possível ler a planilha da escala da equipe.") from exc


@st.cache_data(show_spinner=False, ttl=300)
def carregar_equipe(
    nome_aba: str | None = ABA_EQUIPE,
) -> dict[str, Any] | None:
    """Carrega a escala dos técnicos (``records`` + ``dates`` + ``monitores``).

    ``nome_aba=None`` seleciona a primeira aba; um nome informado seleciona
    essa aba da planilha.

    Retorna ``None`` quando a fonte está indisponível — a página trata
    esse caso com mensagem própria. O cache pode ser limpo com
    ``carregar_equipe.clear()``.
    """
    try:
        valores = _baixar_valores(nome_aba)
    except PlanilhaError:
        return None

    hoje = datetime.now(_FUSO).date()
    vinculos_por_re: dict[str, tuple[str, str]] = {}
    if nome_aba == "Janeiro 2027":
        try:
            dezembro = _parsear(_baixar_valores("Dezembro 2026"), hoje)
        except PlanilhaError:
            logger.warning(
                "Aba de dezembro indisponível; vínculos de monitor não serão herdados para janeiro."
            )
        else:
            vinculos_por_re = {
                normalizar(identificador): (
                    registro["re_monitor"],
                    registro["monitor"],
                )
                for registro in dezembro["records"]
                for identificador in (registro["re"], registro["login"])
                if identificador and registro["re_monitor"] and registro["monitor"]
            }
    dados = _parsear(valores, hoje, vinculos_por_re)
    if not dados["records"] or not dados["dates"]:
        return None
    cache_info.registrar("equipe")
    return dados

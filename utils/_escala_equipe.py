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
from ._folgas import MESES_ESCALA
from ._logins import perfil_e_admin
from ._planilhas import PlanilhaError, abrir_aba
from ._texto import normalizar

logger = logging.getLogger(__name__)

SPREADSHEET_ID_EQUIPE = "1M4PURv2GlzpZkDu3_gfmIsU7hXxlzUwdgA3b91assiM"
ABA_EQUIPE: str | None = None  # primeira aba (gid=0)

#: Códigos oferecidos para novas marcações na escala dos técnicos.
CODIGOS_EDITAVEIS: dict[str, str] = {
    "T": "Trabalho",
    "F": "Folga",
    "FT": "Folga trabalhada",
    "FC": "Folga compensatória",
    "FF": "Feriado / descanso",
    "PD": "Plantão domingo",
    "PF": "Plantão feriado",
    "BH": "Banco de horas",
    "ATEST.": "Atestado",
    "LIC.": "Licença",
    "SUSP.": "Suspensão",
    "INOP.": "Inapto / afastamento",
    "FÉRIAS": "Férias",
}

#: Mantém a descrição de suspensões antigas gravadas sem o ponto.
CODIGOS: dict[str, str] = {**CODIGOS_EDITAVEIS, "SUSP": CODIGOS_EDITAVEIS["SUSP."]}

#: Códigos contados como descanso no período.
FOLGAS: set[str] = {"F", "FC", "FF"}

#: Códigos de ausência e afastamento.
AFASTAMENTOS: set[str] = {"ATEST.", "LIC.", "SUSP.", "SUSP", "INOP.", "FÉRIAS"}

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


class MarcacaoDesatualizada(ValueError):
    """A marcação da planilha mudou depois de ser exibida no editor."""


def sessao_pode_editar_escala() -> bool:
    """Somente sessões autenticadas com perfil administrativo podem gravar."""
    if not st.session_state.get("authenticated", False):
        return False
    info = st.session_state.get("user_info", {}) or {}
    return bool(st.session_state.get("is_admin", False)) or perfil_e_admin(info.get("perfil"))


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
    """Converte a grade bruta, preservando as posições reais na planilha."""
    vazio = {"records": [], "dates": [], "monitores": [], "colunas_data": {}}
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
    for numero_linha, linha in enumerate(
        valores[indice_datas + 1 :], start=indice_datas + 2
    ):
        celulas = [str(celula).strip() for celula in linha]
        celulas += [""] * max(0, max(indice_campos, colunas_data[-1] + 1) - len(celulas))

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

        dias = {
            dia: celulas[coluna].upper()
            for dia, coluna in zip(datas, colunas_data)
            if celulas[coluna]
        }
        registros.append(
            {
                "re": re_tecnico,
                "login": login,
                "nome": nome,
                "re_monitor": re_monitor,
                "monitor": monitor,
                "dias": dias,
                "linha_planilha": numero_linha,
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

    return {
        "records": registros,
        "dates": datas,
        "monitores": lista_monitores,
        "colunas_data": {dia: coluna + 1 for dia, coluna in zip(datas, colunas_data)},
    }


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

    referencia = next(
        (date(ano, mes, 1) for aba, ano, mes in MESES_ESCALA.values() if aba == nome_aba),
        datetime.now(_FUSO).date(),
    )
    vinculos_por_re: dict[str, tuple[str, str]] = {}
    if nome_aba == "Janeiro 2027":
        try:
            dezembro = _parsear(_baixar_valores("Dezembro 2026"), date(2026, 12, 1))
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
    dados = _parsear(valores, referencia, vinculos_por_re)
    if not dados["records"] or not dados["dates"]:
        return None
    cache_info.registrar("equipe")
    return dados


def salvar_marcacao_tecnico(
    mes_escala: str,
    *,
    re_tecnico: str,
    login: str,
    dia: date,
    codigo: str,
    codigo_exibido: str,
) -> bool:
    """Grava uma situação diária na aba do mês. Retorna False se já for igual.

    Reconsulta a fonte para localizar a célula por RE, login e data, sem
    confiar nas posições de uma grade em cache (linhas podem ter mudado).
    """
    if not sessao_pode_editar_escala():
        raise PermissionError("Somente administradores podem editar a escala dos técnicos.")

    if mes_escala not in MESES_ESCALA:
        raise ValueError("Selecione um mês disponível na escala.")
    nome_aba, ano, mes = MESES_ESCALA[mes_escala]
    if not isinstance(dia, date) or (dia.year, dia.month) != (ano, mes):
        raise ValueError("Selecione uma data do mês da escala.")

    codigo = str(codigo or "").strip().upper()
    if codigo not in CODIGOS_EDITAVEIS:
        raise ValueError("Selecione um código válido da escala dos técnicos.")

    re_alvo, login_alvo = normalizar(re_tecnico), normalizar(login)
    if not re_alvo:
        raise ValueError("Selecione um técnico da escala.")

    try:
        aba = abrir_aba(SPREADSHEET_ID_EQUIPE, nome_aba)
        valores = aba.get_all_values()
    except PlanilhaError:
        raise
    except Exception as exc:
        logger.exception("Falha ao consultar a escala dos técnicos para edição")
        raise PlanilhaError("Não foi possível consultar a escala antes de gravar.") from exc

    dados = _parsear(valores, date(ano, mes, 1))
    alvos = [
        registro
        for registro in dados["records"]
        if (normalizar(registro["re"]), normalizar(registro["login"])) == (re_alvo, login_alvo)
    ]
    if len(alvos) != 1 or dados["dates"].count(dia) != 1:
        raise ValueError(
            "Não foi possível localizar uma única célula para esse técnico e essa data. "
            "Atualize a escala ou confira os dados na planilha."
        )

    registro = alvos[0]
    atual = registro["dias"].get(dia, "")
    if atual != codigo_exibido:
        carregar_equipe.clear()
        raise MarcacaoDesatualizada(
            "A marcação mudou na planilha desde que foi exibida. Nenhuma alteração foi salva. "
            "Clique em Atualizar para revisar a marcação antes de tentar novamente."
        )
    if atual == codigo:
        return False

    try:
        from gspread.utils import rowcol_to_a1

        celula = rowcol_to_a1(registro["linha_planilha"], dados["colunas_data"][dia])
        aba.update(range_name=celula, values=[[codigo]], raw=True)
    except Exception as exc:
        logger.exception("Falha ao gravar a marcação da escala dos técnicos")
        raise PlanilhaError(
            "Não consegui salvar na planilha. Verifique se a conta de serviço do portal "
            "tem permissão de edição na planilha da escala dos técnicos e tente novamente."
        ) from exc

    carregar_equipe.clear()
    return True

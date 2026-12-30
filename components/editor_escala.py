"""Formulário administrativo para alterar a marcação diária de um técnico."""

from __future__ import annotations

import html
from datetime import date

import streamlit as st

from components.componentes import render_section_header
from utils._escala_equipe import (
    CODIGOS,
    CODIGOS_EDITAVEIS,
    MarcacaoDesatualizada,
    salvar_marcacao_tecnico,
)
from utils._folgas import (
    CODIGOS as CODIGOS_OPERACAO,
    CODIGOS_EDITAVEIS as CODIGOS_OPERACAO_EDITAVEIS,
    MarcacaoDesatualizada as MarcacaoOperacaoDesatualizada,
    salvar_marcacao_operacao,
)
from utils._planilhas import PlanilhaError
from utils._texto import normalizar


def _rotulo_tecnico(registro: dict) -> str:
    login = f" · {registro['login']}" if registro["login"] else ""
    return f"{registro['nome']} · RE {registro['re']}{login}"


def _rotulo_codigo(codigo: str) -> str:
    if codigo in CODIGOS:
        return f"{codigo} · {CODIGOS[codigo]}"
    return codigo or "Sem marcação"


@st.dialog("Editar marcação da escala", dismissible=False)
def render_dialogo_marcacao(mes_escala: str, registro: dict, dia: date) -> None:
    atual = registro["dias"].get(dia, "")
    chave = (mes_escala, registro["re"], registro["login"], dia.isoformat(), atual)
    with st.container(border=True):
        st.markdown(f"### {html.escape(registro['nome'])}")
        st.caption(f"RE {html.escape(registro['re'])} · {dia:%d/%m/%Y}")
        st.text(f"Marcação atual: {_rotulo_codigo(atual)}")

    with st.form(f"equipe_edicao_celula_{chave!r}", enter_to_submit=False):
        st.caption("Escolha a nova marcação")
        codigo = st.selectbox(
            "Nova marcação",
            list(CODIGOS_EDITAVEIS),
            index=None,
            format_func=_rotulo_codigo,
            placeholder="Selecione a nova marcação…",
            required=True,
        )
        salvar, cancelar = st.columns(2)
        submetido = salvar.form_submit_button(
            "Salvar alteração", type="primary", width="stretch"
        )
        cancelado = cancelar.form_submit_button("Cancelar", width="stretch")

    if cancelado:
        st.session_state["equipe_celula_edicao"] = None
        st.rerun()

    if not submetido:
        return
    if codigo is None:
        st.warning("Selecione a nova marcação antes de salvar.")
        return

    try:
        with st.spinner("Salvando alteração na planilha…"):
            alterada = salvar_marcacao_tecnico(
                mes_escala,
                re_tecnico=registro["re"],
                login=registro["login"],
                dia=dia,
                codigo=codigo,
                codigo_exibido=atual,
            )
    except MarcacaoDesatualizada as exc:
        st.session_state["equipe_edicao_aviso"] = str(exc)
        st.session_state["equipe_celula_edicao"] = None
        st.rerun()
    except (PermissionError, PlanilhaError, ValueError) as exc:
        st.error(str(exc))
        return

    if not alterada:
        st.info("A marcação escolhida já consta na escala. Nada foi alterado.")
        return

    st.session_state["equipe_edicao_sucesso"] = (
        f"Marcação de {registro['nome']} em {dia:%d/%m/%Y} atualizada para "
        f"{_rotulo_codigo(codigo)}."
    )
    st.session_state["equipe_celula_edicao"] = None
    st.rerun()


def render_editor_escala(mes_escala: str, registros: list[dict], datas: list[date]) -> None:
    render_section_header("📝", "Editar escala dos técnicos", badge=mes_escala)
    st.caption("Altere um dia por vez. Ao salvar, a nova marcação é gravada na planilha da equipe.")
    if mensagem := st.session_state.pop("equipe_edicao_sucesso", None):
        st.success(mensagem)

    tecnicos = {_rotulo_tecnico(registro): registro for registro in registros}
    col_tecnico, col_dia = st.columns([2, 1])
    tecnico = col_tecnico.selectbox(
        "Técnico",
        sorted(tecnicos, key=normalizar),
        index=None,
        placeholder="Busque pelo nome ou RE…",
        key=f"equipe_edicao_tecnico_{mes_escala}",
    )
    dia = col_dia.selectbox(
        "Data",
        sorted(set(datas)),
        index=None,
        format_func=lambda data: data.strftime("%d/%m/%Y"),
        placeholder="Selecione um dia da escala…",
        key=f"equipe_edicao_dia_{mes_escala}",
    )
    if tecnico is None or dia is None:
        st.info("Selecione um técnico e uma data para ver a marcação atual.")
        return

    registro = tecnicos[tecnico]
    atual = registro["dias"].get(dia, "")
    # Se o alvo ou a marcação exibida mudar num rerun, descarta o formulário anterior.
    chave = (mes_escala, registro["re"], registro["login"], dia.isoformat(), atual)
    with st.form(f"equipe_edicao_{chave!r}", enter_to_submit=False):
        st.text(f"Marcação atual: {_rotulo_codigo(atual)}")
        codigo = st.selectbox(
            "Nova marcação",
            list(CODIGOS_EDITAVEIS),
            index=None,
            format_func=_rotulo_codigo,
            placeholder="Selecione a nova marcação…",
            required=True,
        )
        submetido = st.form_submit_button("Salvar alteração", type="primary")

    if not submetido:
        return
    if codigo is None:
        st.warning("Selecione a nova marcação antes de salvar.")
        return

    try:
        with st.spinner("Salvando alteração na planilha…"):
            alterada = salvar_marcacao_tecnico(
                mes_escala,
                re_tecnico=registro["re"],
                login=registro["login"],
                dia=dia,
                codigo=codigo,
                codigo_exibido=atual,
            )
    except MarcacaoDesatualizada as exc:
        st.warning(str(exc))
    except (PermissionError, PlanilhaError, ValueError) as exc:
        st.error(str(exc))
    else:
        if not alterada:
            st.info("A marcação escolhida já consta na escala. Nada foi alterado.")
            return
        st.session_state["equipe_edicao_sucesso"] = (
            f"Marcação de {registro['nome']} em {dia:%d/%m/%Y} atualizada para "
            f"{_rotulo_codigo(codigo)}."
        )
        st.rerun()


def _rotulo_operacao(codigo: str) -> str:
    if codigo in CODIGOS_OPERACAO:
        return f"{codigo} · {CODIGOS_OPERACAO[codigo]}"
    return codigo or "Sem marcação"


@st.dialog("Editar marcação da operação", dismissible=False)
def render_dialogo_marcacao_operacao(
    mes_escala: str, registro: dict, dia: date
) -> None:
    atual = registro["dias"].get(dia, "")
    chave = (
        mes_escala,
        registro["re"],
        registro["nome"],
        dia.isoformat(),
        atual,
    )
    with st.container(border=True):
        st.markdown(f"### {html.escape(registro['nome'])}")
        st.caption(
            f"RE {html.escape(registro['re'] or '—')} · "
            f"{registro.get('funcao') or '—'} · {dia:%d/%m/%Y}"
        )
        st.text(f"Marcação atual: {_rotulo_operacao(atual)}")

    with st.form(f"operacao_edicao_celula_{chave!r}", enter_to_submit=False):
        codigo = st.selectbox(
            "Nova marcação",
            list(CODIGOS_OPERACAO_EDITAVEIS),
            index=None,
            format_func=_rotulo_operacao,
            placeholder="Selecione a nova marcação…",
            required=True,
        )
        salvar, cancelar = st.columns(2)
        submetido = salvar.form_submit_button(
            "Salvar alteração", type="primary", width="stretch"
        )
        cancelado = cancelar.form_submit_button("Cancelar", width="stretch")

    if cancelado:
        st.session_state["operacao_celula_edicao"] = None
        st.rerun()
    if not submetido:
        return
    if codigo is None:
        st.warning("Selecione a nova marcação antes de salvar.")
        return

    try:
        with st.spinner("Salvando alteração na planilha…"):
            alterada = salvar_marcacao_operacao(
                mes_escala,
                re_colaborador=registro["re"],
                nome_colaborador=registro["nome"],
                dia=dia,
                codigo=codigo,
                codigo_exibido=atual,
            )
    except MarcacaoOperacaoDesatualizada as exc:
        st.session_state["operacao_edicao_aviso"] = str(exc)
        st.session_state["operacao_celula_edicao"] = None
        st.rerun()
    except (PermissionError, PlanilhaError, ValueError) as exc:
        st.error(str(exc))
        return

    if not alterada:
        st.info("A marcação escolhida já consta na escala. Nada foi alterado.")
        return

    st.session_state["operacao_edicao_sucesso"] = (
        f"Marcação de {registro['nome']} em {dia:%d/%m/%Y} atualizada para "
        f"{_rotulo_operacao(codigo)}."
    )
    st.session_state["operacao_celula_edicao"] = None
    st.rerun()

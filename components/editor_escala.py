"""Formulário administrativo para alterar a marcação diária de um técnico."""

from __future__ import annotations

from datetime import date

import streamlit as st

from components.componentes import render_section_header
from utils._escala_equipe import (
    CODIGOS,
    CODIGOS_EDITAVEIS,
    MarcacaoDesatualizada,
    salvar_marcacao_tecnico,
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

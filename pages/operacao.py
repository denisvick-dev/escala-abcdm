"""Página exclusiva do Admin com a escala completa da operação.

Mostra a grade diária de todos os colaboradores da planilha
``Escala Operação ABCDM``, agrupados pelas seções (monitores de campo,
analistas, líderes e IQs). O acesso é bloqueado para perfis que não
administrativos.
"""

from __future__ import annotations

import html
import logging
import textwrap
from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st

from utils._folgas import CODIGOS, FOLGAS, MESES_ESCALA, carregar_escala
from utils._texto import normalizar

logger = logging.getLogger(__name__)

st.set_page_config(
    page_title="Escala da Operação | TOTALE",
    page_icon="📋",
    layout="wide",
    initial_sidebar_state="expanded",
)

if not st.session_state.get("authenticated", False):
    st.switch_page("streamlit_app.py")

info_logado = st.session_state.get("user_info", {}) or {}
nome_logado = str(info_logado.get("tecnico", "")).strip()
login_logado = str(info_logado.get("login", "")).strip().upper()
user_logado = str(info_logado.get("user", "")).strip()
perfil_logado = str(info_logado.get("perfil", "")).strip()
is_admin = bool(st.session_state.get("is_admin", False)) or normalizar(perfil_logado) in {
    "ADMIN", "ADM", "ADMINISTRADOR", "GESTOR", "MANAGER", "SUPERVISOR", "COORDENADOR"
}

from components.componentes import (
    aplicar_estilo,
    aplicar_tema_claro,
    injetar_css_menu_nomes,
    render_hero_totale_1,
    render_kpi,
    render_rodape_atualizacao,
    render_section_header,
    render_sidebar_portal,
)

aplicar_estilo()
aplicar_tema_claro()
injetar_css_menu_nomes()
render_sidebar_portal(
    nome=nome_logado,
    login=login_logado,
    user=user_logado,
    perfil=perfil_logado,
    pagina_logout="streamlit_app.py",
)

st.markdown(
    textwrap.dedent(
        """
    <style>
      .op-wrap { overflow:auto; max-height:68vh; border:1px solid #DCE5ED; border-radius:14px;
        background:#FFFFFF; box-shadow:0 7px 20px rgba(15,43,71,.045); }
      .op-table { border-collapse:separate; border-spacing:0; width:100%; }
      .op-sticky { position:sticky; left:0; background:#FFFFFF; }
      .op-th { position:sticky; top:0; z-index:2; background:#F8FAFC; color:#012869;
        font-size:11px; font-weight:850; text-align:center; padding:9px 6px;
        border-bottom:2px solid #DCE5ED; border-right:1px solid #EEF2F6; white-space:nowrap; }
      .op-th.op-sticky { z-index:4; text-align:left; padding-left:12px; }
      .op-th .op-dia { font-size:12px; font-variant-numeric:tabular-nums; }
      .op-th .op-semana { font-size:9px; color:#64748B; letter-spacing:.06em; margin-top:2px; }
      .op-td { padding:7px 8px; border-bottom:1px solid #EEF2F6; border-right:1px solid #F1F5F9;
        text-align:center; font-size:12px; color:#334155; }
      .op-nome { min-width:230px; font-weight:750; color:#0F2E52; white-space:nowrap;
        padding-left:12px !important; text-align:left !important; }
      .op-re { min-width:72px; color:#64748B; font-family:'IBM Plex Mono',monospace; font-size:11px; }
      .op-funcao { min-width:130px; color:#475569; white-space:nowrap; text-align:left !important; }
      .op-today { background:#FFF2A8 !important; }
      .op-th.op-today, .op-edit-head.op-today {
        background:#FFF0D9 !important; color:#9A3412; box-shadow:inset 0 -3px #F37C04;
      }
      .op-td.op-today { background:#FFF8E7 !important; box-shadow:inset 1px 0 #F4C37A,inset -1px 0 #F4C37A; }
      .op-today-label { display:inline-block; margin-top:3px; color:#C2410C; font-size:8px;
        font-weight:950; letter-spacing:.08em; }
      .st-key-operacao_grade_editavel [class*="st-key-op-today-cell"] {
        padding:2px; border-radius:9px; background:#FFF2A8;
        box-shadow:inset 0 0 0 1px #F4C37A;
      }
      .st-key-operacao_grade_editavel [class*="st-key-op-today-cell"] button {
        outline:1px solid #F37C04; outline-offset:0;
      }
      .op-chip { display:inline-block; min-width:36px; padding:3px 7px; border-radius:7px;
        font-size:11px; font-weight:900; letter-spacing:.02em; }
      .op-work { background:#E5E7EB; color:#334155; }
      .op-off { background:#11613D; color:#FFFFFF; }
      .op-comp { background:#FFF0D9; color:#854D0E; }
      .op-holiday { background:#DCFCE7; color:#166534; }
      .op-plantao { background:#FDE68A; color:#78350F; }
      .op-other { background:#EDE9FE; color:#5B21B6; }
      .st-key-operacao_grade_editavel { max-height:68vh; overflow:auto; border:1px solid #DCE5ED;
        border-radius:14px; background:#FFFFFF; }
      .st-key-operacao_grade_editavel [data-testid="stHorizontalBlock"] { width:max-content; min-width:100%;
        flex-wrap:nowrap !important; gap:0 !important; }
      .st-key-operacao_grade_editavel [data-testid="stVerticalBlock"] { gap:0 !important; }
      .st-key-operacao_grade_editavel [data-testid="stColumn"] { flex:1 0 52px !important; min-width:52px !important;
        padding:0 4px !important; }
      .st-key-operacao_grade_editavel [data-testid="stColumn"]:nth-child(1) { position:sticky; left:0; z-index:3;
        flex:0 0 230px !important; min-width:230px !important; background:#FFFFFF; }
      .st-key-operacao_grade_editavel [data-testid="stColumn"]:nth-child(2) { position:sticky; left:230px; z-index:3;
        flex:0 0 72px !important; min-width:72px !important; background:#FFFFFF; }
      .st-key-operacao_grade_editavel [data-testid="stColumn"]:nth-child(3) { position:sticky; left:302px; z-index:3;
        flex:0 0 130px !important; min-width:130px !important; background:#FFFFFF; }
      .op-edit-head { color:#012869; font-size:11px; font-weight:850; padding:8px 5px;
        text-align:center; white-space:nowrap; }
      .op-edit-name { color:#0F2E52; font-size:12px; font-weight:750; padding:8px 5px;
        overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
      .op-edit-re, .op-edit-funcao { color:#64748B; font-size:11px; padding:8px 5px;
        overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
      .st-key-operacao_grade_editavel [data-testid="stColumn"] button { min-height:27px; height:27px; padding:0 3px;
        border:0; border-radius:7px; font-size:11px; font-weight:900; }
      .st-key-operacao_grade_editavel [class*="st-key-op-cell-work"] button { background:#E5E7EB; color:#334155; }
      .st-key-operacao_grade_editavel [class*="st-key-op-cell-off"] button { background:#11613D; color:#FFFFFF; }
      .st-key-operacao_grade_editavel [class*="st-key-op-cell-comp"] button { background:#FFF0D9; color:#854D0E; }
      .st-key-operacao_grade_editavel [class*="st-key-op-cell-holiday"] button { background:#DCFCE7; color:#166534; }
      .st-key-operacao_grade_editavel [class*="st-key-op-cell-plantao"] button { background:#FDE68A; color:#78350F; }
      .st-key-operacao_grade_editavel [class*="st-key-op-cell-other"] button { background:#EDE9FE; color:#5B21B6; }
      .st-key-operacao_grade_editavel [class*="st-key-op-cell-empty"] button { background:#F8FAFC; color:#94A3B8; }
      .op-grupo td { position:sticky; left:0; background:linear-gradient(90deg,#F1F5F9 0%,#FFFFFF 65%);
        color:#012869; font-weight:850; font-size:12px; letter-spacing:.05em; padding:9px 12px;
        border-bottom:1px solid #DCE5ED; }
      .op-legend { display:flex; flex-wrap:wrap; gap:8px; margin:14px 0 4px; }
      .op-leg { padding:7px 11px; border:1px solid #E2E8F0; border-radius:9px;
        background:#FFFFFF; color:#475569; font-size:12px; font-weight:650; }
      .op-leg b { color:#012869; margin-right:4px; }
      .op-leg.op-work { background:#E5E7EB; border-color:#BFC7D1; color:#334155; }
      .op-leg.op-off { background:#11613D; border-color:#0D5635; color:#FFFFFF; }
      .op-leg.op-off b { color:#FFFFFF; }
      .op-leg.op-holiday { background:#DCFCE7; border-color:#86EFAC; color:#14532D; }
      .op-leg.op-plantao { background:#FEF3C7; border-color:#FBBF24; color:#78350F; }
      .op-leg.op-other { background:#EDE9FE; border-color:#C4B5FD; color:#5B21B6; }
      @media(max-width:700px) {
        .op-nome { min-width:160px; font-size:11px; }
        .op-funcao { display:none; }
        .op-th .op-dia { font-size:10px; }
        .op-chip { min-width:30px; padding:2px 5px; font-size:10px; }
      }
    </style>
        """
    ).strip(),
    unsafe_allow_html=True,
)

render_hero_totale_1(
    titulo="Escala da Operação",
    subtitulo="Visão completa de toda a operação: monitores, analistas, líderes e IQs.",
    icone="calendar_month",
    badge="Escala Operação ABCDM · fonte no Google Drive",
)

if not is_admin:
    st.warning("Esta página é exclusiva do perfil Admin.")
    st.caption(
        "Sua sessão não tem perfil administrativo. Peça à liderança para liberar o "
        "acesso ou use o menu para voltar à Nova Escala 5x2."
    )
    st.stop()

mes_selecionado = st.selectbox(
    "Mês da escala", list(MESES_ESCALA), key="mes_escala_operacao"
)
nome_aba, ano_selecionado, numero_mes_selecionado = MESES_ESCALA[mes_selecionado]
with st.spinner("Carregando a escala da operação…"):
    escala = carregar_escala(nome_aba=nome_aba)

if not escala:
    st.error("Não foi possível acessar a planilha da escala da operação neste momento.")
    st.info(
        "Confira se a planilha está disponível para exportação ou compartilhada com a "
        "service account configurada no portal. Depois, tente novamente."
    )
    if st.button("Tentar novamente", type="primary"):
        carregar_escala.clear()
        st.rerun()
    st.stop()

records: list[dict] = escala["records"]
datas: list = [
    data
    for data in escala["dates"]
    if (data.year, data.month) == (ano_selecionado, numero_mes_selecionado)
]
if not datas:
    st.error(f"A aba selecionada não contém datas de {mes_selecionado}.")
    st.stop()
periodo = f"{datas[0].strftime('%d/%m/%Y')} a {datas[-1].strftime('%d/%m/%Y')}"
hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date()

# ── Filtro por nome ─────────────────────────────────────────────────
filtro = st.text_input(
    "Filtrar por nome",
    key="filtro_nome_operacao",
    placeholder="Digite parte do nome do colaborador…",
)
if filtro:
    alvo_filtro = normalizar(filtro)
    records = [
        registro
        for registro in records
        if alvo_filtro in normalizar(str(registro.get("nome") or ""))
    ]

if not records:
    if filtro:
        st.info(f"Nenhum colaborador encontrado para «{filtro}».")
    else:
        st.warning("Nenhum registro encontrado na escala da operação.")
    st.stop()

# Agrupa por seção preservando a ordem da planilha.
ordem_secoes: list[str] = []
secoes: dict[str, list[dict]] = {}
for registro in records:
    secao = registro.get("grupo") or "Demais"
    if secao not in secoes:
        secoes[secao] = []
        ordem_secoes.append(secao)
    secoes[secao].append(registro)
grupos = [(secao, secoes[secao]) for secao in ordem_secoes]

render_section_header(
    "📋",
    "Toda a operação",
    badge=f"{len(records)} colaboradores · {periodo}",
)

tem_hoje = hoje in datas
if tem_hoje:
    trabalhando = sum(1 for r in records if r["dias"].get(hoje) == "T")
    folgas_hoje = sum(1 for r in records if r["dias"].get(hoje) in FOLGAS)
    plantoes_hoje = sum(1 for r in records if r["dias"].get(hoje) in {"PD", "PF"})
    sub_hoje = f"Hoje, {hoje.strftime('%d/%m')}"
    sub_folga = "F · FC · FF"
    sub_plantao = "PD · PF"
else:
    trabalhando = folgas_hoje = plantoes_hoje = None
    sub_hoje = sub_folga = sub_plantao = "Fora do período da escala"

k1, k2, k3, k4 = st.columns(4)
render_kpi(k1, "Colaboradores", str(len(records)), "Toda a operação", tema="azul", colorida=True)
render_kpi(k2, "Trabalhando hoje", "—" if trabalhando is None else str(trabalhando), sub_hoje, tema="cinza", colorida=True)
render_kpi(k3, "Em folga hoje", "—" if folgas_hoje is None else str(folgas_hoje), sub_folga, tema="verde", colorida=True)
render_kpi(k4, "Plantões hoje", "—" if plantoes_hoje is None else str(plantoes_hoje), sub_plantao, tema="laranja", colorida=True)


# ── Grade diária completa ───────────────────────────────────────────
def _classe_dia(codigo: str) -> str:
    return {
        "T": "op-work",
        "F": "op-off",
        "FC": "op-comp",
        "FF": "op-holiday",
        "PD": "op-plantao",
        "PF": "op-plantao",
    }.get(codigo, "op-other")


def _selecionar_celula_operacao(
    mes_escala: str, re_colaborador: str, nome_colaborador: str, dia: date
) -> None:
    st.session_state["operacao_celula_edicao"] = (
        mes_escala,
        re_colaborador,
        nome_colaborador,
        dia,
    )


def render_grade(
    grupos_secoes: list[tuple[str, list[dict]]],
    datas_grade: list,
    *,
    editavel: bool = False,
    mes_escala: str = "",
) -> None:
    """Grade completa da operação: seções → colaboradores → dias."""
    dias_semana = ["SEG", "TER", "QUA", "QUI", "SEX", "SÁB", "DOM"]
    if editavel:
        st.caption("Clique em uma célula para editar a marcação da operação.")
        with st.container(key="operacao_grade_editavel"):
            cabecalho = st.columns([4, 1.2, 2, *([0.8] * len(datas_grade))])
            cabecalho[0].markdown("<div class='op-edit-head'>Colaborador</div>", unsafe_allow_html=True)
            cabecalho[1].markdown("<div class='op-edit-head'>RE</div>", unsafe_allow_html=True)
            cabecalho[2].markdown("<div class='op-edit-head'>Função</div>", unsafe_allow_html=True)
            for coluna, dia in zip(cabecalho[3:], datas_grade):
                destaque_hoje = " op-today" if dia == hoje else ""
                rotulo_hoje = (
                    "<span class='op-today-label'>HOJE</span>"
                    if dia == hoje
                    else ""
                )
                coluna.markdown(
                    f"<div class='op-edit-head{destaque_hoje}'>"
                    f"{dia:%d/%m}<br><small>{dias_semana[dia.weekday()]}</small>"
                    f"{rotulo_hoje}</div>",
                    unsafe_allow_html=True,
                )

            indice_registro = 0
            for nome_secao, equipe in grupos_secoes:
                st.markdown(
                    f"**▸ {html.escape(nome_secao)} · {len(equipe)}**"
                )
                for registro in equipe:
                    linha = st.columns([4, 1.2, 2, *([0.8] * len(datas_grade))])
                    linha[0].markdown(
                        "<div class='op-edit-name' "
                        f"title=\"{html.escape(registro['nome'], quote=True)}\">"
                        f"{html.escape(registro['nome'])}</div>",
                        unsafe_allow_html=True,
                    )
                    linha[1].markdown(
                        f"<div class='op-edit-re'>{html.escape(registro['re'] or '—')}</div>",
                        unsafe_allow_html=True,
                    )
                    linha[2].markdown(
                        "<div class='op-edit-funcao' "
                        f"title=\"{html.escape(registro['funcao'] or '—', quote=True)}\">"
                        f"{html.escape(registro['funcao'] or '—')}</div>",
                        unsafe_allow_html=True,
                    )
                    for coluna, dia in zip(linha[3:], datas_grade):
                        codigo = str(registro["dias"].get(dia, "") or "").upper()
                        classe = _classe_dia(codigo).removeprefix("op-") if codigo else "empty"
                        celula = (
                            coluna.container(key=f"op-today-cell-{indice_registro}")
                            if dia == hoje
                            else coluna
                        )
                        celula.button(
                            codigo or "—",
                            key=f"op-cell-{classe}-{indice_registro}-{dia:%Y%m%d}",
                            help=(
                                f"{dia:%d/%m/%Y} · "
                                f"{CODIGOS.get(codigo, codigo) if codigo else 'Sem marcação'}"
                            ),
                            width="stretch",
                            on_click=_selecionar_celula_operacao,
                            args=(mes_escala, registro["re"], registro["nome"], dia),
                        )
                    indice_registro += 1
        return

    n_colunas = 3 + len(datas_grade)
    partes = [
        "<div class='op-wrap'><table class='op-table'><thead><tr>",
        "<th class='op-th op-sticky'>Colaborador</th>",
        "<th class='op-th'>RE</th>",
        "<th class='op-th'>Função</th>",
    ]
    for dia in datas_grade:
        classe = " op-today" if dia == hoje else ""
        rotulo_hoje = (
            "<span class='op-today-label'>HOJE</span>" if dia == hoje else ""
        )
        partes.append(
            f"<th class='op-th{classe}'><div class='op-dia'>{dia.strftime('%d/%m')}</div>"
            f"<div class='op-semana'>{dias_semana[dia.weekday()]}</div>{rotulo_hoje}</th>"
        )
    partes.append("</tr></thead><tbody>")

    for nome_secao, equipe in grupos_secoes:
        partes.append(
            f"<tr class='op-grupo'><td colspan='{n_colunas}'>"
            f"▸ {html.escape(nome_secao)} · {len(equipe)}</td></tr>"
        )
        for registro in equipe:
            partes.append("<tr>")
            partes.append(
                f"<td class='op-td op-sticky op-nome'>{html.escape(registro['nome'])}</td>"
            )
            partes.append(f"<td class='op-td op-re'>{html.escape(registro['re'])}</td>")
            partes.append(
                f"<td class='op-td op-funcao'>{html.escape(registro['funcao'] or '—')}</td>"
            )
            for dia in datas_grade:
                codigo = str(registro["dias"].get(dia, "") or "").upper()
                classe = " op-today" if dia == hoje else ""
                if codigo:
                    rotulo = CODIGOS.get(codigo, codigo)
                    partes.append(
                        f"<td class='op-td{classe}'><span class='op-chip "
                        f"{_classe_dia(codigo)}' title=\"{dia.strftime('%d/%m/%Y')} · "
                        f"{html.escape(rotulo)}\">{html.escape(codigo)}</span></td>"
                    )
                else:
                    partes.append(f"<td class='op-td{classe}'></td>")
            partes.append("</tr>")

    partes.append("</tbody></table></div>")
    st.markdown("".join(partes), unsafe_allow_html=True)


render_grade(
    grupos,
    datas,
    editavel=is_admin,
    mes_escala=mes_selecionado,
)

st.markdown(
    "<div class='op-legend'>"
    "<span class='op-leg op-work'><b>T</b> Trabalho</span>"
    "<span class='op-leg op-off'><b>F</b> Folga</span>"
    "<span class='op-leg'><b>FC</b> Folga compensatória</span>"
    "<span class='op-leg op-holiday'><b>FF</b> Feriado / descanso</span>"
    "<span class='op-leg op-other'><b>FE</b> Férias</span>"
    "<span class='op-leg op-plantao'><b>PD/PF</b> Plantão</span>"
    "</div>",
    unsafe_allow_html=True,
)
render_rodape_atualizacao(
    "escala",
    carregar_escala,
    "Fonte: planilha Escala Operação ABCDM no Google Drive. "
    "Em caso de divergência, confirme com a liderança.",
)

if is_admin:
    if mensagem := st.session_state.pop("operacao_edicao_sucesso", None):
        st.success(mensagem)
    if aviso := st.session_state.pop("operacao_edicao_aviso", None):
        st.warning(aviso)

    selecao = st.session_state.get("operacao_celula_edicao")
    if selecao:
        mes_edicao, re_edicao, nome_edicao, dia_edicao = selecao
        registro_edicao = next(
            (
                registro
                for registro in records
                if (
                    normalizar(registro["re"]) == normalizar(re_edicao)
                    if re_edicao
                    else normalizar(registro["nome"]) == normalizar(nome_edicao)
                )
            ),
            None,
        )
        if mes_edicao != mes_selecionado or registro_edicao is None or dia_edicao not in datas:
            st.session_state["operacao_celula_edicao"] = None
        else:
            try:
                from components.editor_escala import render_dialogo_marcacao_operacao
            except ImportError:
                logger.exception("Não foi possível carregar o editor da escala da operação")
                st.error(
                    "Não foi possível carregar o editor. Atualize os arquivos do portal e "
                    "reinicie o Streamlit."
                )
            else:
                render_dialogo_marcacao_operacao(
                    mes_edicao,
                    registro_edicao,
                    dia_edicao,
                )

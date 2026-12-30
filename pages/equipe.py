"""Página com a escala da equipe do monitor logado.

Mostra a grade diária dos técnicos vinculados ao monitor da sessão
(colunas ``RE Monitor`` / ``Monitor`` da planilha ``Escala ABCDM``).
Perfis administrativos e o perfil **IQ** (Inspeção de Qualidade) podem
alternar entre todas as equipes — o IQ não é monitor de nenhuma equipe,
mas acompanha a escala completa dos técnicos. A edição das marcações é
exclusiva das sessões administrativas.
"""

from __future__ import annotations

import html
import logging
import textwrap
from datetime import date, datetime
from zoneinfo import ZoneInfo

import streamlit as st

from utils._escala_equipe import (
    AFASTAMENTOS,
    CODIGOS,
    FOLGAS,
    carregar_equipe,
    equipe_do_monitor,
    identificar_monitor,
)
from utils._folgas import MESES_ESCALA
from utils._logins import perfil_e_admin
from utils._texto import normalizar

logger = logging.getLogger(__name__)

st.set_page_config(
    page_title="Escala da Equipe | TOTALE",
    page_icon="👥",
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
is_admin = bool(st.session_state.get("is_admin", False)) or perfil_e_admin(perfil_logado)
# Perfil IQ (Inspeção de Qualidade) acompanha a escala completa dos
# técnicos, com o mesmo seletor de equipes do admin — sem acesso às
# demais áreas administrativas.
is_iq = normalizar(perfil_logado) == "IQ"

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

_FONTE = (
    "Fonte: planilha Escala dos técnicos no Google Drive. "
    "Em caso de divergência, confirme com a liderança."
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
      .eq-wrap { overflow:auto; max-height:68vh; border:1px solid #DCE5ED; border-radius:14px;
        background:#FFFFFF; box-shadow:0 7px 20px rgba(15,43,71,.045); }
      .eq-table { border-collapse:separate; border-spacing:0; width:100%; }
      .eq-sticky { position:sticky; left:0; z-index:1; background:#FFFFFF; }
      .eq-th { position:sticky; top:0; z-index:2; background:#F8FAFC; color:#012869;
        font-size:11px; font-weight:850; text-align:center; padding:9px 6px;
        border-bottom:2px solid #DCE5ED; border-right:1px solid #EEF2F6; white-space:nowrap; }
      .eq-th.eq-sticky { z-index:4; text-align:left; padding-left:12px; }
      .eq-th .eq-dia { font-size:12px; font-variant-numeric:tabular-nums; }
      .eq-th .eq-semana { font-size:9px; color:#64748B; letter-spacing:.06em; margin-top:2px; }
      .eq-td { padding:7px 8px; border-bottom:1px solid #EEF2F6; border-right:1px solid #F1F5F9;
        text-align:center; font-size:12px; color:#334155; }
      .eq-nome { min-width:215px; font-weight:750; color:#0F2E52; white-space:nowrap;
        padding-left:12px !important; text-align:left !important; }
      .eq-nome span { display:block; overflow:hidden; text-overflow:ellipsis; }
      .eq-re { min-width:72px; color:#64748B; font-family:'IBM Plex Mono',monospace; font-size:11px; }
      .eq-table tbody tr:not(.eq-grupo):nth-child(even) .eq-td { background:#F8FAFC; }
      .eq-table tbody tr:not(.eq-grupo):hover .eq-td { background:#F1F7FC; }
      .eq-today { background:#FFF2A8 !important; }
      .eq-th.eq-today, .eq-edit-head.eq-today {
        background:#FFF0D9 !important; color:#9A3412; box-shadow:inset 0 -3px #F37C04;
      }
      .eq-td.eq-today { background:#FFF8E7 !important; box-shadow:inset 1px 0 #F4C37A,inset -1px 0 #F4C37A; }
      .eq-today-label { display:inline-block; margin-top:3px; color:#C2410C; font-size:8px;
        font-weight:950; letter-spacing:.08em; }
      .st-key-equipe_grade_editavel [class*="st-key-eq-today-cell"] {
        padding:2px; border-radius:9px; background:#FFF2A8;
        box-shadow:inset 0 0 0 1px #F4C37A;
      }
      .st-key-equipe_grade_editavel [class*="st-key-eq-today-cell"] button {
        outline:1px solid #F37C04; outline-offset:0;
      }
      .eq-chip { display:inline-block; min-width:36px; padding:3px 7px; border-radius:7px;
        font-size:11px; font-weight:900; letter-spacing:.02em; }
      .eq-work { background:#E5E7EB; color:#334155; }
      .eq-ft { background:#F3F4F6; color:#000000; }
      .eq-off { background:#11613D; color:#FFFFFF; }
      .eq-comp { background:#FFF0D9; color:#854D0E; }
      .eq-holiday { background:#DCFCE7; color:#166534; }
      .eq-plantao { background:#FDE68A; color:#78350F; }
      .eq-absence { background:#FEE2E2; color:#B91C1C; }
      .eq-other { background:#EDE9FE; color:#5B21B6; }
      .eq-grupo td { position:sticky; left:0; background:linear-gradient(90deg,#F1F5F9 0%,#FFFFFF 65%);
        color:#012869; font-weight:850; font-size:12px; letter-spacing:.04em; padding:9px 12px;
        border-bottom:1px solid #DCE5ED; }
      .eq-legend { display:flex; flex-wrap:wrap; gap:8px; margin:14px 0 4px; }
      .eq-leg { padding:7px 11px; border:1px solid #E2E8F0; border-radius:9px;
        background:#FFFFFF; color:#475569; font-size:12px; font-weight:650; }
      .eq-leg b { color:#012869; margin-right:4px; }
      .eq-leg.eq-work { background:#E5E7EB; border-color:#BFC7D1; color:#334155; }
      .eq-leg.eq-ft { background:#F3F4F6; border-color:#9CA3AF; color:#000000; }
      .eq-leg.eq-ft b { color:#000000; }
      .eq-leg.eq-off { background:#11613D; border-color:#0D5635; color:#FFFFFF; }
      .eq-leg.eq-off b { color:#FFFFFF; }
      .eq-leg.eq-holiday { background:#DCFCE7; border-color:#86EFAC; color:#14532D; }
      .eq-leg.eq-plantao { background:#FEF3C7; border-color:#FBBF24; color:#78350F; }
      .eq-leg.eq-absence { background:#FEE2E2; border-color:#FCA5A5; color:#B91C1C; }
      .eq-leg.eq-absence b { color:#B91C1C; }
      .eq-leg.eq-other { background:#EDE9FE; border-color:#C4B5FD; color:#5B21B6; }
      .st-key-equipe_grade_editavel { overflow:auto; max-height:68vh; border:1px solid #DCE5ED;
        border-radius:14px; background:#FFFFFF; box-shadow:0 7px 20px rgba(15,43,71,.045); }
      .st-key-equipe_grade_editavel [data-testid="stHorizontalBlock"] {
        width:max-content; min-width:100%; flex-wrap:nowrap !important; gap:0 !important;
      }
      .st-key-equipe_grade_editavel [data-testid="stVerticalBlock"] { gap:0 !important; }
      .st-key-equipe_grade_editavel [data-testid="stColumn"] {
        flex:1 0 52px !important; min-width:52px !important; padding:0 4px !important;
      }
      .st-key-equipe_grade_editavel [data-testid="stColumn"]:nth-child(1) {
        position:sticky; left:0; z-index:3; flex:0 0 260px !important;
        min-width:260px !important; background:#FFFFFF;
      }
      .st-key-equipe_grade_editavel [data-testid="stColumn"]:nth-child(2) {
        position:sticky; left:260px; z-index:3; flex:0 0 76px !important;
        min-width:76px !important; background:#FFFFFF;
        box-shadow:4px 0 8px -7px rgba(15,43,71,.55);
      }
      .st-key-equipe_grade_cabecalho { position:sticky; top:0; z-index:5; background:#F8FAFC; }
      .st-key-equipe_grade_cabecalho [data-testid="stColumn"] { background:#F8FAFC; }
      .st-key-equipe_grade_cabecalho [data-testid="stColumn"]:nth-child(-n+2) { z-index:7; }
      .eq-edit-head { color:#012869; font-size:11px; font-weight:850; padding:8px 5px;
        line-height:1.35; text-align:center; white-space:nowrap; }
      .eq-edit-name { color:#0F2E52; font-size:12px; font-weight:750; padding:8px 5px;
        overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
      .eq-edit-re { color:#64748B; font:11px 'IBM Plex Mono',monospace; padding:8px 5px;
        text-align:center; }
      .st-key-equipe_grade_editavel [data-testid="stColumn"] button {
        min-height:27px; height:27px; padding:0 3px; border:0; border-radius:7px;
        font-size:11px; font-weight:900; box-shadow:0 1px 2px rgba(15,43,71,.08);
        transition:filter .15s ease, transform .15s ease;
      }
      .st-key-equipe_grade_editavel [data-testid="stColumn"] button:hover {
        filter:brightness(.95); transform:translateY(-1px);
      }
      .st-key-equipe_grade_editavel [data-testid="stColumn"] button:focus-visible {
        outline:2px solid #F37C04; outline-offset:1px;
      }
      .st-key-equipe_grade_editavel [class*="st-key-eq-cell-work"] button {
        background:#E5E7EB; color:#334155;
      }
      .st-key-equipe_grade_editavel [class*="st-key-eq-cell-ft"] button {
        background:#F3F4F6; color:#000000;
      }
      .st-key-equipe_grade_editavel [class*="st-key-eq-cell-off"] button {
        background:#11613D; color:#FFFFFF;
      }
      .st-key-equipe_grade_editavel [class*="st-key-eq-cell-comp"] button {
        background:#FFF0D9; color:#854D0E;
      }
      .st-key-equipe_grade_editavel [class*="st-key-eq-cell-holiday"] button {
        background:#DCFCE7; color:#166534;
      }
      .st-key-equipe_grade_editavel [class*="st-key-eq-cell-plantao"] button {
        background:#FDE68A; color:#78350F;
      }
      .st-key-equipe_grade_editavel [class*="st-key-eq-cell-absence"] button {
        background:#FEE2E2; color:#B91C1C;
      }
      .st-key-equipe_grade_editavel [class*="st-key-eq-cell-other"] button {
        background:#EDE9FE; color:#5B21B6;
      }
      .st-key-equipe_grade_editavel [class*="st-key-eq-cell-empty"] button {
        background:#F8FAFC; color:#94A3B8;
      }
      @media(max-width:700px) {
        .eq-nome { min-width:150px; font-size:11px; }
        .eq-th .eq-dia { font-size:10px; }
        .eq-chip { min-width:30px; padding:2px 5px; font-size:10px; }
        .st-key-equipe_grade_editavel [data-testid="stColumn"]:nth-child(1) {
          flex-basis:190px !important; min-width:190px !important;
        }
        .st-key-equipe_grade_editavel [data-testid="stColumn"]:nth-child(2) {
          left:190px; flex-basis:64px !important; min-width:64px !important;
        }
      }
    </style>
        """
    ).strip(),
    unsafe_allow_html=True,
)

render_hero_totale_1(
    titulo="Escala da Equipe",
    subtitulo=(
        "Consulte a escala diária das equipes e edite as marcações dos técnicos."
        if is_admin else "Monitores acompanham a escala diária dos técnicos da própria equipe."
    ),
    icone="groups",
    badge="Escala dos técnicos · fonte no Google Drive",
)

mes_selecionado = st.selectbox(
    "Mês da escala", list(MESES_ESCALA), key="mes_escala_equipe"
)
nome_aba, ano_selecionado, numero_mes_selecionado = MESES_ESCALA[mes_selecionado]
if is_admin:
    consulta, edicao = st.tabs(
        ["Consultar escala", "Editar escala"], key="abas_escala_equipe", on_change="rerun"
    )
    editando = edicao.open
    conteudo = edicao if editando else consulta
else:
    editando = False
    consulta = conteudo = st.container()

with conteudo:
    with st.spinner("Carregando a escala da equipe…"):
        dados = carregar_equipe(nome_aba=nome_aba)

    if not dados:
        st.error("Não foi possível acessar a planilha da escala da equipe neste momento.")
        st.info(
            "Confira se a planilha está disponível para exportação ou compartilhada com a "
            "service account configurada no portal. Depois, tente novamente."
        )
        if st.button("Tentar novamente", type="primary"):
            carregar_equipe.clear()
            st.rerun()
        st.stop()

    datas: list = [
        data
        for data in dados["dates"]
        if (data.year, data.month) == (ano_selecionado, numero_mes_selecionado)
    ]
    if not datas:
        st.error(f"A aba selecionada não contém datas de {mes_selecionado}.")
        st.stop()

    if editando:
        # Um editor indisponível não deve bloquear a consulta da escala.
        try:
            from components.editor_escala import render_editor_escala
        except ImportError:
            logger.exception("Não foi possível carregar o editor da escala dos técnicos")
            st.error(
                "Não foi possível carregar o editor. Atualize os arquivos do portal e "
                "reinicie o Streamlit. A aba **Consultar escala** continua disponível."
            )
        else:
            render_editor_escala(mes_selecionado, dados["records"], datas)
            render_rodape_atualizacao("equipe", carregar_equipe, _FONTE)
        st.stop()

periodo = f"{datas[0].strftime('%d/%m/%Y')} a {datas[-1].strftime('%d/%m/%Y')}"
hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date()

# ── Quem pode ver o quê ─────────────────────────────────────────────
re_monitor = identificar_monitor(dados, login=login_logado, nome=nome_logado)
monitor_logado = (
    next(
        (
            monitor
            for monitor in dados["monitores"]
            if normalizar(monitor["re"]) == normalizar(re_monitor)
        ),
        None,
    )
    if re_monitor
    else None
)

registros: list[dict] = []
grupos: list[tuple[str | None, list[dict]]] = []
mostrar_grupos = False

if is_admin or is_iq:
    mapa_opcoes = {
        (
            f"{m['nome']} · RE {m['re']}"
            if str(m["re"]).isdigit()
            else m["nome"]
        ): m["re"]
        for m in dados["monitores"]
    }
    opcoes = ["Todas as equipes", *mapa_opcoes]
    if any(
        not registro["re_monitor"] or not registro["monitor"]
        for registro in dados["records"]
    ):
        opcoes.append("Sem monitor atribuído")
    padrao = (
        (
            f"{monitor_logado['nome']} · RE {monitor_logado['re']}"
            if str(monitor_logado["re"]).isdigit()
            else monitor_logado["nome"]
        )
        if monitor_logado
        else "Todas as equipes"
    )
    escolha = consulta.selectbox("Equipe para exibir", opcoes, index=opcoes.index(padrao))
    if escolha == "Todas as equipes":
        registros = list(dados["records"])
        mostrar_grupos = True
        grupos = [
            (
                monitor["nome"],
                sorted(
                    equipe_do_monitor(dados, monitor["re"]),
                    key=lambda registro: normalizar(registro["nome"]),
                ),
            )
            for monitor in dados["monitores"]
        ]
        grupos = [(nome_m, equipe) for nome_m, equipe in grupos if equipe]
        sem_monitor = [
            registro
            for registro in dados["records"]
            if not registro["re_monitor"] or not registro["monitor"]
        ]
        if sem_monitor:
            grupos.append(
                (
                    "Sem monitor atribuído",
                    sorted(
                        sem_monitor,
                        key=lambda registro: normalizar(registro["nome"]),
                    ),
                )
            )
        titulo_secao = "Todas as equipes"
        badge_prefix = ""
    elif escolha == "Sem monitor atribuído":
        registros = [
            registro
            for registro in dados["records"]
            if not registro["re_monitor"] or not registro["monitor"]
        ]
        grupos = [(None, registros)]
        titulo_secao = "Técnicos sem monitor atribuído"
        badge_prefix = ""
    else:
        re_escolhido = mapa_opcoes[escolha]
        monitor_escolhido = next(
            monitor for monitor in dados["monitores"] if monitor["re"] == re_escolhido
        )
        registros = sorted(
            equipe_do_monitor(dados, re_escolhido),
            key=lambda registro: normalizar(registro["nome"]),
        )
        grupos = [(None, registros)]
        titulo_secao = f"Equipe de {monitor_escolhido['nome']}"
        badge_prefix = (
            f"RE {re_escolhido} · " if str(re_escolhido).isdigit() else ""
        )
elif monitor_logado:
    registros = sorted(
        equipe_do_monitor(dados, monitor_logado["re"]),
        key=lambda registro: normalizar(registro["nome"]),
    )
    grupos = [(None, registros)]
    titulo_secao = f"Equipe de {monitor_logado['nome']}"
    badge_prefix = (
        f"RE {monitor_logado['re']} · "
        if str(monitor_logado["re"]).isdigit()
        else ""
    )
else:
    consulta.warning("Sua conta não está identificada como monitor na escala da equipe.")
    consulta.caption(
        "Peça à liderança para conferir seu vínculo de monitor na planilha. Enquanto "
        "isso, sua escala pessoal continua na página Nova Escala 5x2."
    )
    st.stop()

# ── Filtro por nome ─────────────────────────────────────────────────
filtro = consulta.text_input(
    "Filtrar por nome",
    key="filtro_nome_equipe",
    placeholder="Digite parte do nome do técnico…",
)
if filtro:
    alvo_filtro = normalizar(filtro)

    def _bate_nome(registro: dict) -> bool:
        return alvo_filtro in normalizar(str(registro.get("nome") or ""))

    registros = [registro for registro in registros if _bate_nome(registro)]
    grupos = [
        (nome_m, [registro for registro in equipe if _bate_nome(registro)])
        for nome_m, equipe in grupos
    ]
    grupos = [(nome_m, equipe) for nome_m, equipe in grupos if equipe]

if not registros:
    if filtro:
        consulta.info(f"Nenhum técnico encontrado para «{filtro}».")
    else:
        consulta.info("Nenhum técnico vinculado a esta equipe na planilha.")
    st.stop()

badge_secao = f"{badge_prefix}{len(registros)} técnicos · {periodo}"

# ── Cabeçalho + KPIs ────────────────────────────────────────────────
with consulta:
    render_section_header("👥", titulo_secao, badge=badge_secao)

tem_hoje = hoje in datas
if tem_hoje:
    trabalhando = sum(1 for r in registros if r["dias"].get(hoje) in {"T", "FT"})
    folgas_hoje = sum(1 for r in registros if r["dias"].get(hoje) in FOLGAS)
    afastados_hoje = sum(1 for r in registros if r["dias"].get(hoje) in AFASTAMENTOS)
    sub_hoje = f"Hoje, {hoje.strftime('%d/%m')}"
    sub_folga = "F · FC · FF"
    sub_afast = "Atestado · licença · férias · suspensão"
else:
    trabalhando = folgas_hoje = afastados_hoje = None
    sub_hoje = sub_folga = sub_afast = "Fora do período da escala"

k1, k2, k3, k4 = consulta.columns(4)
render_kpi(k1, "Técnicos na equipe", str(len(registros)), "Vinculados ao monitor", tema="azul", colorida=True)
render_kpi(k2, "Trabalhando hoje", "—" if trabalhando is None else str(trabalhando), sub_hoje, tema="cinza", colorida=True)
render_kpi(k3, "Em folga hoje", "—" if folgas_hoje is None else str(folgas_hoje), sub_folga, tema="verde", colorida=True)
render_kpi(k4, "Afastados hoje", "—" if afastados_hoje is None else str(afastados_hoje), sub_afast, tema="laranja", colorida=True)


# ── Grade diária ────────────────────────────────────────────────────
def _classe_dia(codigo: str) -> str:
    return {
        "T": "eq-work",
        "FT": "eq-ft",
        "F": "eq-off",
        "FC": "eq-comp",
        "FF": "eq-holiday",
        "PD": "eq-plantao",
        "PF": "eq-plantao",
        "FALTA": "eq-absence",
    }.get(codigo, "eq-other")


def _selecionar_celula(
    mes_escala: str, re_tecnico: str, login: str, dia: date
) -> None:
    st.session_state["equipe_celula_edicao"] = (
        mes_escala,
        re_tecnico,
        login,
        dia,
    )


def render_grade(
    grupos_equipe: list[tuple[str | None, list[dict]]],
    datas_grade: list,
    com_grupos: bool,
    *,
    editavel: bool = False,
    mes_escala: str = "",
) -> None:
    """Grade técnica × dias com chips coloridos por código."""
    dias_semana = ["SEG", "TER", "QUA", "QUI", "SEX", "SÁB", "DOM"]
    if editavel:
        st.caption("Clique em uma célula para editar a marcação do técnico.")
        with st.container(key="equipe_grade_editavel"):
            with st.container(key="equipe_grade_cabecalho"):
                cabecalho = st.columns([4, 1, *([0.8] * len(datas_grade))])
                cabecalho[0].markdown("<div class='eq-edit-head'>Técnico</div>", unsafe_allow_html=True)
                cabecalho[1].markdown("<div class='eq-edit-head'>RE</div>", unsafe_allow_html=True)
                for coluna, dia in zip(cabecalho[2:], datas_grade):
                    destaque_hoje = " eq-today" if dia == hoje else ""
                    rotulo_hoje = (
                        "<span class='eq-today-label'>HOJE</span>"
                        if dia == hoje
                        else ""
                    )
                    coluna.markdown(
                        f"<div class='eq-edit-head{destaque_hoje}'>"
                        f"{dia:%d/%m}<br><small>{dias_semana[dia.weekday()]}</small>"
                        f"{rotulo_hoje}</div>",
                        unsafe_allow_html=True,
                    )

            indice_registro = 0
            for nome_grupo, equipe in grupos_equipe:
                if com_grupos:
                    st.markdown(
                        f"**👥 {html.escape(nome_grupo or '')} · {len(equipe)} técnicos**"
                    )
                for registro in equipe:
                    linha = st.columns([4, 1, *([0.8] * len(datas_grade))])
                    linha[0].markdown(
                        "<div class='eq-edit-name' "
                        f"title=\"{html.escape(registro['nome'], quote=True)}\">"
                        f"{html.escape(registro['nome'])}</div>",
                        unsafe_allow_html=True,
                    )
                    linha[1].markdown(
                        f"<div class='eq-edit-re'>{html.escape(registro['re'])}</div>",
                        unsafe_allow_html=True,
                    )
                    for coluna, dia in zip(linha[2:], datas_grade):
                        codigo = str(registro["dias"].get(dia, "") or "").upper()
                        classe = _classe_dia(codigo).removeprefix("eq-") if codigo else "empty"
                        celula = (
                            coluna.container(key=f"eq-today-cell-{indice_registro}")
                            if dia == hoje
                            else coluna
                        )
                        celula.button(
                            codigo or "—",
                            key=f"eq-cell-{classe}-{indice_registro}-{dia:%Y%m%d}",
                            help=(
                                f"{dia:%d/%m/%Y} · "
                                f"{CODIGOS.get(codigo, codigo) if codigo else 'Sem marcação'}"
                            ),
                            width="stretch",
                            on_click=_selecionar_celula,
                            args=(mes_escala, registro["re"], registro["login"], dia),
                        )
                    indice_registro += 1
        return

    n_colunas = 2 + len(datas_grade)
    partes = [
        "<div class='eq-wrap'><table class='eq-table'><thead><tr>",
        "<th class='eq-th eq-sticky'>Técnico</th>",
        "<th class='eq-th'>RE</th>",
    ]
    for dia in datas_grade:
        classe = " eq-today" if dia == hoje else ""
        rotulo_hoje = (
            "<span class='eq-today-label'>HOJE</span>" if dia == hoje else ""
        )
        partes.append(
            f"<th class='eq-th{classe}'><div class='eq-dia'>{dia.strftime('%d/%m')}</div>"
            f"<div class='eq-semana'>{dias_semana[dia.weekday()]}</div>{rotulo_hoje}</th>"
        )
    partes.append("</tr></thead><tbody>")

    for nome_grupo, equipe in grupos_equipe:
        if com_grupos:
            partes.append(
                f"<tr class='eq-grupo'><td colspan='{n_colunas}'>"
                f"👥 {html.escape(nome_grupo or '')} · {len(equipe)} técnicos</td></tr>"
            )
        for registro in equipe:
            partes.append("<tr>")
            partes.append(
                "<td class='eq-td eq-sticky eq-nome' "
                f"title=\"{html.escape(registro['nome'], quote=True)}\">"
                f"<span>{html.escape(registro['nome'])}</span></td>"
            )
            partes.append(f"<td class='eq-td eq-re'>{html.escape(registro['re'])}</td>")
            for dia in datas_grade:
                codigo = str(registro["dias"].get(dia, "") or "").upper()
                classe = " eq-today" if dia == hoje else ""
                if codigo:
                    rotulo = CODIGOS.get(codigo, codigo)
                    partes.append(
                        f"<td class='eq-td{classe}'><span class='eq-chip "
                        f"{_classe_dia(codigo)}' title=\"{dia.strftime('%d/%m/%Y')} · "
                        f"{html.escape(rotulo)}\">{html.escape(codigo)}</span></td>"
                    )
                else:
                    partes.append(f"<td class='eq-td{classe}'></td>")
            partes.append("</tr>")

    partes.append("</tbody></table></div>")
    st.markdown("".join(partes), unsafe_allow_html=True)


with consulta:
    render_grade(
        grupos,
        datas,
        mostrar_grupos,
        editavel=is_admin,
        mes_escala=mes_selecionado,
    )
    st.markdown(
        "<div class='eq-legend'>"
        "<span class='eq-leg eq-work'><b>T</b> Trabalho</span>"
        "<span class='eq-leg eq-ft'><b>FT</b> Folga trabalhada</span>"
        "<span class='eq-leg eq-off'><b>F</b> Folga</span>"
        "<span class='eq-leg'><b>FC</b> Folga compensatória</span>"
        "<span class='eq-leg eq-holiday'><b>FF</b> Feriado / descanso</span>"
        "<span class='eq-leg eq-plantao'><b>PD/PF</b> Plantão</span>"
        "<span class='eq-leg eq-absence'><b>FALTA</b> Ausência</span>"
        "<span class='eq-leg eq-other'><b>BH</b> Banco de horas</span>"
        "<span class='eq-leg eq-other'><b>LIC.</b> Licença</span>"
        "<span class='eq-leg eq-other'><b>SUSP.</b> Suspensão</span>"
        "<span class='eq-leg eq-other'><b>ATEST./FÉRIAS</b> Atestado, férias ou afastamento</span>"
        "</div>",
        unsafe_allow_html=True,
    )
    render_rodape_atualizacao("equipe", carregar_equipe, _FONTE)

if is_admin:
    if mensagem := st.session_state.pop("equipe_edicao_sucesso", None):
        st.success(mensagem)
    if aviso := st.session_state.pop("equipe_edicao_aviso", None):
        st.warning(aviso)

    selecao = st.session_state.get("equipe_celula_edicao")
    if selecao:
        mes_edicao, re_edicao, login_edicao, dia_edicao = selecao
        registro_edicao = next(
            (
                registro
                for registro in dados["records"]
                if registro["re"] == re_edicao and registro["login"] == login_edicao
            ),
            None,
        )
        if mes_edicao != mes_selecionado or registro_edicao is None or dia_edicao not in datas:
            st.session_state["equipe_celula_edicao"] = None
        else:
            try:
                from components.editor_escala import render_dialogo_marcacao
            except ImportError:
                logger.exception("Não foi possível carregar o editor da escala dos técnicos")
                st.error(
                    "Não foi possível carregar o editor. Atualize os arquivos do portal e "
                    "reinicie o Streamlit."
                )
            else:
                render_dialogo_marcacao(mes_edicao, registro_edicao, dia_edicao)

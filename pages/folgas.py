"""Página de consulta da escala de folgas do time."""

from __future__ import annotations

import html
import textwrap
from datetime import date, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from utils._folgas import CODIGOS, FOLGAS, MESES_ESCALA, carregar_escala, normalizar

st.set_page_config(
    page_title="Nova Escala 5x2 | TOTALE",
    page_icon="🗓️",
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
      .folgas-period {
        display:flex; justify-content:space-between; align-items:center; gap:16px; flex-wrap:wrap;
        margin:0 0 24px; padding:16px 19px; border:1px solid #DCE5ED; border-radius:14px;
        background:linear-gradient(115deg,#FFFFFF 0%,#F2F7FC 100%); box-shadow:0 7px 20px rgba(15,43,71,.045);
      }
      .folgas-period-label { color:#64748B; font-size:11px; font-weight:800; letter-spacing:.09em; text-transform:uppercase; }
      .folgas-period-date { color:#012869; font-size:20px; font-weight:850; margin-top:3px; font-variant-numeric:tabular-nums; }
      .folgas-period-meta { display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
      .folgas-pill { display:inline-flex; align-items:center; gap:6px; padding:7px 11px; border-radius:999px;
        border:1px solid #DCE5ED; background:#FFFFFF; color:#475569; font-size:12px; font-weight:700; }
      .folgas-pill strong { color:#012869; }
      .folgas-block-title { display:flex; align-items:center; gap:9px; margin:23px 0 13px; color:#012869;
        font-size:16px; font-weight:850; letter-spacing:-.01em; }
      .folgas-block-title:before { content:''; height:20px; width:4px; border-radius:6px; background:#F37C04; }
      .folgas-calendar-head { display:flex; justify-content:space-between; align-items:center; gap:12px; margin:26px 0 14px; }
      .folgas-month-title { color:#012869; font-size:25px; font-weight:900; letter-spacing:-.025em; }
      .folgas-month-caption { color:#64748B; font-size:14px; margin-top:4px; }
      .folgas-calendar { display:grid; grid-template-columns:repeat(7,minmax(0,1fr)); gap:9px; }
      .folgas-weekday { padding:4px 2px 8px; color:#51657B; text-align:center; font-size:13px; font-weight:900; letter-spacing:.07em; text-transform:uppercase; }
      .folgas-day { min-height:126px; padding:13px 12px; border:1px solid #E2E8F0; border-radius:14px; background:#FFFFFF; }
      .folgas-day.blank { min-height:1px; padding:0; border:0; background:transparent; }
      .folgas-day-month { color:#64748B; font-size:10px; font-weight:900; letter-spacing:.08em; text-transform:uppercase; }
      .folgas-day.muted { background:#F8FAFC; border-color:#EEF2F6; }
      .folgas-day.muted .folgas-day-num { color:#A7B3C1; }
      .folgas-day.muted .folgas-day-label { color:#B0BAC6; }
      .folgas-day.today { outline:2px solid #F37C04; outline-offset:1px; }
      .folgas-day.work { background:linear-gradient(145deg,#E5E7EB,#F8FAFC); border-color:#BFC7D1; }
      .folgas-day.off { background:linear-gradient(145deg,#11613D,#16804F); border-color:#0D5635; }
      .folgas-day.comp { background:linear-gradient(145deg,#FFF0D9,#FFE2B8); border-color:#F2C781; }
      .folgas-day.holiday { background:linear-gradient(145deg,#DCFCE7,#BBF7D0); border-color:#86EFAC; }
      .folgas-day.plantao { background:linear-gradient(145deg,#FEF3C7,#FDE68A); border-color:#FBBF24; }
      .folgas-day.other { background:linear-gradient(145deg,#EDE9FE,#F5F3FF); border-color:#C4B5FD; }
      .folgas-day-num { color:#012869; font-size:27px; line-height:1; font-weight:900; font-variant-numeric:tabular-nums; }
      .folgas-day-code { display:inline-block; margin-top:11px; padding:4px 9px; border-radius:7px;
        background:#D1D9E2; color:#334155; font-size:13px; font-weight:950; }
      .folgas-day.work .folgas-day-code { background:#CBD5E1; color:#334155; }
      .folgas-day.off .folgas-day-num, .folgas-day.off .folgas-day-label { color:#FFFFFF; }
      .folgas-day.off .folgas-day-month { color:#D1FAE5; }
      .folgas-day.off .folgas-day-code { background:#D1FAE5; color:#0D5635; }
      .folgas-day.comp .folgas-day-code { background:#FFE0AD; color:#854D0E; }
      .folgas-day.holiday .folgas-day-code { background:#BBF7D0; color:#166534; }
      .folgas-day.plantao .folgas-day-num, .folgas-day.plantao .folgas-day-label { color:#78350F; }
      .folgas-day.plantao .folgas-day-code { background:#FDE68A; color:#78350F; }
      .folgas-day.other .folgas-day-code { background:#DDD6FE; color:#5B21B6; }
      .folgas-day-label { margin-top:7px; color:#40566F; font-size:12px; line-height:1.3; font-weight:650; }
      .folgas-day.holiday .folgas-day-num, .folgas-day.holiday .folgas-day-label { color:#14532D; }
      .folgas-day.work .folgas-day-num, .folgas-day.work .folgas-day-label { color:#475569; }
      .folgas-legend { display:flex; flex-wrap:wrap; gap:8px; margin:13px 0 3px; }
      .folgas-legend span { padding:7px 11px; border:1px solid #E2E8F0; border-radius:9px;
        background:#FFFFFF; color:#475569; font-size:12px; font-weight:650; }
      .folgas-legend b { color:#012869; margin-right:4px; }
      .folgas-legend .legend-t { background:#E5E7EB; border-color:#BFC7D1; color:#334155; }
      .folgas-legend .legend-f { background:#11613D; border-color:#0D5635; color:#FFFFFF; }
      .folgas-legend .legend-f b { color:#FFFFFF; }
      .folgas-legend .legend-ff { background:#DCFCE7; border-color:#86EFAC; color:#14532D; }
      .folgas-legend .legend-ff b { color:#14532D; }
      .folgas-legend .legend-plantao { background:#FEF3C7; border-color:#FBBF24; color:#78350F; }
      .folgas-legend .legend-plantao b { color:#78350F; }
      @media(max-width:700px) {
        .folgas-period { padding:14px; }
        .folgas-period-date { font-size:17px; }
        .folgas-calendar { gap:4px; }
        .folgas-day { min-height:90px; padding:8px 5px; border-radius:10px; }
        .folgas-day-month { font-size:8px; }
        .folgas-day-num { font-size:21px; }
        .folgas-day-code { margin-top:8px; padding:3px 6px; font-size:11px; }
        .folgas-day-label { overflow:hidden; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; font-size:9px; }
      }
    </style>
        """
    ).strip(),
    unsafe_allow_html=True,
)

render_hero_totale_1(
    titulo="Nova Escala 5x2",
    subtitulo="Consulte seus dias de descanso e acompanhe a escala do período.",
    icone="calendar_month",
    badge="Escala atualizada a partir da planilha operacional",
)
mes_selecionado = st.selectbox("Mês da escala", list(MESES_ESCALA), key="mes_escala")
nome_aba, ano_selecionado, numero_mes_selecionado = MESES_ESCALA[mes_selecionado]
with st.spinner("Carregando a escala de folgas…"):
    escala = carregar_escala(nome_aba=nome_aba)

if not escala:
    st.error("Não foi possível acessar a planilha da escala neste momento.")
    st.info(
        "Confira se a planilha está disponível para exportação ou compartilhada com a "
        "service account configurada no portal. Depois, tente novamente."
    )
    if st.button("Tentar novamente", type="primary"):
        carregar_escala.clear()
        st.rerun()
    st.stop()

records = escala["records"]
datas = escala["dates"]
datas_mes = [
    data
    for data in datas
    if (data.year, data.month) == (ano_selecionado, numero_mes_selecionado)
]
if not datas_mes:
    st.error(f"A aba selecionada não contém datas de {mes_selecionado}.")
    st.stop()

data_inicio_calendario = datas_mes[0]
data_fim_calendario = datas_mes[-1]
datas_calendario = [
    data_inicio_calendario + timedelta(days=offset)
    for offset in range((data_fim_calendario - data_inicio_calendario).days + 1)
]
periodo = f"{datas[0].strftime('%d/%m/%Y')} a {datas[-1].strftime('%d/%m/%Y')}"
hoje = pd.Timestamp.now(tz=ZoneInfo("America/Sao_Paulo")).date()


def status_label(code: str) -> str:
    return CODIGOS.get(code.upper(), code or "Sem informação")


def fmt_date(value: date) -> str:
    dias = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
    meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
    return f"{dias[value.weekday()]}, {value.day} de {meses[value.month - 1]}"


def schedule_frame(record: dict) -> pd.DataFrame:
    linhas = []
    for work_date in sorted(record["dias"]):
        code = record["dias"][work_date]
        linhas.append({
            "Data": work_date,
            "Dia": fmt_date(work_date).title(),
            "Escala": code,
            "Descrição": status_label(code),
            "Situação": "Folga" if code in FOLGAS else ("Trabalho" if code == "T" else "Outro"),
        })
    return pd.DataFrame(linhas)


def render_calendar(record: dict, display_dates: list[date]) -> None:
    """Renderiza o intervalo selecionado em uma grade semanal (segunda–domingo)."""
    dias_semana = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
    meses_curto = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"]
    html_parts = ["<div class='folgas-calendar'>"]
    html_parts.extend(f"<div class='folgas-weekday'>{dia}</div>" for dia in dias_semana)

    if display_dates:
        html_parts.extend("<div class='folgas-day blank'></div>" for _ in range(display_dates[0].weekday()))
    mes_anterior = None
    for work_date in display_dates:
        code_value = record["dias"].get(work_date)
        code = str(code_value or "").upper()
        css_class = {
            "T": "work", "F": "off", "FC": "comp", "FF": "holiday",
            "PD": "plantao", "PF": "plantao",
        }.get(code, "muted" if not code else "other")
        if work_date == hoje:
            css_class += " today"
        label = html.escape(status_label(code)) if code else "Sem escala"
        badge = f"<span class='folgas-day-code'>{html.escape(code)}</span>" if code else ""
        month_marker = ""
        if work_date.month != mes_anterior:
            month_marker = f"<div class='folgas-day-month'>{meses_curto[work_date.month - 1]} {work_date.year}</div>"
        html_parts.append(
            f"<div class='folgas-day {css_class}' title='{html.escape(fmt_date(work_date))} · {label}'>"
            f"{month_marker}<div class='folgas-day-num'>{work_date.day:02d}</div>{badge}"
            f"<div class='folgas-day-label'>{label}</div></div>"
        )
        mes_anterior = work_date.month
    while (len(html_parts) - 1) % 7:
        html_parts.append("<div class='folgas-day blank'></div>")
    html_parts.append("</div>")
    st.markdown("".join(html_parts), unsafe_allow_html=True)


if is_admin:
    modo = st.radio(
        "Visualização",
        ["Minha escala", "Equipe inteira"],
        horizontal=True,
        help="A visão da equipe é restrita a perfis administrativos.",
    )
else:
    modo = "Minha escala"

if modo == "Equipe inteira":
    from utils._folgas_dashboard import render_admin_dashboard

    render_admin_dashboard(records, datas_calendario)
    render_rodape_atualizacao(
        "escala",
        carregar_escala,
        "Fonte: escala compartilhada no Google Drive. Em caso de divergência, "
        "confirme com a liderança.",
    )
    st.stop()

# Usuários comuns recebem exclusivamente o registro vinculado ao login da sessão.
registro_pessoal = next((r for r in records if login_logado and r["login"].upper() == login_logado), None)
if registro_pessoal is None and nome_logado:
    nome_norm = normalizar(nome_logado)
    registro_pessoal = next((r for r in records if normalizar(r["nome"]) == nome_norm), None)

if registro_pessoal is None:
    st.warning("Não localizei sua escala pelo login ou nome do seu perfil.")
    st.caption("Peça à liderança para conferir o login cadastrado na planilha ou a atualização do arquivo.")
    st.stop()

agenda = schedule_frame(registro_pessoal)
agenda = agenda[agenda["Data"].isin(datas_calendario)].copy()
folgas = agenda[agenda["Escala"].isin(FOLGAS)].copy()
proximas = folgas[folgas["Data"] >= hoje].copy()
domingos = int(folgas[folgas["Data"].map(lambda d: d.weekday() == 6)].shape[0])

render_section_header(
    "🗓️",
    f"Olá, {registro_pessoal['nome'].split()[0].title()}",
    badge=f"Login {registro_pessoal['login']}",
)
k1, k2, k3 = st.columns(3)
render_kpi(k1, "Folgas no período", str(len(folgas)), "F · FC · FF", tema="azul", colorida=True)
render_kpi(k2, "Próximas folgas", str(len(proximas)), "A partir de hoje", tema="verde", colorida=True)
render_kpi(k3, "Domingos de folga", str(domingos), "No período da escala", tema="laranja", colorida=True)

meses_nomes = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]

st.markdown(
    "<div class='folgas-block-title'>Calendário da escala</div>",
    unsafe_allow_html=True,
)
rotulo_inicio_dia = "1º" if data_inicio_calendario.day == 1 else str(data_inicio_calendario.day)
rotulo_fim_dia = "1º" if data_fim_calendario.day == 1 else str(data_fim_calendario.day)
rotulo_inicio = (
    f"{rotulo_inicio_dia} de {meses_nomes[data_inicio_calendario.month - 1]} "
    f"de {data_inicio_calendario.year}"
)
rotulo_fim = (
    f"{rotulo_fim_dia} de {meses_nomes[data_fim_calendario.month - 1]} "
    f"de {data_fim_calendario.year}"
)
st.markdown(
    f"<div class='folgas-calendar-head'><div><div class='folgas-month-title'>"
    f"{html.escape(rotulo_inicio)} a {html.escape(rotulo_fim)}</div>"
    f"<div class='folgas-month-caption'>{len(datas_calendario)} dias de escala · semana de segunda a domingo</div></div></div>",
    unsafe_allow_html=True,
)
render_calendar(registro_pessoal, datas_calendario)
st.markdown(
    "<div class='folgas-legend'><span class='legend-t'><b>T</b> Trabalho</span>"
    "<span class='legend-f'><b>F</b> Folga</span>"
    "<span><b>FC</b> Folga compensatória</span>"
    "<span class='legend-ff'><b>FF</b> Feriado/descanso</span>"
    "<span class='legend-plantao'><b>PD/PF</b> Plantão</span>"
    "<span><b>Outros</b> Atestado, férias ou afastamento</span></div>",
    unsafe_allow_html=True,
)

render_rodape_atualizacao(
    "escala",
    carregar_escala,
    "Fonte: escala compartilhada no Google Drive. Em caso de divergência, "
    "confirme com a liderança.",
)

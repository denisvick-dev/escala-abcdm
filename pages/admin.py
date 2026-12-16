"""pages/admin.py — Painel administrativo do Portal TOTALE.

Área restrita a perfis administrativos com três blocos:

* **Redefinir senha** de qualquer conta do cadastro (sempre bcrypt);
* **Visão administrativa** — concede/retira a coluna ``User Admin``;
* **Cadastro** completo em tabela, com filtro por nome — os valores de
  senha nunca aparecem, apenas o tipo (bcrypt / texto puro).
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from utils._texto import normalizar

st.set_page_config(
    page_title="Admin | TOTALE",
    page_icon="🛡️",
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

render_hero_totale_1(
    titulo="Painel Admin",
    subtitulo="Redefinição de senha, perfis administrativos e cadastro.",
    icone="admin_panel_settings",
    badge="Acesso restrito · administradores",
)

if not is_admin:
    st.warning("Esta página é exclusiva do perfil Admin.")
    st.caption(
        "Sua sessão não tem perfil administrativo. Peça à liderança para liberar o "
        "acesso ou use o menu para voltar à Nova Escala 5x2."
    )
    st.stop()

try:
    from utils._logins import definir_user_admin, redefinir_senha, resumo_cadastro
    from utils._planilhas import PlanilhaError
except Exception:
    st.error("Recurso indisponível: os módulos do portal não carregaram.")
    st.stop()

with st.spinner("Lendo o cadastro de logins…"):
    try:
        cadastro = resumo_cadastro()
    except PlanilhaError:
        cadastro = None

if cadastro is None:
    st.error(
        "Não consegui ler a planilha de logins agora. Tente novamente em instantes."
    )
    st.stop()

# Mensagem de sucesso gravada antes do st.rerun() (o rerun limpa a tela).
flash = st.session_state.pop("admin_flash", None)
if flash:
    st.success(flash)


def _rotulo(registro: dict) -> str:
    """Rótulo único da conta na lista (nome · user · RE)."""
    return (
        f"{registro.get('tecnico') or '—'} · "
        f"{registro.get('user') or '—'} · "
        f"RE {registro.get('login') or '—'}"
    )


# ── 1. Redefinir senha ──────────────────────────────────────────────
render_section_header("🔑", "Redefinir senha", badge="grava hash bcrypt no cadastro")

vistos: set[tuple[str, str, str]] = set()
contas: list[dict] = []
for registro in cadastro:
    chave = (
        normalizar(registro.get("tecnico")),
        normalizar(registro.get("user")),
        normalizar(registro.get("login")),
    )
    if chave in vistos:
        continue
    vistos.add(chave)
    contas.append(registro)

if not contas:
    st.info("Nenhuma conta encontrada no cadastro de logins.")
    st.stop()

opcoes = [_rotulo(conta) for conta in contas]

with st.form("form_redefinir_senha"):
    escolha = st.selectbox("Usuário", opcoes)
    nova = st.text_input(
        "Nova senha",
        type="password",
        required=True,
        help="Mínimo de 6 caracteres.",
    )
    confirmar = st.text_input("Confirmar nova senha", type="password", required=True)
    enviado = st.form_submit_button("Redefinir senha", type="primary")

if enviado:
    alvo = contas[opcoes.index(escolha)]
    if nova != confirmar:
        st.error("A confirmação não confere com a nova senha.")
    elif len(nova) < 6:
        st.error("A nova senha precisa de ao menos 6 caracteres.")
    else:
        try:
            with st.spinner("Gravando a nova senha…"):
                atualizadas = redefinir_senha(
                    alvo.get("user"), alvo.get("login"), nova
                )
        except ValueError as exc:
            st.error(str(exc))
        except PlanilhaError:
            st.error(
                "Não consegui gravar na planilha de logins agora. "
                "Tente novamente em instantes."
            )
        else:
            st.session_state["admin_flash"] = (
                f"Senha redefinida para {atualizadas} registro(s) do cadastro."
            )
            st.rerun()

st.markdown("---")

# ── 2. Visão administrativa (User Admin) ────────────────────────────
render_section_header(
    "👑", "Visão administrativa", badge="coluna User Admin na planilha"
)

com_user_admin = [
    registro
    for registro in cadastro
    if normalizar(registro.get("user_admin")) in {"SIM", "NAO"}
]

if not com_user_admin:
    st.info("A planilha não tem registros com a coluna “User Admin”.")
else:
    opcoes_ua = [_rotulo(registro) for registro in com_user_admin]
    escolha_ua = st.selectbox("Colaborador", opcoes_ua, key="ua_colaborador")
    alvo_ua = com_user_admin[opcoes_ua.index(escolha_ua)]
    atual = "Sim" if normalizar(alvo_ua.get("user_admin")) == "SIM" else "Não"
    st.caption(
        f"Situação atual: **{atual}** · vale para todas as linhas da mesma pessoa."
    )
    rotulo_botao = (
        "Retirar visão Admin" if atual == "Sim" else "Conceder visão Admin"
    )
    if st.button(rotulo_botao, key="ua_alternar", type="primary"):
        try:
            with st.spinner("Atualizando o cadastro…"):
                alteradas = definir_user_admin(
                    alvo_ua.get("user"),
                    alvo_ua.get("login"),
                    atual != "Sim",
                )
        except ValueError as exc:
            st.error(str(exc))
        except PlanilhaError:
            st.error(
                "Não consegui gravar na planilha de logins agora. "
                "Tente novamente em instantes."
            )
        else:
            st.session_state["admin_flash"] = (
                f"{rotulo_botao}: {alteradas} registro(s) atualizado(s)."
            )
            st.rerun()

st.markdown("---")

# ── 3. Cadastro completo (sem valores de senha) ──────────────────────
render_section_header(
    "📒", "Cadastro de logins", badge=f"{len(cadastro)} registro(s) · sem senhas"
)

filtro = st.text_input(
    "Filtrar cadastro",
    key="filtro_cadastro",
    placeholder="Nome, RE ou user…",
)
linhas = cadastro
if filtro:
    alvo_filtro = normalizar(filtro)
    linhas = [
        registro
        for registro in cadastro
        if alvo_filtro in normalizar(registro.get("tecnico"))
        or alvo_filtro in normalizar(registro.get("login"))
        or alvo_filtro in normalizar(registro.get("user"))
    ]

tabela = pd.DataFrame(
    [
        {
            "Técnico": registro.get("tecnico") or "—",
            "Login/RE": registro.get("login") or "—",
            "User": registro.get("user") or "—",
            "Perfil": registro.get("perfil") or "—",
            "User Admin": registro.get("user_admin") or "—",
            "Senha": registro.get("senha_tipo") or "—",
            "Aba": registro.get("aba") or "—",
        }
        for registro in linhas
    ]
)
st.dataframe(tabela, width="stretch", hide_index=True)
st.caption(
    f"Mostrando {len(tabela)} de {len(cadastro)} registro(s). A coluna “Senha” "
    "indica apenas o tipo (bcrypt / texto puro) — os valores nunca são exibidos."
)

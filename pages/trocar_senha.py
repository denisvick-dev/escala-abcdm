"""pages/trocar_senha.py — Troca de senha do Portal TOTALE.

O usuário informa a senha atual e uma nova; a alteração é gravada em
**todas** as linhas do seu cadastro na planilha de logins, sempre como
hash bcrypt (o login já valida hashes).
"""

from __future__ import annotations

import time

import streamlit as st

st.set_page_config(
    page_title="Trocar Senha | TOTALE",
    page_icon="🔑",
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
is_admin = bool(st.session_state.get("is_admin", False))

from components.componentes import (
    aplicar_estilo,
    aplicar_tema_claro,
    injetar_css_menu_nomes,
    render_hero_totale_1,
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

TENTATIVAS_MAX = 5
BLOQUEIO_SEGUNDOS = 60

render_hero_totale_1(
    titulo="Trocar Senha",
    subtitulo="Atualize a senha da sua conta no portal.",
    icone="lock",
    badge="🔐 Segurança · sua conta",
)

conta = user_logado or login_logado or (nome_logado or "sua conta")
st.caption(
    f"Conta: **{conta}** · a nova senha vale para o acesso ao portal "
    "e é salva como hash na planilha (não dá para ler por lá)."
)


def _segundos_de_bloqueio() -> int:
    ate = float(st.session_state.get("senha_bloqueio_ate", 0) or 0)
    return max(0, int(round(ate - time.time())))


with st.form("form_trocar_senha", clear_on_submit=False):
    senha_atual = st.text_input(
        "Senha atual",
        type="password",
        autocomplete="current-password",
        required=True,
    )
    senha_nova = st.text_input(
        "Nova senha",
        type="password",
        autocomplete="new-password",
        required=True,
        help="Mínimo de 6 caracteres.",
    )
    senha_confirmar = st.text_input(
        "Confirmar nova senha",
        type="password",
        autocomplete="new-password",
        required=True,
    )
    enviado = st.form_submit_button("Alterar senha", type="primary", width="stretch")
    st.caption("Esqueceu a senha atual? Peça a redefinição à sua liderança.")

if enviado:
    bloqueio = _segundos_de_bloqueio()
    if bloqueio > 0:
        st.error(
            f"⏳ Muitas tentativas. Tente novamente em {bloqueio} segundos."
        )
    elif senha_nova != senha_confirmar:
        st.error("A confirmação não confere com a nova senha.")
    else:
        try:
            from utils._logins import SenhaAtualIncorreta, trocar_senha
            from utils._planilhas import PlanilhaError
        except Exception:
            st.error("Recurso indisponível: os módulos do portal não carregaram.")
        else:
            try:
                with st.spinner("Atualizando sua senha..."):
                    atualizadas = trocar_senha(
                        user_logado, login_logado, senha_atual, senha_nova
                    )
            except SenhaAtualIncorreta:
                tentativas = (
                    int(st.session_state.get("senha_tentativas", 0)) + 1
                )
                restantes = TENTATIVAS_MAX - tentativas
                if restantes <= 0:
                    st.session_state["senha_tentativas"] = 0
                    st.session_state["senha_bloqueio_ate"] = (
                        time.time() + BLOQUEIO_SEGUNDOS
                    )
                    st.error(
                        f"🔒 Muitas tentativas. Acesso à troca bloqueado por "
                        f"{BLOQUEIO_SEGUNDOS} segundos."
                    )
                else:
                    st.session_state["senha_tentativas"] = tentativas
                    st.error(
                        f"Senha atual incorreta. Tentativas restantes: {restantes}."
                    )
            except PlanilhaError:
                st.error(
                    "Não consegui acessar a planilha de logins agora. "
                    "Tente novamente em instantes."
                )
            except ValueError as exc:
                st.error(str(exc))
            else:
                st.session_state.pop("senha_tentativas", None)
                st.session_state.pop("senha_bloqueio_ate", None)
                st.success(
                    f"Senha alterada com sucesso em {atualizadas} registro(s) "
                    "do cadastro. Use a nova senha no próximo acesso."
                )

st.markdown("---")
st.caption(
    "Fonte: planilha de logins do portal · em caso de dúvida, fale com a liderança."
)

"""streamlit_app.py — Página de login do Portal TOTALE.

Valida as credenciais informadas contra o cadastro de logins da
planilha (aba ``LOGINS_OPERAÇÃO`` + primeira aba) — aceitando **User**
ou **Login/RE** — e, em caso de sucesso, grava a sessão
(``authenticated`` / ``user_info`` / ``is_admin``) e direciona o usuário
para a página inicial do portal: Nova Escala 5x2 (``pages/folgas.py``).
"""

from __future__ import annotations

import logging
import textwrap

import streamlit as st

logger = logging.getLogger(__name__)

try:
    from utils import _logins
except Exception:  # pragma: no cover
    logger.exception("Módulo de logins indisponível; login será bloqueado.")
    _logins = None

st.set_page_config(
    page_title="Entrar | TOTALE",
    page_icon="🔑",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# Sessão já autenticada → segue direto para a página inicial (Nova Escala).
if st.session_state.get("authenticated", False):
    st.switch_page("pages/folgas.py")

# Identidade visual do portal. A página de login é o ponto de entrada e
# precisa abrir mesmo que o módulo de componentes esteja indisponível.
try:
    from components.componentes import aplicar_estilo, aplicar_tema_claro

    aplicar_estilo()
    aplicar_tema_claro()
except Exception:  # pragma: no cover
    logger.exception("Estilo corporativo indisponível; seguindo com o CSS do login.")

st.markdown(
    textwrap.dedent(
        """
    <style>
      /* Tela de login sem menu lateral */
      section[data-testid="stSidebar"] { display: none; }
      .main .block-container { padding-top: 2.4rem; padding-bottom: 1.6rem; max-width: 640px; }

      .login-hero {
        background: linear-gradient(122deg, #0B263D 0%, #154C6A 58%, #1E5777 100%);
        border: 1px solid #1E5777; border-left: 6px solid #F37C04;
        border-radius: 18px; padding: 30px 30px 28px; margin-bottom: 2px;
        box-shadow: 0 16px 34px rgba(1, 40, 105, .22);
        font-family: 'IBM Plex Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
      }
      .login-hero-top { display: flex; align-items: center; gap: 14px; }
      .login-mark {
        width: 52px; height: 52px; flex: 0 0 52px; border-radius: 14px;
        background: #F37C04; display: grid; place-items: center;
        font-size: 26px; box-shadow: 0 8px 18px rgba(243, 124, 4, .35);
      }
      .login-brand {
        color: #FFD7A6; font-size: 11px; font-weight: 900;
        letter-spacing: .2em; text-transform: uppercase;
      }
      .login-title {
        color: #FFFFFF; font-size: 30px; font-weight: 900; line-height: 1.15;
        margin: 16px 0 6px; letter-spacing: -.02em;
      }
      .login-sub { color: #E2EDF5; font-size: 15px; font-weight: 500; margin: 0; }
      .login-badge {
        display: inline-flex; align-items: center; gap: 6px; margin-top: 16px;
        padding: 6px 13px; border-radius: 999px;
        background: rgba(255, 255, 255, .12); border: 1px solid rgba(255, 255, 255, .3);
        color: #FFFFFF; font-size: 12px; font-weight: 700; letter-spacing: .05em;
      }

      /* Cartão do formulário */
      div[data-testid="stForm"] {
        border: 1px solid #DCE5ED !important; background: #FFFFFF !important;
        border-radius: 16px !important; padding: 28px 28px 22px !important;
        box-shadow: 0 10px 26px rgba(15, 43, 71, .07); margin-top: 16px;
      }
      div[data-testid="stForm"] label {
        font-size: 12px !important; font-weight: 800 !important;
        letter-spacing: .1em; text-transform: uppercase; color: #3E5566 !important;
      }
      div[data-testid="stForm"] input {
        border-radius: 10px !important; font-weight: 600; font-size: 15px !important;
      }
      .stFormSubmitButton button {
        background: linear-gradient(135deg, #F37C04 0%, #F97316 100%) !important;
        border: none !important; color: #FFFFFF !important;
        font-weight: 900 !important; letter-spacing: .06em; font-size: 15px !important;
        border-radius: 10px !important; height: 48px !important;
        box-shadow: 0 8px 18px rgba(243, 124, 4, .28) !important;
      }
      .stFormSubmitButton button:hover {
        filter: brightness(1.06); border: none !important; color: #FFFFFF !important;
      }
      .stFormCaption, div[data-testid="stForm"] p {
        font-size: 13px !important; color: #6B7C89 !important;
      }

      .login-foot {
        text-align: center; color: #6B7C89; font-size: 11px; font-weight: 700;
        letter-spacing: .16em; text-transform: uppercase; margin-top: 26px;
        font-family: 'IBM Plex Sans', sans-serif;
      }
      .login-foot b { color: #F37C04; }
    </style>
    """
    ).strip(),
    unsafe_allow_html=True,
)

st.markdown(
    textwrap.dedent(
        """
    <div class="login-hero">
      <div class="login-hero-top">
        <div class="login-mark">⚡</div>
        <div class="login-brand">TOTALE · Portal da Operação</div>
      </div>
      <div class="login-title">Escala Operação ABCDM</div>
      <p class="login-sub">
        Entre para consultar sua escala de folgas e as folgas da equipe, além de registrar solicitações de troca de folga e ausências.
      </p>
      <span class="login-badge">🔒 Acesso restrito aos colaboradores</span>
    </div>
    """
    ).strip(),
    unsafe_allow_html=True,
)


def _tentar_entrar(usuario: str, senha: str) -> bool:
    """Valida credenciais e monta a sessão.

    Retorna ``True`` quando o usuário autenticou (o chamador deve
    redirecionar para a página inicial) e ``False`` caso contrário — os
    motivos são exibidos na própria tela. O controle de tentativas é
    feito no servidor (``utils._logins``), por identificador, de modo
    que limpar o navegador não zera a contagem.
    """
    if not usuario.strip() or not senha.strip():
        st.error("Informe usuário e senha para entrar.")
        return False

    if _logins is None:
        st.error("Autenticação indisponível: os módulos do portal não carregaram.")
        return False

    try:
        from utils._planilhas import PlanilhaError
    except Exception:
        logger.exception("Módulo de planilhas do portal indisponível")
        st.error("Autenticação indisponível: os módulos do portal não carregaram.")
        return False

    try:
        with st.spinner("Verificando credenciais…"):
            user_info = _logins.autenticar(usuario, senha)
    except PlanilhaError:
        logger.exception("Fonte de logins indisponível")
        st.error(
            "Não consegui consultar a planilha de logins agora. "
            "Tente novamente em instantes."
        )
        return False
    except Exception:
        logger.exception("Falha inesperada na autenticação")
        st.error("Falha ao verificar as credenciais. Tente novamente.")
        return False

    if user_info is None:
        # Contagem no servidor, por identificador — sobrevive a nova
        # sessão/navegador e não depende do estado do cliente.
        resultado = _logins.registrar_falha(usuario)
        if resultado["bloqueado"]:
            st.error(
                f"🔒 Acesso bloqueado temporariamente após "
                f"{_logins.TENTATIVAS_MAX} tentativas. Tente novamente em "
                f"{_logins.BLOQUEIO_SEGUNDOS} segundos."
            )
        else:
            st.error(
                "Usuário ou senha inválidos. "
                f"Tentativas restantes: {resultado['restantes']}."
            )
        return False

    # Credenciais ok → libera o contador e, de forma best-effort, migra
    # a senha antiga gravada em texto puro para hash bcrypt (uma falha
    # de gravação nunca bloqueia o login).
    _logins.liberar(usuario)
    _logins.migrar_senha_para_hash(usuario, usuario, senha)

    # Monta a sessão esperada pelas páginas do portal.
    st.session_state["authenticated"] = True
    st.session_state["user_info"] = user_info
    st.session_state["is_admin"] = _logins.perfil_e_admin(user_info.get("perfil"))
    st.session_state["tecnico"] = user_info.get("tecnico", "")
    st.session_state["login_code"] = user_info.get("login", "")
    st.session_state["user_code"] = user_info.get("user", "")
    # Limpa chaves legadas do antigo bloqueio que vivia na sessão.
    st.session_state.pop("login_tentativas", None)
    st.session_state.pop("login_bloqueio_ate", None)
    return True


with st.form("form_login", clear_on_submit=False):
    usuario = st.text_input(
        "Usuário",
        placeholder="seu User ou Login/RE (ex.: 7959)",
        max_chars=64,
        autocomplete="username",
        required=True,
    )
    senha = st.text_input(
        "Senha",
        type="password",
        max_chars=64,
        autocomplete="current-password",
        required=True,
    )
    submetido = st.form_submit_button(
        "Entrar", type="primary", width="stretch"
    )
    st.caption("Esqueceu a senha? Peça a redefinição à sua liderança.")

if submetido:
    bloqueio = _logins.bloqueio_restante(usuario or "") if _logins else 0
    if bloqueio > 0:
        st.error(
            f"⏳ Muitas tentativas de acesso. Tente novamente em {bloqueio} segundos."
        )
    elif _tentar_entrar(usuario or "", senha or ""):
        st.switch_page("pages/folgas.py")

st.markdown(
    '<div class="login-foot">POWERED BY <b>TOTALE</b></div>',
    unsafe_allow_html=True,
)

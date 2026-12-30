import sys
import unittest
from copy import deepcopy
from datetime import date, datetime, timedelta
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

from gspread.utils import a1_to_rowcol
from streamlit.testing.v1 import AppTest

from utils import _escala_equipe as escala
from utils import _folgas as folgas


_DEZEMBRO = "Dezembro 2026"
_JANEIRO = "Janeiro 2027"
_PAGINA_EQUIPE = Path(__file__).resolve().parents[1] / "pages" / "equipe.py"
_PAGINA_OPERACAO = Path(__file__).resolve().parents[1] / "pages" / "operacao.py"
_PAGINA_HOME = Path(__file__).resolve().parents[1] / "pages" / "home.py"


def _aba_simulada(valores):
    aba = Mock()
    aba.get_all_values.side_effect = lambda: deepcopy(valores)

    def gravar(*, range_name, values, raw):
        linha, coluna = a1_to_rowcol(range_name)
        alvo = valores[linha - 1]
        alvo.extend([""] * (coluna - len(alvo)))
        alvo[coluna - 1] = values[0][0]

    aba.update.side_effect = gravar
    return aba


class TestEdicaoEscalaEquipe(unittest.TestCase):
    def setUp(self):
        self.dezembro = [
            ["Escala de teste"],
            ["RE", "LOGIN", "Colaborador", "RE Monitor", "Monitor", "TER", "Notas", "QUA", "QUI", "SEX"],
            ["", "", "", "", "", "29/12", "", "30/12", "31/12", "01/01"],
            [],
            ["1001", "TESTE1", "Lia Exemplo", "2001", "Monitor Um", "T", "Manter nota", "F", "T", "F"],
            ["1002", "TESTE2", "Rui Exemplo", "2002", "Monitor Dois", "F", "", "T", "T", "T"],
            ["Totais"],
        ]
        self.janeiro = [
            ["RE", "LOGIN", "Colaborador", "Monitor", "SEX", "SÁB", "DOM"],
            ["", "", "", "", "01/01", "02/01", "03/01"],
            ["1001", "TESTE1", "Lia Exemplo", "Monitor Um", "F", "T"],
        ]
        self.abas = {
            _DEZEMBRO: _aba_simulada(self.dezembro),
            _JANEIRO: _aba_simulada(self.janeiro),
        }
        self.abrir = self.enterContext(
            patch.object(escala, "abrir_aba", side_effect=lambda _id, nome: self.abas[nome])
        )
        self.sessao = {"authenticated": True, "user_info": {"perfil": "ADMIN"}}
        escala.carregar_equipe.clear()
        self.addCleanup(escala.carregar_equipe.clear)

    def salvar(self, **mudancas):
        argumentos = {
            "mes_escala": _DEZEMBRO,
            "re_tecnico": "1001",
            "login": "TESTE1",
            "dia": date(2026, 12, 30),
            "codigo": "FC",
            "codigo_exibido": "F",
        }
        argumentos.update(mudancas)
        with patch.object(escala.st, "session_state", self.sessao):
            return escala.salvar_marcacao_tecnico(**argumentos)

    def test_so_edita_celula_do_tecnico_e_recarrega_consulta(self):
        dia = date(2026, 12, 30)
        antes = escala.carregar_equipe(nome_aba=_DEZEMBRO)
        self.assertEqual(antes["records"][0]["dias"][dia], "F")
        # A linha do técnico mudou depois da consulta e há uma coluna de notas entre dias.
        self.dezembro.insert(4, [])
        esperado = deepcopy(self.dezembro)
        esperado[5][7] = "FC"

        self.assertTrue(self.salvar())

        self.abas[_DEZEMBRO].update.assert_called_once_with(range_name="H6", values=[["FC"]], raw=True)
        self.assertEqual(self.dezembro, esperado)
        self.assertEqual(escala.carregar_equipe(nome_aba=_DEZEMBRO)["records"][0]["dias"][dia], "FC")
        self.abrir.assert_called_with(escala.SPREADSHEET_ID_EQUIPE, _DEZEMBRO)
        self.abas[_JANEIRO].update.assert_not_called()

    def test_grava_os_novos_codigos_na_planilha(self):
        for codigo in ("FT", "LIC.", "BH", "SUSP."):
            with self.subTest(codigo=codigo):
                self.dezembro[4][7] = "F"
                self.assertTrue(self.salvar(codigo=codigo))
                self.abas[_DEZEMBRO].update.assert_called_with(
                    range_name="H5", values=[[codigo]], raw=True
                )
                self.assertEqual(self.dezembro[4][7], codigo)

    def test_suspensao_sem_ponto_permanece_legivel(self):
        self.dezembro[4][7] = "SUSP"
        dia = date(2026, 12, 30)
        dados = escala.carregar_equipe(nome_aba=_DEZEMBRO)
        codigo = dados["records"][0]["dias"][dia]
        self.assertEqual(codigo, "SUSP")
        self.assertEqual(escala.CODIGOS[codigo], "Suspensão")
        self.assertIn(codigo, escala.AFASTAMENTOS)
        self.assertTrue(self.salvar(codigo="SUSP.", codigo_exibido=codigo))
        self.assertEqual(self.dezembro[4][7], "SUSP.")

    def test_edita_marcacao_vazia_na_aba_de_janeiro(self):
        dia = date(2027, 1, 3)
        self.assertTrue(self.salvar(mes_escala=_JANEIRO, dia=dia, codigo="FÉRIAS", codigo_exibido=""))
        self.abas[_JANEIRO].update.assert_called_once_with(range_name="G3", values=[["FÉRIAS"]], raw=True)
        self.abas[_DEZEMBRO].update.assert_not_called()
        registro = escala.carregar_equipe(nome_aba=_JANEIRO)["records"][0]
        self.assertEqual(registro["dias"][dia], "FÉRIAS")
        self.assertEqual(registro["re_monitor"], "2001")

    def test_bloqueia_sessoes_sem_permissao_antes_de_acessar_planilha(self):
        for sessao in (
            {"authenticated": True, "user_info": {"perfil": "IQ"}},
            {"authenticated": True, "user_info": {"perfil": "MONITOR"}},
            {"authenticated": True, "user_info": {"perfil": "TÉCNICO"}},
            {"authenticated": False, "is_admin": True},
        ):
            with self.subTest(sessao=sessao):
                self.sessao = sessao
                with self.assertRaises(PermissionError):
                    self.salvar()
        self.abrir.assert_not_called()

    def test_rejeita_aba_data_ou_codigo_invalidos(self):
        for mudancas in (
            {"mes_escala": "Outra aba"},
            # A aba de dezembro traz 01/01 no fim do ciclo, mas janeiro tem aba própria.
            {"dia": date(2027, 1, 1)},
            {"codigo": "INVALIDO"},
        ):
            with self.subTest(mudancas=mudancas), self.assertRaises(ValueError):
                self.salvar(**mudancas)
        self.abrir.assert_not_called()

    def test_rejeita_data_ou_tecnico_ausente_ou_ambiguo(self):
        with self.assertRaises(ValueError):
            self.salvar(dia=date(2026, 12, 20))
        with self.assertRaises(ValueError):
            self.salvar(re_tecnico="9999")
        self.dezembro[2][8] = "30/12"
        with self.assertRaises(ValueError):
            self.salvar()
        self.dezembro[2][8] = "31/12"
        self.dezembro.append(self.dezembro[4][:])
        with self.assertRaises(ValueError):
            self.salvar()
        self.abas[_DEZEMBRO].update.assert_not_called()

    def test_nao_sobrescreve_marcacao_alterada_desde_a_consulta(self):
        self.dezembro[4][7] = "T"
        with self.assertRaises(escala.MarcacaoDesatualizada):
            self.salvar()
        self.abas[_DEZEMBRO].update.assert_not_called()

    def test_nao_grava_ao_manter_o_mesmo_codigo(self):
        self.assertFalse(self.salvar(codigo="F"))
        self.abas[_DEZEMBRO].update.assert_not_called()

    def test_falha_de_escrita_nao_e_apresentada_como_sucesso(self):
        self.abas[_DEZEMBRO].update.side_effect = RuntimeError("Aba somente leitura")
        with self.assertLogs(escala.__name__, level="ERROR"):
            with self.assertRaisesRegex(escala.PlanilhaError, "permissão de edição"):
                self.salvar()
        self.assertEqual(self.dezembro[4][7], "F")

    def abrir_pagina(self, perfil, *, is_admin=False):
        app = AppTest.from_file(_PAGINA_EQUIPE)
        app.session_state["authenticated"] = True
        app.session_state["user_info"] = {"perfil": perfil, "login": "2001", "tecnico": "Monitor Um"}
        app.session_state["is_admin"] = is_admin
        return app.run()

    def test_admin_edita_na_aba_e_ve_a_nova_marcacao(self):
        app = self.abrir_pagina("ANALISTA", is_admin=True)
        self.assertFalse(app.exception)
        self.assertEqual([aba.label for aba in app.tabs], ["Consultar escala", "Editar escala"])
        app.session_state["abas_escala_equipe"] = "Editar escala"
        app.run()
        app.selectbox(key=f"equipe_edicao_tecnico_{_DEZEMBRO}").select_index(0)
        app.selectbox(key=f"equipe_edicao_dia_{_DEZEMBRO}").set_value(date(2026, 12, 30)).run()
        self.assertEqual(app.text[0].value, "Marcação atual: F · Folga")
        marcacao = next(campo for campo in app.selectbox if campo.label == "Nova marcação")
        for opcao in ("FT · Folga trabalhada", "LIC. · Licença", "BH · Banco de horas", "SUSP. · Suspensão"):
            self.assertIn(opcao, marcacao.options)
        self.assertNotIn("SUSP · Suspensão", marcacao.options)
        marcacao.set_value("FC")
        self.abas[_DEZEMBRO].update.assert_not_called()
        next(botao for botao in app.button if botao.label == "Salvar alteração").click().run()
        self.assertFalse(app.exception)
        self.assertIn("atualizada para FC", app.success[0].value)
        self.assertEqual(app.text[0].value, "Marcação atual: FC · Folga compensatória")
        self.assertEqual(self.dezembro[4][7], "FC")

    def test_admin_edita_marcacao_clicando_na_celula(self):
        app = self.abrir_pagina("ADMIN", is_admin=True)
        self.assertFalse(app.exception)

        celula = next(
            botao for botao in app.button if botao.key == "eq-cell-off-0-20261230"
        )
        celula.click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.text[0].value, "Marcação atual: F · Folga")

        marcacao = next(campo for campo in app.selectbox if campo.label == "Nova marcação")
        marcacao.set_value("FC")
        next(botao for botao in app.button if botao.label == "Salvar alteração").click().run()

        self.assertFalse(app.exception)
        self.assertIn("atualizada para FC", app.success[0].value)
        self.assertEqual(self.dezembro[4][7], "FC")

    def test_admin_cancela_edicao_da_celula_sem_gravar(self):
        app = AppTest.from_file(_PAGINA_EQUIPE)
        app.session_state["authenticated"] = True
        app.session_state["user_info"] = {
            "perfil": "ADMIN",
            "login": "2001",
            "tecnico": "Monitor Um",
        }
        app.session_state["is_admin"] = True
        app.run(timeout=10)
        celula = next(
            botao for botao in app.button if botao.key == "eq-cell-off-0-20261230"
        )
        celula.click().run(timeout=10)

        next(botao for botao in app.button if botao.label == "Cancelar").click().run(
            timeout=10
        )

        self.assertFalse(app.exception)
        self.assertIsNone(app.session_state.get("equipe_celula_edicao"))
        self.abas[_DEZEMBRO].update.assert_not_called()

    def test_falta_e_folga_trabalhada_usam_cores_diferentes(self):
        self.dezembro[4][7] = "FT"
        self.dezembro[4][8] = "FALTA"

        app = self.abrir_pagina("MONITOR")
        self.assertFalse(app.exception)
        conteudo = "\n".join(bloco.value for bloco in app.markdown)

        self.assertIn("eq-chip eq-ft", conteudo)
        self.assertIn("eq-chip eq-absence", conteudo)
        self.assertIn("color:#000000", conteudo)
        self.assertIn("color:#B91C1C", conteudo)

    def test_nome_longo_na_grade_editavel_nao_invade_a_coluna_re(self):
        nome = "ALEXANDRE VITURINO DOS SANTOS TORRES"
        self.dezembro[4][2] = nome

        app = self.abrir_pagina("ADMIN", is_admin=True)
        conteudo = "\n".join(bloco.value for bloco in app.markdown)

        self.assertIn("text-overflow:ellipsis", conteudo)
        self.assertIn(f'title="{nome}"', conteudo)

    def test_grade_editavel_destaca_o_dia_atual(self):
        app = self.abrir_pagina("ADMIN", is_admin=True)
        conteudo = "\n".join(bloco.value for bloco in app.markdown)

        self.assertIn("eq-edit-head eq-today", conteudo)
        self.assertIn("<span class='eq-today-label'>HOJE</span>", conteudo)

    def test_admin_edita_celula_sem_marcacao(self):
        app = self.abrir_pagina("ADMIN", is_admin=True)
        app.selectbox(key="mes_escala_equipe").set_value(_JANEIRO).run()
        self.assertFalse(app.exception)

        celula = next(
            botao for botao in app.button if botao.key == "eq-cell-empty-0-20270103"
        )
        celula.click().run()
        self.assertEqual(app.text[0].value, "Marcação atual: Sem marcação")

        marcacao = next(campo for campo in app.selectbox if campo.label == "Nova marcação")
        marcacao.set_value("FÉRIAS")
        next(botao for botao in app.button if botao.label == "Salvar alteração").click().run()

        self.assertFalse(app.exception)
        self.assertEqual(self.janeiro[2][6], "FÉRIAS")

    def test_consulta_disponivel_com_modulo_de_escala_antigo(self):
        # Simula o servidor mantendo carregada a versão anterior ao editor.
        modulo_antigo = ModuleType(escala.__name__)
        modulo_antigo.__file__ = escala.__file__
        for nome in (
            "AFASTAMENTOS", "CODIGOS", "FOLGAS", "carregar_equipe",
            "equipe_do_monitor", "identificar_monitor",
        ):
            setattr(modulo_antigo, nome, getattr(escala, nome))

        with patch.dict(sys.modules, {escala.__name__: modulo_antigo}):
            sys.modules.pop("components.editor_escala", None)
            app = self.abrir_pagina("ADMIN")
            self.assertFalse(app.exception)
            self.assertTrue(any("Lia Exemplo" in bloco.value for bloco in app.markdown))

            app.session_state["abas_escala_equipe"] = "Editar escala"
            with self.assertLogs(level="ERROR"):
                app.run()
            self.assertFalse(app.exception)
            self.assertIn("reinicie o Streamlit", app.error[0].value)
            self.assertNotIn("Salvar alteração", [botao.label for botao in app.button])

            app.session_state["abas_escala_equipe"] = "Consultar escala"
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(any("Lia Exemplo" in bloco.value for bloco in app.markdown))
        self.abas[_DEZEMBRO].update.assert_not_called()

    def test_monitor_e_iq_continuam_com_consulta_sem_editor(self):
        for perfil in ("MONITOR", "IQ"):
            with self.subTest(perfil=perfil):
                app = self.abrir_pagina(perfil)
                self.assertFalse(app.exception)
                self.assertFalse(app.tabs)
                self.assertTrue(any("Lia Exemplo" in bloco.value for bloco in app.markdown))
                self.assertNotIn("Salvar alteração", [botao.label for botao in app.button])
                self.assertFalse(
                    any(str(botao.key).startswith("eq-cell-") for botao in app.button)
                )
        self.abas[_DEZEMBRO].update.assert_not_called()


class TestEdicaoEscalaOperacao(unittest.TestCase):
    def setUp(self):
        self.valores = [
            ["Colaborador", "RE", "Função / Grupo", "QUA", "QUI", "SEX"],
            ["", "", "", "16/12", "17/12", "18/12"],
            ["Lia Operação", "1001", "Monitora", "T", "F", "T"],
        ]
        self.aba = Mock()
        self.aba.get_all_values.side_effect = lambda: deepcopy(self.valores)

        def gravar(*, range_name, values, raw):
            from gspread.utils import a1_to_rowcol

            linha, coluna = a1_to_rowcol(range_name)
            self.valores[linha - 1][coluna - 1] = values[0][0]

        self.aba.update.side_effect = gravar
        folgas.carregar_escala.clear()
        self.sessao = {
            "authenticated": True,
            "is_admin": True,
            "user_info": {"perfil": "ADMIN"},
        }
        self.addCleanup(folgas.carregar_escala.clear)

    def salvar(self, **mudancas):
        argumentos = {
            "mes_escala": "Dezembro 2026",
            "re_colaborador": "1001",
            "nome_colaborador": "Lia Operação",
            "dia": date(2026, 12, 17),
            "codigo": "FC",
            "codigo_exibido": "F",
        }
        argumentos.update(mudancas)
        with patch.object(folgas, "abrir_aba", return_value=self.aba):
            with patch.object(folgas.st, "session_state", self.sessao):
                return folgas.salvar_marcacao_operacao(**argumentos)

    def test_grade_editavel_destaca_o_dia_atual(self):
        hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
        mes = f"Teste {hoje.month:02d}/{hoje.year}"
        dados = {
            "records": [
                {
                    "nome": "Lia Operação",
                    "re": "1001",
                    "funcao": "Monitora",
                    "grupo": "Monitores",
                    "dias": {hoje: "T"},
                }
            ],
            "dates": [hoje],
        }
        app = AppTest.from_file(_PAGINA_OPERACAO)
        app.session_state["authenticated"] = True
        app.session_state["is_admin"] = True
        app.session_state["user_info"] = {"perfil": "ADMIN"}

        with (
            patch.dict(
                folgas.MESES_ESCALA,
                {mes: (mes, hoje.year, hoje.month)},
                clear=True,
            ),
            patch.object(folgas, "carregar_escala", return_value=dados),
        ):
            app.run(timeout=10)

        self.assertFalse(app.exception)
        conteudo = "\n".join(bloco.value for bloco in app.markdown)
        self.assertIn("op-edit-head op-today", conteudo)
        self.assertIn("<span class='op-today-label'>HOJE</span>", conteudo)

    def test_admin_edita_celula_da_escala_da_operacao(self):
        self.assertTrue(self.salvar())
        self.aba.update.assert_called_once_with(
            range_name="E3",
            values=[["FC"]],
            raw=True,
        )
        self.assertEqual(self.valores[2][4], "FC")

    def test_operacao_bloqueia_sessao_sem_admin(self):
        self.sessao = {
            "authenticated": True,
            "is_admin": False,
            "user_info": {"perfil": "MONITOR"},
        }
        with self.assertRaises(PermissionError):
            self.salvar()
        self.aba.update.assert_not_called()

    def test_operacao_rejeita_marcacao_alterada_desde_a_consulta(self):
        self.valores[2][4] = "T"
        with self.assertRaises(folgas.MarcacaoDesatualizada):
            self.salvar()
        self.aba.update.assert_not_called()


class TestAlertaFolgaHome(unittest.TestCase):
    def test_admin_recebe_alerta_quando_amanha_e_dia_de_folga(self):
        amanha = datetime.now(ZoneInfo("America/Sao_Paulo")).date() + timedelta(days=1)
        dados_escala = {
            "records": [
                {
                    "login": "2001",
                    "nome": "Lia Exemplo",
                    "dias": {amanha: "FC"},
                }
            ],
            "dates": [amanha],
        }
        app = AppTest.from_file(_PAGINA_HOME)
        app.session_state["authenticated"] = True
        app.session_state["is_admin"] = True
        app.session_state["user_info"] = {
            "perfil": "ADMIN",
            "login": "2001",
            "tecnico": "Lia Exemplo",
        }

        with (
            patch.object(folgas, "carregar_escala", return_value=dados_escala),
            patch(
                "utils._home_data.resumo_producao",
                return_value={"ok": False, "motivo": "teste"},
            ),
            patch(
                "utils._home_data.resumo_consultivo",
                return_value={"ok": False, "motivo": "teste"},
            ),
            patch(
                "utils._home_data.resumo_indicadores",
                return_value={"ok": False, "motivo": "teste"},
            ),
            patch("streamlit.page_link", return_value=None),
        ):
            app.run(timeout=10)

        self.assertFalse(app.exception)
        conteudo = "\n".join(bloco.value for bloco in app.markdown)
        self.assertIn("Sua folga é amanhã!", conteudo)
        self.assertIn("Folga compensatória", conteudo)

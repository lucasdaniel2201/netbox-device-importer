"""Testes do controlador web (app/web_api.py) - o lugar de test_main_window.py.

O que importa aqui e o que o usuario pediu: com token guardado, o app **nao**
mostra a tela de login - vai direto ao carregamento e conecta sozinho; e o
token digitado passa a ficar guardado. A conexao de rede e substituida por um
espiao, e os eventos para o JS sao capturados num coletor (sem janela).
"""

import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import (  # noqa: E402
    credentials,
    web_api,
)
from app.config import NETBOX_URL  # noqa: E402
from app.session import WebSession  # noqa: E402
from app.update_check import UpdateChecker  # noqa: E402
from app.web_api import EventSink, WebApi  # noqa: E402


class FakeClient:
    base_url = NETBOX_URL
    api_version = "4.3"
    token_scheme = "Token"

    def close(self):
        pass


def snapshot_ok() -> dict:
    return {
        "base_url": NETBOX_URL,
        "token_scheme": "Token",
        "api_version": "4.3",
        "tls_verified": True,
        "status": {"netbox-version": "4.3.6"},
        "current_user": {"username": "analista", "is_superuser": False},
        "objects": {
            "sites": [{"id": 1, "label": "Matriz"}],
            "device_roles": [],
            "device_types": [],
        },
        "counts": {"devices": 0, "ip_addresses": 0, "prefixes": 0},
        "capabilities": {},
        "custom_fields": [],
        "errors": [],
    }


class FakeWindow:
    def __init__(self):
        self.js: list[str] = []

    def evaluate_js(self, js):
        self.js.append(js)


class WebApiTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self._token_patch = mock.patch.object(
            credentials, "token_path", lambda: self.tmp / "token.dat"
        )
        self._token_patch.start()

        self.chamadas: list[tuple] = []

        def espiao(_worker, url, token, verify_tls):
            self.chamadas.append((url, token, verify_tls))
            return FakeClient(), snapshot_ok()

        self._connect_patch = mock.patch.object(
            WebSession, "_connect_and_discover", espiao
        )
        self._connect_patch.start()
        self._update_patch = mock.patch.object(
            UpdateChecker, "check", lambda _worker: None
        )
        self._update_patch.start()

        self.api: WebApi | None = None
        self.events: list[tuple[str, object]] = []

    def tearDown(self):
        if self.api is not None:
            self.api.shutdown()
            self.api = None
        self._connect_patch.stop()
        self._update_patch.stop()
        self._token_patch.stop()
        self._tmp.cleanup()

    def abrir(self) -> WebApi:
        self.api = WebApi()
        self.api.attach(FakeWindow())
        emit_original = self.api._sink.emit

        def spy(nome, payload=None):
            self.events.append((nome, payload))
            return emit_original(nome, payload)

        self.api._sink.emit = spy
        return self.api

    def payloads(self, nome):
        return [p for n, p in self.events if n == nome]

    def esperar(self, nome, timeout=5.0):
        fim = time.monotonic() + timeout
        while time.monotonic() < fim:
            achados = self.payloads(nome)
            if achados:
                return achados[-1]
            time.sleep(0.01)
        self.fail(f"evento {nome!r} nao chegou; eventos={[n for n, _ in self.events]}")


class TestAbertura(WebApiTestCase):
    def test_sem_token_guardado_abre_no_login(self):
        api = self.abrir()
        api.ready()
        self.assertEqual(api._screen, "login")
        self.assertEqual(self.chamadas, [])

    def test_com_token_guardado_vai_direto_ao_carregamento(self):
        credentials.save_token("token-guardado")
        api = self.abrir()
        api.ready()
        self.esperar("snapshot")
        self.assertEqual(self.chamadas[0][0], NETBOX_URL)
        self.assertEqual(self.chamadas[0][1], "token-guardado")
        self.assertTrue(self.chamadas[0][2])
        telas = [p["name"] for p in self.payloads("screen")]
        self.assertIn("loading", telas)
        self.assertEqual(api._screen, "shell")

    def test_token_digitado_e_guardado_depois_de_conectar(self):
        api = self.abrir()
        api.ready()
        api.login("token-novo")
        self.esperar("snapshot")
        self.assertEqual(credentials.load_token(), "token-novo")
        self.assertTrue(api._saved_token)

    def test_conectar_sem_token_digitado_avisa(self):
        api = self.abrir()
        api.ready()
        self.assertFalse(api.login(""))
        self.assertEqual(self.chamadas, [])
        erros = self.payloads("login_error")
        self.assertIn("token", erros[-1]["message"].lower())

    def test_falha_do_token_guardado_volta_ao_login_com_aviso(self):
        credentials.save_token("token-velho")

        def falha(_worker, url, token, verify_tls):
            raise RuntimeError("HTTP 403 (token expirado)")

        with mock.patch.object(WebSession, "_connect_and_discover", falha):
            api = self.abrir()
            api.ready()
            erro = self.esperar("login_error")
        self.assertIn("403", erro["message"])
        self.assertEqual(api._screen, "login")
        notas = self.payloads("login_saved")
        self.assertTrue(notas[-1]["invalid"])
        # O token continua guardado: so sai se o usuario pedir.
        self.assertEqual(credentials.load_token(), "token-velho")

    def test_esquecer_token_apaga_e_limpa_a_tela(self):
        credentials.save_token("token-velho")
        api = self.abrir()
        api.forget_token()
        self.assertFalse(credentials.has_token())
        self.assertEqual(api._saved_token, "")
        self.assertFalse(self.payloads("login_saved")[-1]["saved"])

    def test_botao_do_token_abre_a_pagina_certa_no_navegador(self):
        """O botao de ajuda abre /user/api-tokens/add/ no servidor configurado."""
        api = self.abrir()
        aberto: list[str] = []
        with mock.patch.object(
            web_api.webbrowser, "open", lambda url: aberto.append(url) or True
        ):
            api.open_token_page()
        self.assertEqual(len(aberto), 1)
        self.assertTrue(aberto[0].startswith(NETBOX_URL.rstrip("/")))
        self.assertTrue(aberto[0].endswith("/user/api-tokens/add/"))

    def test_falha_ao_abrir_navegador_avisa_com_a_url(self):
        """Sem navegador, o usuario recebe a URL em vez de silencio."""
        api = self.abrir()
        with mock.patch.object(web_api.webbrowser, "open", lambda _url: False):
            api.open_token_page()
        mensagens = [p["message"] for p in self.payloads("toast")]
        self.assertTrue(any("/user/api-tokens/add/" in m for m in mensagens), mensagens)

    def test_aviso_de_conexao_lenta(self):
        api = self.abrir()
        api._go_loading()
        self.assertEqual(self.payloads("loading_hint"), [])
        api._show_slow_hint()
        self.assertIn("rede", self.payloads("loading_hint")[-1]["text"])

    def test_etapa_da_descoberta_aparece_na_tela_de_carregamento(self):
        api = self.abrir()
        api._go_loading()
        api._ev_discovery_progress("Lendo sites, papéis e fabricantes…")
        self.assertIn("sites", self.payloads("loading_stage")[-1]["text"])

    def test_inventario_sob_demanda_retoma_a_acao_pendente(self):
        api = self.abrir()
        api._connected = True
        api._snapshot = {"inventory_ready": False, "objects": {}, "counts": {}}
        api._ensure_inventory("open_link_import")
        self.assertEqual(self.payloads("inventory_ready"), [])
        self.assertTrue(api._inventory_loading)

        api._ev_device_inventory_ready(snapshot_ok() | {"inventory_ready": True})
        prontos = self.payloads("inventory_ready")
        self.assertEqual(prontos[-1]["action"], "open_link_import")
        self.assertFalse(api._inventory_loading)

    def test_acao_de_link_nao_espera_quando_o_inventario_ja_esta_pronto(self):
        api = self.abrir()
        api._connected = True
        api._snapshot = {"inventory_ready": True, "objects": {}, "counts": {}}
        api._ensure_inventory("open_link_import")
        self.assertEqual(self.payloads("inventory_ready")[-1]["action"], "open_link_import")
        self.assertFalse(api._inventory_loading)


class TestEventSink(unittest.TestCase):
    """A licao do spike: evaluate_js antes do load falha; a fila descarrega no ready."""

    def test_emite_na_ordem_depois_do_ready(self):
        sink = EventSink()
        janela = FakeWindow()
        sink.set_window(janela)
        sink.emit("um", {"n": 1})
        sink.emit("dois", {"n": 2})
        self.assertEqual(janela.js, [])
        sink.mark_ready()
        self.assertEqual(len(janela.js), 2)
        self.assertIn('"um"', janela.js[0])
        self.assertIn('"dois"', janela.js[1])
        sink.emit("tres")
        self.assertEqual(len(janela.js), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""Utilitario de desenvolvimento: gera screenshots reais do app web.

Abre a janela pywebview de verdade (WebView2), monta o ambiente a partir de um
snapshot ficticio e salva PNGs prontos para o README em `docs/screenshots/`.
A captura usa PrintWindow com recorte da area do cliente, com o processo
DPI-aware, para o PNG sair na resolucao fisica da janela.

Como rodar (precisa de display; nao roda em CI):

    python tools/screenshots.py

E um utilitario de desenvolvimento, nao um teste: usa o `WebApi` real, mas com
a checagem de atualizacoes, o token e os paths substituidos para o resultado
ser deterministico e offline. Os PNGs sao sobrescritos a cada execucao.
"""

from __future__ import annotations

import ctypes
import json
import struct
import sys
import tempfile
import threading
import time
import zlib
from ctypes import wintypes
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from openpyxl import load_workbook  # noqa: E402

from app import (  # noqa: E402
    credentials,
    preferences,  # noqa: E402
    reports,
    web_api,
)
from app.session import WebSession  # noqa: E402
from app.spreadsheet import write_example_template  # noqa: E402
from app.update_check import UpdateChecker  # noqa: E402
from app.updater import Release  # noqa: E402

# Endereco ficticio para os screenshots: a tela de login/carregamento exibe a
# URL configurada, e o README nao pode expor hostname/IP real de cliente.
FICTITIOUS_NETBOX_URL = "https://netbox.exemplo.local"

OUT_DIR = ROOT / "docs" / "screenshots"
WINDOW_TITLE = "Importador NetBox"
WINDOW_SIZE = (1240, 900)


def snapshot_sintetico() -> dict:
    """Snapshot de ambiente 100% ficticio, no formato que a casca web espera.

    O formato segue `tests/test_session.py` (funcao `snapshot`), mas com dados
    plausiveis e inventados: nenhum hostname, IP ou nome de cliente real.
    """
    return {
        "base_url": FICTITIOUS_NETBOX_URL,
        "token_scheme": "Token",
        "tls_verified": True,
        "tls_blocked": False,
        "status": {"netbox-version": "4.3.6"},
        "api_version": "4.3",
        "current_user": {
            "username": "analista.exemplo",
            "is_superuser": False,
            "is_staff": False,
        },
        "objects": {
            "sites": [
                {"id": 1, "label": "Matriz Centro"},
                {"id": 2, "label": "Filial Norte"},
                {"id": 3, "label": "Filial Sul"},
                {"id": 4, "label": "CD Logistica"},
            ],
            "locations": [
                {"id": 11, "label": "Predio A", "site": "Matriz Centro"},
                {"id": 12, "label": "Predio B", "site": "Matriz Centro"},
            ],
            "regions": [
                {"id": 21, "label": "Sudeste"},
                {"id": 22, "label": "Sul"},
            ],
            "site_groups": [
                {"id": 31, "label": "Operacao"},
                {"id": 32, "label": "Administrativo"},
            ],
            "racks": [
                {"id": 41, "label": "RACK-01", "site": "Matriz Centro"},
                {"id": 42, "label": "RACK-02", "site": "Filial Norte"},
                {"id": 43, "label": "RACK-03", "site": "CD Logistica"},
            ],
            "device_roles": [
                {"id": 51, "label": "Camera"},
                {"id": 52, "label": "DVR"},
            ],
            "manufacturers": [
                {"id": 61, "label": "Hikvision"},
                {"id": 62, "label": "Dahua"},
            ],
            "device_types": [
                {"id": 71, "label": "DS-2CD2143", "manufacturer": "Hikvision"},
                {"id": 72, "label": "IPC-HDW2431", "manufacturer": "Dahua"},
            ],
            "tags": [
                {"id": 81, "label": "monitorado"},
                {"id": 82, "label": "externo"},
                {"id": 83, "label": "interno"},
            ],
            "tenants": [
                {"id": 91, "label": "Exemplo Ltda"},
            ],
        },
        "counts": {
            "devices": 4,
            "interfaces": 12,
            "ip_addresses": 4,
            "prefixes": 2,
            "journal_entries": 0,
        },
        "schema": {},
        "capabilities": {
            "device": ["GET", "POST", "PUT", "PATCH"],
            "device_type": ["GET", "POST"],
            "manufacturer": ["GET", "POST"],
            "device_role": ["GET"],
            "site": ["GET"],
            "location": ["GET"],
            "tenant": ["GET"],
            "interface": ["GET"],
            "ip_address": ["GET", "POST"],
            "tag": ["GET"],
        },
        "custom_fields": [
            {
                "id": 101,
                "name": "Departamento",
                "label": "Departamento",
                "type": "text",
                "required": False,
                "object_types": ["dcim.device", "dcim.site"],
                "choices": [],
            },
            {
                "id": 102,
                "name": "Criticidade",
                "label": "Criticidade",
                "type": "select",
                "required": False,
                "object_types": ["dcim.device"],
                "choices": ["Baixa", "Media", "Alta"],
            },
            {
                "id": 103,
                "name": "Aprovisionado_por",
                "label": "Aprovisionado por",
                "type": "text",
                "required": False,
                "object_types": ["dcim.device"],
                "choices": [],
            },
        ],
        "content_types": {},
        "errors": [],
    }


def snapshot_para_captura() -> dict:
    """Snapshot de exemplo pronto para as telas (permissoes de escrita completas)."""
    snap = snapshot_sintetico()
    snap["capabilities"]["interface"] = ["GET", "POST", "PATCH"]
    snap["capabilities"]["ip_address"] = ["GET", "POST", "PATCH"]
    snap["schema"] = {
        chave: {"actions": {acao: {} for acao in acoes}}
        for chave, acoes in snap["capabilities"].items()
    }
    return snap


def planilha_de_exemplo(path: Path, snap: dict) -> None:
    """Gera um .xlsx valido e preenche linhas plausiveis (ficticias)."""
    sites = [item["label"] for item in snap["objects"]["sites"]]
    roles = [item["label"] for item in snap["objects"]["device_roles"]]
    write_example_template(path, sites=sites, roles=roles)

    linhas = [
        ["CAM-RECEPCAO-01", "Matriz Centro", "Camera", "10.10.10.11", "Hikvision",
         "DS-2CD2143", "V5.7.55", "AA-BB-CC-DD-EE-01", "", "Recepção"],
        ["CAM-RECEPCAO-02", "Matriz Centro", "Camera", "10.10.10.12", "Hikvision",
         "DS-2CD2143", "V5.7.55", "AA-BB-CC-DD-EE-02", "", "Recepção lateral"],
        ["CAM-PATIO-01", "Matriz Centro", "Camera", "10.10.10.20", "Dahua",
         "IPC-HDW2431", "V2.8", "AA-BB-CC-DD-EE-03", "", "Pátio"],
        ["CAM-ESTOQUE-01", "CD Logistica", "Camera", "10.30.0.11", "Intelbras",
         "VIP 1230 B", "", "", "", "Estoque"],
        ["SW-FILIAL-NORTE", "Filial Norte", "DVR", "", "Hikvision", "DS-2CD2143",
         "", "", "", "Switch do rack"],
    ]
    workbook = load_workbook(path)
    sheet = workbook["Cameras"]
    for indice, linha in enumerate(linhas, start=2):
        for coluna, valor in enumerate(linha, start=1):
            sheet.cell(row=indice, column=coluna, value=valor)
    workbook.save(path)
    workbook.close()


# ------------------------------------------------------------- captura (Win32)
def _png_chunk(tipo: bytes, dados: bytes) -> bytes:
    return (
        len(dados).to_bytes(4, "big") + tipo + dados
        + (zlib.crc32(tipo + dados) & 0xFFFFFFFF).to_bytes(4, "big")
    )


def _write_png(path: Path, largura: int, altura: int, rgb: bytes) -> None:
    """PNG 8-bit RGB minimo (sem dependencia de Pillow)."""
    linha = largura * 3 + 1
    cru = bytearray()
    for y in range(altura):
        cru.append(0)
        cru.extend(rgb[y * largura * 3:(y + 1) * largura * 3])
    ihdr = struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(cru), 6))
        + _png_chunk(b"IEND", b"")
    )
    path.write_bytes(png)
    assert len(cru) == linha * altura


def capture_client_area(filename: str) -> None:
    """PrintWindow da janela pelo titulo, recortado para a area do cliente."""
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    hwnd = user32.FindWindowW(None, WINDOW_TITLE)
    if not hwnd:
        raise RuntimeError("janela do app nao encontrada para capturar")

    win_rect = wintypes.RECT()
    client_rect = wintypes.RECT()
    # A janela pode ainda estar sendo dimensionada/exibida: espera ter tamanho.
    for _ in range(50):
        user32.GetWindowRect(hwnd, ctypes.byref(win_rect))
        user32.GetClientRect(hwnd, ctypes.byref(client_rect))
        if client_rect.right > 100 and client_rect.bottom > 100:
            break
        time.sleep(0.1)
    else:
        raise RuntimeError(
            f"area do cliente vazia apos esperar: {client_rect.right}x{client_rect.bottom}"
        )
    origin = wintypes.POINT(client_rect.left, client_rect.top)
    user32.ClientToScreen(hwnd, ctypes.byref(origin))
    off_x, off_y = origin.x - win_rect.left, origin.y - win_rect.top
    larg_win = win_rect.right - win_rect.left
    alt_win = win_rect.bottom - win_rect.top
    larg_cli = client_rect.right - client_rect.left
    alt_cli = client_rect.bottom - client_rect.top

    hdc = user32.GetDC(hwnd)
    mem = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, larg_win, alt_win)
    gdi32.SelectObject(mem, bmp)
    try:
        user32.PrintWindow(hwnd, mem, 2)  # PW_RENDERFULLCONTENT

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [
                ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                ("biClrInteresting", wintypes.DWORD),
            ]

        header = BITMAPINFOHEADER()
        header.biSize = ctypes.sizeof(header)
        header.biWidth = larg_win
        header.biHeight = -alt_win  # top-down
        header.biPlanes = 1
        header.biBitCount = 32
        buf = (ctypes.c_byte * (larg_win * alt_win * 4))()
        gdi32.GetDIBits(mem, bmp, 0, alt_win, buf, ctypes.byref(header), 0)
        raw = bytes(buf)
    finally:
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem)
        user32.ReleaseDC(hwnd, hdc)

    # BGRA -> RGB, recortando a area do cliente.
    rgb = bytearray(larg_cli * alt_cli * 3)
    for y in range(alt_cli):
        base = ((off_y + y) * larg_win + off_x) * 4
        for x in range(larg_cli):
            src = base + x * 4
            dst = (y * larg_cli + x) * 3
            rgb[dst:dst + 3] = raw[src + 2:src + 3] + raw[src + 1:src + 2] + raw[src:src + 1]

    destino = OUT_DIR / filename
    _write_png(destino, larg_cli, alt_cli, bytes(rgb))
    print(f"Gerado: {destino} ({larg_cli}x{alt_cli})")


def settle(seconds: float = 0.6) -> None:
    time.sleep(seconds)


def main() -> int:
    # Nao chamamos SetProcessDpiAwareness: o formulario WinForms do pywebview
    # ja e DPI-aware por monitor, e forcar a consciencia aqui conflitou com a
    # dele (janela nascendo sem tamanho). GetClientRect/PrintWindow devolvem
    # coordenadas fisicas sem isso.
    import webview

    from app.paths import resource_path
    from app.web_api import WebApi

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    snap = snapshot_para_captura()

    class FakeClient:
        base_url = FICTITIOUS_NETBOX_URL
        api_version = "4.3"
        token_scheme = "Token"

        def close(self):
            pass

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        reports_dir = tmp / "reports"
        reports_dir.mkdir()
        sheet_path = tmp / "modelo-preenchido.xlsx"
        planilha_de_exemplo(sheet_path, snap)

        patches = [
            mock.patch.object(credentials, "token_path", lambda: tmp / "token.dat"),
            mock.patch.object(credentials, "load_token", lambda: ""),
            mock.patch.object(UpdateChecker, "check", lambda _w: None),
            mock.patch.object(reports, "reports_dir", lambda: reports_dir),
            mock.patch.object(preferences, "preferences_path", lambda: tmp / "preferences.json"),
            mock.patch.object(web_api, "NETBOX_URL", FICTITIOUS_NETBOX_URL),
            mock.patch.object(
                WebSession, "_connect_and_discover",
                lambda _w, *_a: (FakeClient(), snap),
            ),
        ]
        for patch in patches:
            patch.start()
        try:
            api = WebApi()
            window = webview.create_window(
                WINDOW_TITLE,
                str(resource_path("app", "web", "index.html")),
                js_api=api,
                width=WINDOW_SIZE[0], height=WINDOW_SIZE[1],
                min_size=(960, 600),
            )
            api.attach(window)

            def js(code: str):
                return window.evaluate_js(code)

            def shots() -> None:
                try:
                    # Espera a casca inicializar (versao preenchida na tela).
                    for _ in range(100):
                        try:
                            if js("document.getElementById('brand-version').textContent"):
                                break
                        except Exception:
                            pass
                        time.sleep(0.1)
                    settle(0.8)
                    capture_client_area("login.png")

                    api._go_loading()
                    settle(0.7)
                    capture_client_area("carregando.png")

                    api.login("token-exemplo")
                    settle(1.2)
                    # Espera os toasts de "conectado"/"token guardado" sumirem
                    # (duracao padrao de 4s) para nao cobrirem os tiles.
                    settle(4.2)
                    capture_client_area("painel.png")

                    for indice, arquivo in ((1, "importacao.png"), (2, "links.png"),
                                            (4, "configuracoes.png")):
                        js(f"setPage({indice}, false)")
                        if indice == 4:
                            js("document.getElementById('settings-disclosure').click()")
                        settle(0.6)
                        capture_client_area(arquivo)

                    # Dialogo de importacao com plano real da planilha de exemplo.
                    # A janela maximiza sozinha em algum momento da sequencia
                    # (evaluate_js a partir desta thread); recoloca o tamanho.
                    try:
                        window.resize(WINDOW_SIZE[0], WINDOW_SIZE[1])
                    except Exception:
                        pass
                    settle(0.5)
                    api.open_import()
                    view = api.load_sheet_path("cam", str(sheet_path))
                    js("openDialog('cam')")
                    settle(0.4)
                    js(f"renderPlan('cam', {json.dumps(view, ensure_ascii=False)})")
                    js("goStep('cam', 1)")
                    settle(0.7)
                    capture_client_area("dialogo-revisao.png")
                    js("document.getElementById('modal-cam').hidden = true")

                    api.set_theme("light")
                    js("setPage(0, false)")
                    settle(0.7)
                    capture_client_area("painel-claro.png")
                    api.set_theme("dark")

                    js("window.__bridge.dispatch('screen', {name: 'login'})")
                    settle(0.4)
                    api._on_update_available(Release(
                        versao="1.0.1",
                        page_url=(
                            "https://github.com/lucasdaniel2201/netbox-device-importer"
                            "/releases/tag/v1.0.1"
                        ),
                        setup_url=(
                            "https://github.com/lucasdaniel2201/netbox-device-importer"
                            "/releases/download/v1.0.1/ImportadorCamerasSetup-1.0.1.exe"
                        ),
                    ))
                    settle(0.7)
                    capture_client_area("atualizacao.png")
                finally:
                    window.destroy()

            thread = threading.Thread(target=shots, daemon=True)
            thread.start()
            webview.start()
            thread.join(timeout=10)
        finally:
            for patch in reversed(patches):
                patch.stop()

    return 0


if __name__ == "__main__":
    sys.exit(main())

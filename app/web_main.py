"""Ponto de entrada do app web: python -m app.web_main (ou run_app.py).

Equivalente ao antigo `app/main.py` (Qt): janela 1280x880 (minimo 960x600),
titulo "Importador NetBox", log de erro ao lado do executavel. Sem Qt: a
janela e o WebView2 via pywebview, e a casca vem de `app/web/`.
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.paths import resource_path, writable_base  # noqa: E402
from app.web_api import WebApi  # noqa: E402

INDEX_HTML = resource_path("app", "web", "index.html")
PREFERRED_SIZE = (1280, 880)
MIN_SIZE = (960, 600)


def error_log_path() -> Path:
    """Log de erros: ao lado do .exe quando empacotado; na raiz em desenvolvimento."""
    return writable_base() / "app_error.log"


ERROR_LOG = error_log_path()


def _excepthook(exc_type, exc_value, exc_tb) -> None:
    """Garante que erros fiquem registrados mesmo rodando sem console (pythonw)."""
    details = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    try:
        ERROR_LOG.write_text(details, encoding="utf-8")
    except Exception:
        pass
    try:
        print(details, file=sys.stderr)
    except Exception:
        pass


sys.excepthook = _excepthook


def _fit_size() -> tuple[int, int]:
    """Tamanho preferido limitado a tela principal, como fazia `_fit_to_screen`."""
    largura, altura = PREFERRED_SIZE
    try:
        import webview

        screens = getattr(webview, "screens", None) or []
        if screens:
            tela = screens[0]
            largura = min(largura, max(MIN_SIZE[0], tela.width - 40))
            altura = min(altura, max(MIN_SIZE[1], tela.height - 80))
    except Exception:
        pass
    return largura, altura


def main() -> int:
    import webview

    api = WebApi()
    largura, altura = _fit_size()
    window = webview.create_window(
        "Importador NetBox",
        str(INDEX_HTML),
        js_api=api,
        width=largura,
        height=altura,
        min_size=MIN_SIZE,
    )
    api.attach(window)
    window.events.closed += api.shutdown
    webview.start()
    return 0


if __name__ == "__main__":
    sys.exit(main())

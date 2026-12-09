"""Checagem de atualizacoes (sem dependencia de interface).

Segue o padrao da sessao (`app/session.py`): um objeto puro com um callback de
eventos, executado em thread propria pela ponte web. Antes era um `QObject` com
sinal; a logica e a mesma.

Falha aqui e silenciosa de proposito: sem internet e o caso normal do analista em
campo, nao e erro para mostrar na tela.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.updater import buscar_ultima_release, ha_atualizacao  # noqa: E402
from app.version import __version__  # noqa: E402


class UpdateChecker:
    """Consulta a ultima release e avisa (via callback) se houver versao mais nova."""

    def __init__(self, emit: Callable[[str, Any], None] | None = None) -> None:
        self._emit_cb = emit

    def check(self) -> None:
        try:
            release = buscar_ultima_release()
        except Exception:
            # Sem internet, repo fora do ar ou sem Release publicada: nao ha o que
            # avisar. Se a checagem passar a falhar sempre, olhar aqui primeiro.
            return
        if ha_atualizacao(__version__, release.versao) and self._emit_cb is not None:
            self._emit_cb("update_available", release)


# Nome antigo (QObject/Sinais), mantido como alias.
UpdateCheckWorker = UpdateChecker

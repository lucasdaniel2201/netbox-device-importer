"""Tema do aplicativo: estado da paleta ativa (sem dependencia de Qt).

Este modulo e a porta de entrada da camada visual. Os tokens vivem em
`app/ui/tokens.py`; aqui fica apenas qual tema esta ativo. A folha de estilos
web (`app/web/styles.css`) traduz os mesmos tokens para variaveis CSS
cobradas por `tests/test_web_assets.py`.

Nunca leia cores daqui no codigo de tela: use `theme.palette()`. Ele devolve a
paleta do tema ativo, entao um componente funciona no escuro e no claro sem
saber qual esta valendo.
"""

from __future__ import annotations

from app.ui.tokens import DEFAULT_MODE, PALETTES, Palette

_current: Palette = PALETTES[DEFAULT_MODE]


def palette() -> Palette:
    """Paleta ativa (a que a interface esta usando agora)."""
    return _current


def set_mode(mode: str) -> Palette:
    """Troca o tema ativo. Retorna a paleta resultante."""
    global _current
    _current = PALETTES.get(mode, PALETTES[DEFAULT_MODE])
    return _current


def toggle_mode() -> Palette:
    return set_mode("light" if _current.is_dark else "dark")

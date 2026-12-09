"""Testes da casca web (app/web/) e da ausencia de Qt.

O design system continua morando em `app/ui/tokens.py`; `app/web/styles.css`
e a traducao dele para variaveis CSS. Se os dois divergirem, o tema muda num
lugar e nao no outro - este teste cobra a igualdade.
"""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ui.tokens import PALETTES  # noqa: E402

WEB = ROOT / "app" / "web"


def _css_vars(tema: str) -> dict[str, str]:
    texto = (WEB / "styles.css").read_text(encoding="utf-8")
    bloco = re.search(rf':root\[data-theme="{tema}"\]\s*\{{([^}}]*)\}}', texto)
    assert bloco, f"bloco do tema {tema} nao encontrado no CSS"
    pares = re.findall(r"--([\w-]+):\s*([^;]+);", bloco.group(1))
    return {nome.replace("-", "_"): valor.strip() for nome, valor in pares}


class TestTokensNoCss(unittest.TestCase):
    def test_variaveis_css_sao_a_paleta_dos_dois_temas(self):
        for tema, paleta in PALETTES.items():
            with self.subTest(tema=tema):
                vars_css = _css_vars(tema)
                for campo, valor in paleta.__dict__.items():
                    if campo == "mode":
                        continue
                    self.assertEqual(
                        vars_css.get(campo, "").lower(), str(valor).lower(),
                        f"--{campo.replace('_', '-')} diverge de tokens.py ({tema})",
                    )


class TestCascaWeb(unittest.TestCase):
    def test_arquivos_da_casca_existem(self):
        for nome in ("index.html", "styles.css", "app.js", "icons.js",
                     "assets/app_icon.png"):
            self.assertTrue((WEB / nome).is_file(), nome)
        for fonte in ("Inter-Regular.ttf", "Inter-Medium.ttf",
                      "Inter-SemiBold.ttf", "Inter-Bold.ttf"):
            self.assertTrue((WEB / "assets" / "fonts" / fonte).is_file(), fonte)

    def test_html_tem_as_telas_e_os_moldes_dos_dialogos(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        for elemento_id in (
            "login-screen", "loading-screen", "shell-screen", "token-input",
            "page-0", "page-1", "page-2", "page-3", "page-4",
            "modal-cam", "modal-lnk", "toasts",
        ):
            self.assertIn(f'id="{elemento_id}"', html)

    def test_todo_icone_usado_existe_no_icons_js(self):
        icons_js = (WEB / "icons.js").read_text(encoding="utf-8")
        definidos = set(re.findall(r"^\s{2}(\w+):", icons_js, flags=re.MULTILINE))
        usados: set[str] = set()
        for nome in ("index.html", "app.js"):
            texto = (WEB / nome).read_text(encoding="utf-8")
            usados.update(re.findall(r'data-icon="(\w+)"', texto))
            usados.update(re.findall(r"icon\('(\w+)'", texto))
        # 'check'/'x'/'alert'/'info' tambem sao usados via variaveis (bannerHtml).
        self.assertTrue(usados, "nenhum icone encontrado para conferir")
        faltando = {u for u in usados if u not in definidos and u not in ("check", "x", "alert", "info")}
        self.assertEqual(faltando, set(), f"icones sem desenho: {sorted(faltando)}")

    def test_sem_pyside6_no_app_nem_nas_dependencias(self):
        for py in (ROOT / "app").rglob("*.py"):
            texto = py.read_text(encoding="utf-8")
            self.assertNotIn("PySide6", texto, py.name)
        requisitos = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        self.assertIn("pywebview==6.2.1", requisitos)
        self.assertNotIn("PySide6", requisitos)


if __name__ == "__main__":
    unittest.main(verbosity=2)

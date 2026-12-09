"""Ponte entre a casca web (app/web/) e o nucleo Python.

Equivalencias com a implementacao Qt removida:

- `WebApi`        -> `MainWindow` (estado da sessao, token, roteamento de telas)
- `WebSession`    -> `SessionWorker` (ver app/session.py), em `SessionThread`
- `EventSink`     -> sinais Qt + fila de eventos: `evaluate_js` antes do load
                     falha, entao tudo que sai antes de `api.ready()` e
                     enfileirado e descarregado nessa ordem (licao do spike e
                     da migracao do importador Zabbix).
- os metodos `api.*` chamados do JS disparam o worker na thread da sessao e
  voltam na hora, como os sinais enfileirados faziam.

As serializacoes (`snapshot_view`, `cam_plan_view`, `lnk_plan_view`,
`summary_view`) sao a traducao fiel do que cada tela montava nos widgets:
mesmos textos, mesmas regras de habilitacao de botao, mesmos chips.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import webbrowser
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import (  # noqa: E402
    credentials,
    import_plan,
    link_plan,
    preferences,
    provision,
    reports,
    theme as theme_mod,  # noqa: E402
    version as version_mod,  # noqa: E402
)
from app.config import NETBOX_URL  # noqa: E402
from app.history import list_runs  # noqa: E402
from app.link_sheet import (  # noqa: E402
    read_file as read_link_file,
    write_example_template as write_link_template,
)
from app.paths import writable_base  # noqa: E402
from app.session import SessionThread, WebSession  # noqa: E402
from app.spreadsheet import (  # noqa: E402
    FIXED_COLUMNS,
    read_file as read_cam_file,
    write_example_template as write_cam_template,  # noqa: E402
)
from app.text import plural  # noqa: E402
from app.update_check import UpdateChecker  # noqa: E402
from app.update_download import UpdateDownloader  # noqa: E402

SNAPSHOT_FILENAME = "netbox_schema.json"
TEMPLATE_FILENAME = "modelo_cameras_netbox.xlsx"
TEMPLATE_LINKS_FILENAME = "modelo_links_netbox.xlsx"
SLOW_HINT_MS = 6000
TOKEN_PAGE_PATH = "/user/api-tokens/add/"

STATUS_LABELS = {
    "created": "criado",
    "updated": "atualizado",
    "exists": "sem mudança",
    "error": "erro",
}
STATUS_KINDS = {"created": "success", "updated": "info", "exists": "neutral", "error": "danger"}


def token_page_url(base_url: str) -> str:
    """URL da tela de criacao de token, a partir da URL do NetBox."""
    return base_url.rstrip("/") + TOKEN_PAGE_PATH


def snapshot_user(snapshot: dict) -> str:
    """Dono do token ("usuario", marcado se for superusuario)."""
    usuario = snapshot.get("current_user") or {}
    nome = usuario.get("username")
    if not nome:
        return ""
    return f"{nome} (superusuário)" if usuario.get("is_superuser") else nome


def describe_custom_fields(usados: dict) -> str:
    """Texto curto do que sera enviado em custom_fields (nao deixar isso invisivel)."""
    partes = []
    for object_type, campos in usados.items():
        if not campos:
            continue
        itens = ", ".join(f"{nome}={valor}" for nome, valor in sorted(campos.items()))
        partes.append(f"{object_type}: {itens}")
    return " | ".join(partes)


class EventSink:
    """Fila de eventos Python -> JS, descarregada apos `api.ready()`.

    Emitir antes de o JS sinalizar ready nao funciona (`evaluate_js` falha
    antes do load); por isso os eventos ficam na fila, na ordem em que foram
    emitidos, e so sao entregues quando o JS esta ouvindo.
    """

    def __init__(self) -> None:
        self._queue: list[tuple[str, Any]] = []
        self._ready = False
        self._lock = threading.Lock()
        self._window = None

    def set_window(self, window) -> None:
        self._window = window

    def emit(self, name: str, payload: Any = None) -> None:
        with self._lock:
            if not self._ready or self._window is None:
                self._queue.append((name, payload))
                return
        self._send(name, payload)

    def mark_ready(self) -> None:
        with self._lock:
            self._ready = True
            pending, self._queue = self._queue, []
        for name, payload in pending:
            self._send(name, payload)

    def _send(self, name: str, payload: Any) -> None:
        if self._window is None:
            return
        js = (
            "window.__bridge && window.__bridge.dispatch("
            f"{json.dumps(name)}, {json.dumps(payload, ensure_ascii=False, default=str)})"
        )
        try:
            self._window.evaluate_js(js)
        except Exception:
            # Janela fechando no meio de um evento: o encerramento nao pode
            # virar traceback na thread da sessao.
            pass


# ------------------------------------------------------------ serializacoes
def run_view(run) -> dict:
    return {
        "path": str(run.path),
        "timestamp": run.timestamp,
        "kind_label": run.kind_label,
        "display_time": run.display_time,
        "total": run.total,
        "created": run.created,
        "updated": run.updated,
        "errors": run.errors,
        "status_label": run.status_label,
        "status_kind": run.status_kind,
        "result_label": run.result_label,
    }


def snapshot_view(snapshot: dict) -> dict:
    """Traducao do snapshot para o painel, a cabecalho e Configuracoes."""
    objetos = snapshot.get("objects", {}) or {}
    contagens = snapshot.get("counts", {}) or {}
    versao = provision.netbox_version(snapshot) or "—"
    usuario = snapshot.get("current_user") or {}
    nome = usuario.get("username") or "—"
    if usuario.get("is_superuser"):
        nome += " · superusuário"
    tls = snapshot.get("tls_verified")
    if tls is None:
        tls_text, tls_badge, tls_ok = "não informado", {"text": "Desconhecido", "kind": "neutral"}, None
    elif tls:
        tls_text, tls_badge, tls_ok = "verificado", {"text": "Verificado", "kind": "success"}, True
    else:
        tls_text = "aceito sem verificação"
        tls_badge, tls_ok = {"text": "Não verificado", "kind": "warning"}, False

    erros = snapshot.get("errors") or []
    warning = None
    if erros:
        conjuntos = []
        for erro in erros:
            nome_conjunto = str(erro).split(":", 1)[0].strip() or "?"
            if nome_conjunto not in conjuntos:
                conjuntos.append(nome_conjunto)
        warning = {
            "title": "Não foi possível ler algumas partes do NetBox",
            "text": "Falhou em: " + ", ".join(conjuntos)
            + ". Isso não impede a importação; os detalhes estão em Configurações.",
        }

    def objetos_limpos(chave: str) -> list[dict]:
        return [
            {
                "id": item.get("id"),
                "label": item.get("label", ""),
                "manufacturer": item.get("manufacturer") or "",
                "site": item.get("site") or "",
                "tenant": item.get("tenant") or "",
            }
            for item in (objetos.get(chave, []) or [])
        ]

    return {
        "dashboard": {
            "stats": {
                "sites": len(objetos.get("sites", []) or []),
                "device_roles": len(objetos.get("device_roles", []) or []),
                "device_types": len(objetos.get("device_types", []) or []),
                "devices": contagens.get("devices"),
                "ip_addresses": contagens.get("ip_addresses"),
                "prefixes": contagens.get("prefixes"),
            },
            "version": versao,
            "api": str(snapshot.get("api_version") or "—"),
            "user": nome,
            "auth": str(snapshot.get("token_scheme") or "—"),
            "tls_text": tls_text,
            "tls_ok": tls_ok,
            "tls_badge": tls_badge,
            "warning": warning,
        },
        "settings": {
            "connected": True,
            "version": versao,
            "api": str(snapshot.get("api_version") or "—"),
            "user": nome,
            "auth": str(snapshot.get("token_scheme") or "—"),
            "tls_text": "—" if tls is None else ("verificado" if tls else "aceito sem verificação"),
            "counts": dict(contagens),
            "capabilities": dict(snapshot.get("capabilities", {}) or {}),
            "custom_fields": [
                {
                    "name": campo.get("name"),
                    "type": campo.get("type"),
                    "required": bool(campo.get("required")),
                    "object_types": list(campo.get("object_types") or []),
                }
                for campo in (snapshot.get("custom_fields", []) or [])
            ],
            "objects": {
                chave: objetos_limpos(chave)
                for chave in (
                    "sites", "locations", "regions", "site_groups", "racks",
                    "device_roles", "manufacturers", "device_types", "tags", "tenants",
                )
            },
        },
    }


def cam_plan_view(sheet, plan, sheet_label: str, busy: bool = False) -> dict:
    """O que o dialogo de cameras mostrava na revisao (ImportDialog._refresh_ui)."""
    if plan is None:
        return {
            "sheet_label": sheet_label or "Nenhuma planilha carregada.",
            "chips": [], "rows": [],
            "plan_label": {"text": "", "kind": ""}, "fields_label": "",
            "import_label": "Importar câmeras", "import_enabled": False,
            "provision_label": "Criar o que está faltando", "provision_enabled": False,
            "provision_primary": False, "refs": [],
        }
    linhas = []
    for device in plan.devices:
        if device.issues:
            situacao, kind, detalhe = "erro", "danger", " | ".join(device.issues)
        elif device.pending:
            situacao, kind, detalhe = "pendente", "warning", "criar " + ", ".join(device.pending)
        else:
            situacao, kind, detalhe = "pronto", "success", ""
        linhas.append({"cells": [
            {"text": str(device.row_number), "sort": device.row_number, "align": "right"},
            {"text": device.name, "tip": device.name},
            {"text": device.site},
            {"text": device.device_type_label},
            {"text": situacao, "kind": kind, "tip": detalhe},
        ]})

    prontos = len(plan.ready_devices)
    bloqueados = len(plan.blocked_devices)
    faltando = len(plan.references)
    com_erro = sum(1 for device in plan.devices if device.issues)
    aguardando = bloqueados - com_erro
    sem_campo = plan.missing_required

    chips = [{"text": plural(prontos, "pronto", "prontos"), "kind": "success", "visible": True}]
    if com_erro:
        chips.append({"text": f"{com_erro} com erro", "kind": "danger", "visible": True})
    if aguardando:
        chips.append({"text": f"{aguardando} aguardando referência", "kind": "warning", "visible": True})
    if faltando:
        chips.append({
            "text": plural(faltando, "referência a criar", "referências a criar"),
            "kind": "info", "visible": True,
        })
    if sem_campo:
        chips.append({
            "text": "campo do NetBox sem valor: " + ", ".join(sem_campo),
            "kind": "danger", "visible": True,
        })

    partes = []
    if bloqueados:
        partes.append(plural(bloqueados, "linha ainda bloqueada", "linhas ainda bloqueadas"))
    if not plan.deferred and not partes:
        partes.append("Tudo pronto: cada linha será conferida no NetBox antes de gravar.")
    if plan.deferred:
        partes.append(plan.deferred[0])
    if com_erro or sem_campo:
        label_kind = "bad"
    elif bloqueados or faltando:
        label_kind = "warn"
    else:
        label_kind = "ok"

    campos = describe_custom_fields(plan.custom_fields_used)
    if busy:
        rotulo, habilitado = "Importando...", False
    elif faltando:
        rotulo, habilitado = "Crie as referências primeiro", False
    elif sem_campo:
        rotulo, habilitado = "Configure o campo no app (config.py)", False
    elif bloqueados:
        rotulo, habilitado = "Corrija as pendências na planilha", False
    elif prontos:
        rotulo, habilitado = f"Importar {plural(prontos, 'câmera', 'câmeras')}", True
    else:
        rotulo, habilitado = "Importar câmeras", False

    return {
        "sheet_label": sheet_label,
        "chips": chips,
        "rows": linhas,
        "plan_label": {"text": " | ".join(partes), "kind": label_kind},
        "fields_label": f"Custom fields enviados → {campos}" if campos else "",
        "import_label": rotulo,
        "import_enabled": habilitado,
        "provision_label": f"Criar o que está faltando ({faltando})" if faltando else "Criar o que está faltando",
        "provision_enabled": bool(faltando) and not busy,
        "provision_primary": bool(faltando) and not busy,
        "refs": [{"kind": ref.kind, "label": ref.label} for ref in plan.references],
    }


def lnk_plan_view(sheet, plan, sheet_label: str, busy: bool = False) -> dict:
    """O que o dialogo de links mostrava na revisao (LinkImportDialog._refresh_ui)."""
    if plan is None:
        return {
            "sheet_label": sheet_label or "Nenhuma planilha carregada.",
            "chips": [], "rows": [],
            "plan_label": {"text": "", "kind": ""}, "fields_label": "",
            "import_label": "Importar links", "import_enabled": False,
            "provision_label": "", "provision_enabled": False,
            "provision_primary": False, "refs": [],
        }
    linhas = []
    for row in plan.rows:
        if row.issues:
            situacao, kind, detalhe = "erro", "danger", " | ".join(row.issues)
        elif row.pending:
            situacao, kind, detalhe = "vai criar", "warning", ", ".join(row.pending)
        elif row.warnings:
            situacao, kind, detalhe = "pronto · aviso", "warning", " | ".join(row.warnings)
        else:
            situacao, kind, detalhe = "pronto", "success", ""
        linhas.append({"cells": [
            {"text": str(row.row_number), "sort": row.row_number, "align": "right"},
            {"text": row.site},
            {"text": row.device, "tip": row.device},
            {"text": row.public_block},
            {"text": row.link_ip},
            {"text": situacao, "kind": kind, "tip": detalhe},
        ]})

    prontos = len(plan.ready_rows)
    com_erro = len(plan.blocked_rows)
    deduzidos = sum(1 for row in plan.ready_rows if row.link_ip_deduced)
    sem_campo = plan.missing_required

    chips = [
        {"text": plural(prontos, "link pronto", "links prontos"), "kind": "success", "visible": True},
        {"text": plural(plan.prefix_count, "prefixo", "prefixos"), "kind": "info", "visible": True},
    ]
    if com_erro:
        chips.append({"text": f"{com_erro} com erro", "kind": "danger", "visible": True})
    if plan.devices_to_create:
        chips.append({
            "text": plural(plan.devices_to_create, "device a criar", "devices a criar"),
            "kind": "info", "visible": True,
        })
    if deduzidos:
        chips.append({"text": f"{deduzidos} com IP deduzido", "kind": "warning", "visible": True})
    if sem_campo:
        chips.append({
            "text": "campo do NetBox sem valor: " + ", ".join(sem_campo),
            "kind": "danger", "visible": True,
        })

    partes = []
    if com_erro:
        partes.append(plural(com_erro, "linha com erro", "linhas com erro"))
    if not com_erro and not sem_campo and prontos:
        partes.append("Tudo pronto para enviar.")
    if sem_campo:
        partes.append("Campo obrigatório do NetBox sem valor.")
    if com_erro or sem_campo:
        label_kind = "bad"
    elif prontos:
        label_kind = "ok"
    else:
        label_kind = "warn"

    if busy:
        rotulo, habilitado = "Importando...", False
    elif sem_campo:
        rotulo, habilitado = "Configure o campo no app (config.py)", False
    elif com_erro:
        rotulo, habilitado = "Corrija as pendências na planilha", False
    elif prontos:
        rotulo, habilitado = f"Importar {plural(prontos, 'link', 'links')}", True
    else:
        rotulo, habilitado = "Importar links", False

    return {
        "sheet_label": sheet_label,
        "chips": chips,
        "rows": linhas,
        "plan_label": {"text": " | ".join(partes), "kind": label_kind},
        "fields_label": "",
        "import_label": rotulo,
        "import_enabled": habilitado,
        "provision_label": "", "provision_enabled": False, "provision_primary": False,
        "refs": [],
    }


def summary_view(summary: dict, extras: list[str] | None, kind: str) -> dict:
    """O resumo do SummaryPanel (app/ui/flow.py), ja traduzido para a casca web."""
    erros = int(summary.get("errors") or 0)
    avisos = int(summary.get("warnings") or 0)
    cancelado = bool(summary.get("canceled"))
    processados = int(summary.get("processed") or 0)
    total = int(summary.get("total") or 0)

    if cancelado:
        banner = {
            "kind": "warning", "title": "Execução cancelada",
            "text": f"{processados} de {total} linhas processadas antes do cancelamento.",
        }
    elif erros:
        banner = {
            "kind": "danger", "title": "Concluída com erros",
            "text": f"{plural(erros, 'linha não foi gravada', 'linhas não foram gravadas')}. "
            "O motivo está nos primeiros erros abaixo e no relatório.",
        }
    elif avisos:
        banner = {
            "kind": "warning", "title": "Concluída com avisos",
            "text": f"{plural(avisos, 'linha foi gravada', 'linhas foram gravadas')} com alguma "
            "etapa pendente. Nada foi desfeito — veja os avisos abaixo.",
        }
    else:
        banner = {
            "kind": "success", "title": "Importação concluída",
            "text": f"{plural(processados, 'linha processada', 'linhas processadas')} sem erro.",
        }

    notas = [f"{processados} de {total} linhas processadas."]
    if avisos:
        notas.append(f"{plural(avisos, 'linha com aviso', 'linhas com aviso')}.")
    for nota in extras or []:
        notas.append(nota)

    linhas_amostra = []
    for item in (summary.get("error_samples") or [])[:3]:
        linhas_amostra.append(f"Erro — {item.get('name')}: {item.get('message')}")
    for item in (summary.get("warning_samples") or [])[:2]:
        linhas_amostra.append(f"Aviso — {item.get('name')}: {item.get('message')}")

    linhas = []
    for item in summary.get("results") or []:
        status = str(item.get("status") or "")
        detalhe = str(item.get("message") or "")
        if item.get("warnings"):
            detalhe += " | aviso: " + str(item["warnings"])
        if kind == "cam":
            meio = {"text": str(item.get("name") or ""), "tip": str(item.get("site") or "")}
        else:
            meio = {
                "text": f"{item.get('site', '')} · {item.get('device', '')} · {item.get('link_ip', '')}",
                "tip": str(item.get("public_block") or ""),
            }
        linhas.append({"cells": [
            {
                "text": str(item.get("row_number", "")),
                "sort": item.get("row_number") or 0, "align": "right",
            },
            meio,
            {
                "text": STATUS_LABELS.get(status, status),
                "kind": STATUS_KINDS.get(status, "neutral"), "tip": detalhe,
            },
        ]})

    caminhos = summary.get("report_paths") or {}
    json_path = caminhos.get("json") or ""
    return {
        "tiles": {
            "created": summary.get("created", 0),
            "updated": summary.get("updated", 0),
            "exists": summary.get("exists", 0),
            "errors": summary.get("errors", 0),
        },
        "banner": banner,
        "notes": "  ·  ".join(notas),
        "samples_text": "\n".join(linhas_amostra),
        "rows": linhas,
        "report_label": f"Relatório JSON: {json_path}" if json_path else "",
        "has_report": bool(json_path),
    }


class WebApi:
    """Controlador exposto ao JS como `window.pywebview.api.*`.

    Espelha `MainWindow`: guarda snapshot/token/tema, pede ao `WebSession` (na
    thread dedicada) e traduz os eventos de volta para a casca web.
    """

    def __init__(self) -> None:
        # Atributos de objeto ficam privados (`_sink`, `_session`, `_win`...):
        # o pywebview passeia pelos atributos publicos do objeto exposto ao JS
        # para montar a ponte, e um atributo apontando para a propria janela
        # faz esse passeio recursar pelo grafo .NET (a janela nunca aparece).
        self._sink = EventSink()
        self._session = WebSession(emit=self._on_session_event)
        self._thread = SessionThread(self._session)
        self._checker = UpdateChecker(emit=self._on_update_event)
        self._downloader = UpdateDownloader(emit=self._on_update_event)

        self._win = None
        self._snapshot: dict | None = None
        self._connected = False
        self._saved_token = credentials.load_token()
        self._pending_token = ""
        self._screen = "login"
        self._theme_mode = preferences.theme_mode()
        theme_mod.set_mode(self._theme_mode)
        self._inventory_loading = False
        self._pending_inventory_action: str | None = None
        self._download_release = None
        self._download_toast_id: str | None = None
        self._shutting_down = False
        self._slow_timer: threading.Timer | None = None
        self._toast_seq = 0

        # Estado dos dois dialogos (planilha + plano vivem no Python).
        self._cam_sheet = None
        self._cam_plan = None
        self._cam_sheet_label = ""
        self._lnk_sheet = None
        self._lnk_plan = None
        self._lnk_sheet_label = ""

    # -------------------------------------------------------------- janela
    def attach(self, window) -> None:
        self._win = window
        self._sink.set_window(window)

    def shutdown(self) -> None:
        if self._shutting_down:
            return
        self._shutting_down = True
        self._downloader.cancel()
        try:
            self._thread.stop()
        except Exception:
            pass
        if self._win is not None:
            try:
                self._win.destroy()
            except Exception:
                pass

    # ------------------------------------------------------------- eventos
    def _emit(self, name: str, payload: Any = None) -> None:
        self._sink.emit(name, payload)

    def _notify(self, message: str, kind: str = "info", duration_ms: int | None = None,
                action_label: str | None = None, action_id: str | None = None) -> str:
        self._toast_seq += 1
        toast_id = f"t{self._toast_seq}"
        self._emit("toast", {
            "id": toast_id, "message": message, "kind": kind,
            "duration_ms": duration_ms, "action_label": action_label,
            "action_id": action_id,
        })
        return toast_id

    def _go(self, screen: str) -> None:
        self._screen = screen
        self._emit("screen", {"name": screen})

    def _go_loading(self) -> None:
        self._go("loading")
        self._emit("loading_reset")
        self._emit("login_busy", {"busy": True})
        self._restart_slow_timer()

    def _stop_loading(self) -> None:
        if self._slow_timer is not None:
            self._slow_timer.cancel()
            self._slow_timer = None
        self._emit("login_busy", {"busy": False})

    def _restart_slow_timer(self) -> None:
        if self._slow_timer is not None:
            self._slow_timer.cancel()
        self._slow_timer = threading.Timer(SLOW_HINT_MS / 1000, self._show_slow_hint)
        self._slow_timer.daemon = True
        self._slow_timer.start()

    def _show_slow_hint(self) -> None:
        if self._screen == "loading" and not self._shutting_down:
            self._emit("loading_hint", {"text": "Ainda tentando... confira a rede."})

    def _refresh_saved_token_ui(self, invalid: bool = False) -> None:
        self._emit("login_saved", {
            "saved": bool(self._saved_token),
            "protection": credentials.protection_label(),
            "invalid": invalid,
        })

    def _populate(self, snapshot: dict) -> None:
        self._snapshot = snapshot
        self._emit("snapshot", {"view": snapshot_view(snapshot)})
        self._emit("user", {"name": snapshot_user(snapshot)})
        self._emit("activity", {"runs": [run_view(r) for r in list_runs(limit=5)]})
        self._emit_history()

    def _emit_history(self) -> None:
        self._emit("history", {
            "runs": [run_view(r) for r in list_runs()],
            "reports_dir": str(reports.reports_dir()),
        })

    # ------------------------------------------------------ eventos da sessao
    def _on_session_event(self, name: str, payload: Any) -> None:
        if self._shutting_down and name not in ("disconnected",):
            return
        handler = getattr(self, f"_ev_{name}", None)
        if handler is not None:
            handler(payload)
        elif name in ("progress", "links_progress"):
            kind = "cam" if name == "progress" else "lnk"
            self._emit("progress", {"kind": kind, **payload})
        elif name == "log":
            print(f"[netbox] {payload}", flush=True)

    def _ev_discovery_progress(self, texto: str) -> None:
        if self._screen != "loading":
            return
        self._emit("loading_stage", {"text": texto})
        self._restart_slow_timer()

    def _ev_connected(self, snapshot: dict) -> None:
        self._connected = True
        self._inventory_loading = False
        self._pending_inventory_action = None
        self._stop_loading()
        self._emit("login_token_clear")
        self._save_pending_token()
        versao = provision.netbox_version(snapshot) or "?"
        self._go("shell")
        self._populate(snapshot)
        self._notify(f"Conectado ao NetBox {versao}.", "success")

    def _ev_connect_failed(self, message: str) -> None:
        self._connected = False
        self._stop_loading()
        self._pending_token = ""
        self._go("login")
        self._emit("login_error", {"message": f"Falha na conexão: {message}"})
        if self._saved_token:
            self._refresh_saved_token_ui(invalid=True)
        self._notify(f"Falha na conexão: {message}", "error")

    def _ev_discovered(self, snapshot: dict) -> None:
        self._emit("refreshing", {"busy": False})
        self._populate(snapshot)
        self._notify("Ambiente atualizado.", "success")

    def _ev_discover_failed(self, message: str) -> None:
        self._emit("refreshing", {"busy": False})
        self._notify(message, "error")

    def _ev_snapshot_saved(self, path: str) -> None:
        self._notify(f"Schema salvo em: {path}", "success")

    def _ev_snapshot_failed(self, message: str) -> None:
        self._notify(message, "error")

    def _ev_disconnected(self, _payload: Any = None) -> None:
        self._connected = False
        self._snapshot = None
        self._inventory_loading = False
        self._pending_inventory_action = None
        self._emit("disconnected")
        self._emit("activity", {"runs": []})
        self._emit_history()
        self._go("login")
        self._refresh_saved_token_ui()
        self._notify("Sessão encerrada.", "info")

    def _ev_device_inventory_ready(self, snapshot: dict) -> None:
        if self._shutting_down or not self._connected:
            return
        self._inventory_loading = False
        self._emit("inventory_loading", {"loading": False})
        self._populate(snapshot)
        if snapshot.get("inventory_error"):
            self._notify(
                "Não foi possível ler o inventário de devices. A conferência de site "
                "será feita na importação.",
                "warning", 9000,
            )
        action, self._pending_inventory_action = self._pending_inventory_action, None
        if action:
            self._emit("inventory_ready", {"action": action})

    def _ev_provision_done(self, payload: dict) -> None:
        criados = payload.get("created", [])
        snapshot = payload.get("snapshot")
        if snapshot is not None:
            self._snapshot = snapshot
        self._rebuild_cam_plan()
        self._emit("provision_done", {
            "kind": "cam",
            "created": [item["label"] for item in criados],
            "view": cam_plan_view(self._cam_sheet, self._cam_plan, self._cam_sheet_label),
        })

    def _ev_provision_failed(self, message: str) -> None:
        self._emit("provision_failed", {"kind": "cam", "message": message})

    def _ev_import_done(self, summary: dict) -> None:
        extras = []
        if summary.get("deferred"):
            extras.append(f"Pendência: {summary['deferred'][0]}")
        self._emit("import_done", {"kind": "cam", "view": summary_view(summary, extras, "cam")})

    def _ev_import_failed(self, message: str) -> None:
        self._emit("import_failed", {"kind": "cam", "message": message})

    def _ev_links_done(self, summary: dict) -> None:
        extras = []
        if summary.get("prefixes"):
            extras.append(plural(summary["prefixes"], "prefixo envolvido", "prefixos envolvidos"))
        if summary.get("devices_created"):
            extras.append(
                plural(summary["devices_created"], "device criado", "devices criados")
            )
        if summary.get("deduced_ips"):
            extras.append(plural(summary["deduced_ips"], "IP deduzido", "IPs deduzidos"))
        self._emit("import_done", {"kind": "lnk", "view": summary_view(summary, extras, "lnk")})

    def _ev_links_failed(self, message: str) -> None:
        self._emit("import_failed", {"kind": "lnk", "message": message})

    # ------------------------------------------------------ eventos de update
    def _on_update_event(self, name: str, payload: Any) -> None:
        if name == "update_available":
            self._on_update_available(payload)
        elif name == "download_progress" and not self._shutting_down:
            if self._download_toast_id:
                total = payload.get("total") or 0
                if total > 0:
                    label = f"Baixando... {int(payload['downloaded'] * 100 / total)}%"
                else:
                    label = "Baixando..."
                self._emit("toast_action", {"id": self._download_toast_id, "label": label, "enabled": None})
        elif name == "download_finished" and not self._shutting_down:
            if self._download_toast_id:
                self._emit("toast_action", {
                    "id": self._download_toast_id, "label": "Instalando...", "enabled": False,
                })
            timer = threading.Timer(1.2, self.shutdown)
            timer.daemon = True
            timer.start()
        elif name == "download_failed" and not self._shutting_down:
            if self._download_toast_id:
                self._emit("toast_close", {"id": self._download_toast_id})
                self._download_toast_id = None
                self._download_release = None
            self._notify(f"Não foi possível baixar a atualização: {payload}", "error")

    def _on_update_available(self, release) -> None:
        if release.setup_url is None:
            self._notify(
                f"Nova versão {release.versao} disponível. Baixe em: {release.page_url}",
                "info", 9000,
            )
            return
        self._download_release = release
        self._download_toast_id = self._notify(
            f"Nova versão {release.versao} disponível.",
            "info", duration_ms=0,
            action_label="Baixar e instalar", action_id="download",
        )

    # ---------------------------------------------------------- API chamada do JS
    def ready(self) -> bool:
        """Sinal do JS de que pode receber eventos; descarrega a fila."""
        self._sink.mark_ready()
        threading.Thread(target=self._checker.check, name="update-check", daemon=True).start()
        if self._saved_token:
            self._start_login()
        return True

    def get_initial_state(self) -> dict:
        return {
            "version": version_mod.__version__,
            "netbox_url": NETBOX_URL,
            "theme_mode": self._theme_mode,
            "saved_token": bool(self._saved_token),
            "protection_label": credentials.protection_label(),
            "token_path": str(credentials.token_path()),
        }

    def login(self, token: str) -> bool:
        token = (token or "").strip()
        if not token:
            self._emit("login_error", {"message": "Cole o token da API."})
            return False
        self._emit("login_clear_error")
        self._pending_token = token
        self._start_login()
        return True

    def _start_login(self) -> None:
        token = self._pending_token or self._saved_token
        if not token:
            self._go("login")
            self._refresh_saved_token_ui()
            return
        self._go_loading()
        self._thread.submit("connect_netbox", NETBOX_URL, token, True)

    def forget_token(self) -> None:
        credentials.clear_token()
        self._saved_token = ""
        self._refresh_saved_token_ui()
        self._emit("login_token_clear")
        self._notify("O token guardado foi esquecido.", "info")

    def open_token_page(self) -> bool:
        url = token_page_url(NETBOX_URL)
        try:
            opened = webbrowser.open(url)
        except Exception:
            opened = False
        if not opened:
            self._notify(
                f"Não foi possível abrir o navegador. Acesse manualmente: {url}",
                "warning", 9000,
            )
            return False
        self._notify(
            "Abrindo a página de tokens no navegador. Crie o token e cole aqui.",
            "info", 6000,
        )
        return True

    def logout(self) -> None:
        self._thread.submit("logout")

    def refresh_env(self) -> None:
        self._emit("refreshing", {"busy": True})
        self._thread.submit("discover")

    def refresh_history(self) -> None:
        self._emit_history()

    def set_theme(self, mode: str) -> None:
        if mode not in ("dark", "light"):
            mode = "dark"
        self._theme_mode = mode
        preferences.set_theme_mode(mode)
        theme_mod.set_mode(mode)
        self._emit("theme", {"mode": mode})

    def toggle_theme(self) -> None:
        self.set_theme("light" if theme_mod.palette().is_dark else "dark")

    def _save_pending_token(self) -> None:
        token = self._pending_token
        self._pending_token = ""
        if not token or token == self._saved_token:
            return
        try:
            credentials.save_token(token)
        except credentials.CredentialError as exc:
            self._notify(f"Conectado, mas não consegui guardar o token: {exc}", "warning")
            return
        self._saved_token = token
        self._refresh_saved_token_ui()
        self._notify(
            f"Token guardado nesta máquina ({credentials.protection_label()}).", "info"
        )

    # ------------------------------------------------------------ arquivos
    def _open_dialog(self, types: tuple[str, ...] = ()):
        if self._win is None:
            return None
        import webview as _wv

        result = self._win.create_file_dialog(
            _wv.OPEN_DIALOG, allow_multiple=False, file_types=types
        )
        if not result:
            return None
        return str(result[0])

    def _save_dialog(self, default_name: str, directory: Path, types: tuple[str, ...] = ()):
        if self._win is None:
            return None
        import webview as _wv

        result = self._win.create_file_dialog(
            _wv.SAVE_DIALOG,
            directory=str(directory),
            save_filename=default_name,
            file_types=types,
        )
        if not result:
            return None
        return str(result[0])

    @staticmethod
    def _open_local(path: str) -> None:
        if os.name == "nt":
            os.startfile(path)  # noqa: S606 - caminho vem dos relatorios do proprio app
        else:
            webbrowser.open(Path(path).as_uri())

    def open_reports_folder(self) -> None:
        pasta = reports.reports_dir()
        try:
            self._open_local(str(pasta))
        except OSError as exc:
            self._notify(f"Não foi possível abrir a pasta: {exc}", "error")

    def open_report(self, path: str) -> None:
        try:
            self._open_local(path)
        except OSError as exc:
            self._notify(f"Não foi possível abrir o relatório: {exc}", "error")

    def save_schema(self) -> None:
        destino = self._save_dialog(
            SNAPSHOT_FILENAME, writable_base() / "reports", ("JSON (*.json)",)
        )
        if not destino:
            return
        self._thread.submit("save_snapshot", destino)

    # ------------------------------------------------------------- modelos
    def download_template(self) -> None:
        snapshot = self._snapshot
        if snapshot is None:
            return
        sites = provision.site_names(snapshot)
        if not sites:
            self._notify("Não há sites no NetBox para montar a lista.", "warning")
            return
        destino = self._save_dialog(TEMPLATE_FILENAME, Path.home(), ("Excel (*.xlsx)",))
        if not destino:
            return
        roles = provision.reference_labels(snapshot, "device_roles")
        try:
            write_cam_template(Path(destino), sites=sites, roles=roles)
        except Exception as exc:
            self._notify(f"Não foi possível salvar o modelo: {exc}", "error")
            return
        self._notify(
            f"Modelo salvo com {len(FIXED_COLUMNS)} colunas, {len(sites)} sites e "
            f"{len(roles)} papéis nas listas suspensas.",
            "success",
        )

    def download_link_template(self) -> bool:
        """False = inventario ainda carregando; o JS continua em inventory_ready."""
        if self._snapshot is None:
            return False
        if self._snapshot.get("inventory_ready", True) and self._connected:
            self._download_link_template_now()
            return True
        self._ensure_inventory("download_link_template")
        return False

    def download_link_template_now(self) -> None:
        snapshot = self._snapshot
        if snapshot is None:
            return
        sites = provision.site_names(snapshot)
        if not sites:
            self._notify("Não há sites no NetBox para montar a lista.", "warning")
            return
        destino = self._save_dialog(TEMPLATE_LINKS_FILENAME, Path.home(), ("Excel (*.xlsx)",))
        if not destino:
            return
        papeis = provision.reference_labels(snapshot, "prefix_roles")
        devices = provision.device_names(snapshot)
        try:
            write_link_template(Path(destino), sites=sites, prefix_roles=papeis, devices=devices)
        except Exception as exc:
            self._notify(f"Não foi possível salvar o modelo de links: {exc}", "error")
            return
        self._notify(
            f"Modelo de links salvo: {len(sites)} sites, {len(papeis)} papéis de prefixo "
            f"e {len(devices)} devices nas listas suspensas.",
            "success",
        )

    # -------------------------------------------------------- abertura dos fluxos
    def open_import(self) -> bool:
        if self._snapshot is None:
            return False
        self._cam_sheet, self._cam_plan, self._cam_sheet_label = None, None, ""
        return True

    def open_link_import_now(self) -> bool:
        if self._snapshot is None:
            return False
        self._lnk_sheet, self._lnk_plan, self._lnk_sheet_label = None, None, ""
        return True

    def open_link_import(self) -> bool:
        if self._snapshot is None:
            return False
        if self._snapshot.get("inventory_ready", True) and self._connected:
            return self.open_link_import_now()
        self._ensure_inventory("open_link_import")
        return False

    def _ensure_inventory(self, action: str) -> None:
        snapshot = self._snapshot
        if snapshot is None:
            return
        if snapshot.get("inventory_ready", True):
            self._emit("inventory_ready", {"action": action})
            return
        self._pending_inventory_action = action
        self._emit("inventory_loading", {"loading": True})
        if not self._inventory_loading:
            self._notify(
                "Carregando o inventário de devices do NetBox antes de continuar…",
                "info", 8000,
            )
        self._start_inventory_load()

    def _start_inventory_load(self) -> None:
        if self._inventory_loading or not self._connected:
            return
        self._inventory_loading = True
        self._emit("inventory_loading", {"loading": True})
        self._thread.submit("load_device_inventory")

    def dialog_closed(self, kind: str) -> None:
        if self._snapshot is not None:
            self._populate(self._snapshot)

    # ------------------------------------------------------------ planilhas
    def pick_sheet(self, kind: str) -> dict | None:
        path = self._open_dialog(("Planilhas (*.xlsx;*.csv)",))
        if not path:
            return None
        return self._load_sheet(kind, path)

    def _load_sheet(self, kind: str, path: str) -> dict | None:
        snapshot = self._snapshot
        if snapshot is None:
            return None
        try:
            if kind == "cam":
                sheet = read_cam_file(
                    Path(path),
                    sites=provision.site_names(snapshot),
                    roles=provision.reference_labels(snapshot, "device_roles"),
                )
            else:
                sheet = read_link_file(
                    Path(path),
                    sites=provision.site_names(snapshot),
                    prefix_roles=provision.reference_labels(snapshot, "prefix_roles"),
                )
        except Exception as exc:
            self._emit("sheet_error", {"kind": kind, "message": str(exc)})
            return None

        label = (
            f"{Path(path).name}  ·  {len(sheet.valid_rows)} linhas válidas  ·  "
            f"{len(sheet.rows_with_errors)} com erro"
        )
        if kind == "cam":
            self._cam_sheet, self._cam_sheet_label = sheet, label
            self._rebuild_cam_plan()
            return cam_plan_view(sheet, self._cam_plan, label)
        self._lnk_sheet, self._lnk_sheet_label = sheet, label
        self._rebuild_lnk_plan()
        return lnk_plan_view(sheet, self._lnk_plan, label)

    def load_sheet_path(self, kind: str, path: str) -> dict | None:
        """Caminho direto (testes e automacao); a UI usa pick_sheet."""
        return self._load_sheet(kind, path)

    def _rebuild_cam_plan(self) -> None:
        if self._cam_sheet is None:
            self._cam_plan = None
            return
        self._cam_plan = import_plan.build_plan(self._cam_sheet, self._snapshot or {})

    def _rebuild_lnk_plan(self) -> None:
        if self._lnk_sheet is None:
            self._lnk_plan = None
            return
        self._lnk_plan = link_plan.build_plan(self._lnk_sheet, self._snapshot or {})

    # ------------------------------------------------------------ execucao
    def provision(self, kind: str) -> None:
        if kind != "cam" or self._cam_plan is None or not self._cam_plan.references:
            return
        self._thread.submit("provision_references", list(self._cam_plan.references))

    def start_import(self, kind: str) -> None:
        if kind == "cam":
            if self._cam_plan is None or not self._cam_plan.can_import:
                return
            self._thread.submit("run_import", self._cam_plan)
        else:
            if self._lnk_plan is None or not self._lnk_plan.can_import:
                return
            self._thread.submit("run_links_import", self._lnk_plan)

    def cancel_import(self, kind: str) -> None:
        self._session.cancel()

    # ------------------------------------------------------------ atualizacao
    def toast_action_clicked(self, toast_id: str) -> None:
        if toast_id != self._download_toast_id or self._download_release is None:
            return
        self._emit("toast_action", {"id": toast_id, "label": "Baixando...", "enabled": False})
        url = self._download_release.setup_url
        threading.Thread(
            target=self._downloader.download, args=(url,), name="update-download", daemon=True
        ).start()

    def toast_dismissed(self, toast_id: str) -> None:
        if toast_id == self._download_toast_id:
            self._download_toast_id = None
            self._download_release = None

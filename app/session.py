"""Sessao unica com o NetBox, executada em thread dedicada.

O `WebSession` e dono de um unico `NetBoxClient` (e da sua sessao HTTP): conectar,
descobrir o ambiente e importar acontecem todos na mesma thread e reusam a mesma
sessao - sem reconectar entre etapas.

Antes era um `QObject` com sinais Qt; agora e uma classe pura que emite eventos por
um sink (`_emit`), consumido pela ponte web (`app/web_api.py`) ou, nos testes, por
um coletor em memoria. A logica das operacoes nao mudou.

O worker nunca grava o token: ele existe so em memoria aqui. Quando o app guarda o
token entre execucoes, quem cuida disso e `app/credentials.py` (DPAPI no Windows,
chaveiro ou arquivo 0600 fora dele).
"""

from __future__ import annotations

import queue
import sys
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import import_plan, provision, reports  # noqa: E402
from app.netbox_client import NetBoxClient  # noqa: E402


def first_problem(snapshot: dict) -> str:
    """Mensagem curta para quando a descoberta nao conseguiu ler nada.

    Sem isso, a tela dizia "conectado" com tudo vazio (aconteceu de verdade com o
    certificado autoassinado).
    """
    errors = snapshot.get("errors", [])
    if not errors:
        return "Nao foi possivel ler nada do NetBox (sem detalhes)."
    extra = f" (e mais {len(errors) - 1} endpoints com o mesmo problema)" if len(errors) > 1 else ""
    return f"Nao foi possivel ler nada do NetBox. {errors[0]}{extra}"


class WebSession:
    """Operacoes de sessao/importacao, sem dependencia de interface.

    Os pedidos da UI chegam como chamadas diretas (a thread dedicada e de
    `SessionThread`); os resultados saem como eventos pelo sink. Nomes de evento:
    `connected`, `connect_failed`, `discovered`, `discover_failed`,
    `snapshot_saved`, `snapshot_failed`, `provision_done`, `provision_failed`,
    `progress`, `import_done`, `import_failed`, `links_progress`, `links_done`,
    `links_failed`, `discovery_progress`, `device_inventory_ready`, `log` e
    `disconnected` - os mesmos dos sinais Qt anteriores.
    """

    def __init__(self, emit: Callable[[str, Any], None] | None = None) -> None:
        self._emit_cb = emit
        # Sem sink (testes unitarios antigos), os eventos ficam registrados aqui.
        self.events: list[tuple[str, Any]] = []
        self._client: NetBoxClient | None = None
        self._snapshot: dict | None = None
        self._cancel = False

    def _emit(self, name: str, payload: Any = None) -> None:
        if self._emit_cb is not None:
            self._emit_cb(name, payload)
        else:
            self.events.append((name, payload))

    # ------------------------------------------------------------------ estado
    @property
    def client(self) -> NetBoxClient | None:
        return self._client

    @property
    def snapshot(self) -> dict | None:
        return self._snapshot

    # ------------------------------------------------------------------ acoes
    def _connect_and_discover(self, url: str, token: str, verify_tls: bool):
        client = NetBoxClient(url, token, verify_tls=verify_tls)
        try:
            snapshot = provision.discover(
                client,
                progress=lambda texto: self._emit("discovery_progress", texto),
                with_devices=False,
            )
        except Exception:
            client.close()
            raise
        return client, snapshot
    def connect_netbox(self, url: str, token: str, verify_tls: bool) -> None:
        try:
            client, snapshot = self._connect_and_discover(url, token, verify_tls)
        except Exception as exc:
            self._emit("connect_failed", str(exc))
            return

        # Certificado autoassinado (comum quando o acesso e por IP interno): tenta
        # uma vez aceitando o certificado. Fica registrado no snapshot que a
        # verificacao TLS ficou de fora - nunca escondemos isso.
        if provision.needs_tls_retry(snapshot, verify_tls):
            client.close()
            try:
                client, snapshot = self._connect_and_discover(url, token, False)
            except Exception as exc:
                self._emit("connect_failed", str(exc))
                return

        if not provision.has_environment(snapshot):
            client.close()
            self._emit("connect_failed", first_problem(snapshot))
            return

        self._client = client
        self._snapshot = snapshot
        self._emit("log",
            f"Conectado em {client.base_url} (autenticacao: {client.token_scheme})."
        )
        self._emit("connected", snapshot)
    def discover(self) -> None:
        client = self._client
        if client is None:
            self._emit("discover_failed", "Nao ha sessao conectada.")
            return
        anterior = self._snapshot or {}
        try:
            snapshot = provision.discover(
                client,
                progress=lambda texto: self._emit("discovery_progress", texto),
                with_devices=False,
            )
        except Exception as exc:
            self._emit("discover_failed", f"Falha ao consultar o ambiente: {exc}")
            return

        # O inventario de devices custa segundos e muda pouco: um "Atualizar" do
        # ambiente nao deve obrigar a baixa-lo de novo.
        if anterior.get("inventory_ready"):
            snapshot["objects"]["devices"] = anterior.get("objects", {}).get("devices", [])
            snapshot["inventory_ready"] = True
            if anterior.get("inventory_error"):
                snapshot["inventory_error"] = anterior["inventory_error"]

        self._snapshot = snapshot
        self._emit("discovered", snapshot)
    def load_device_inventory(self) -> None:
        """Busca o inventario de devices quando o fluxo de links precisa dele.

        Roda na thread da sessao, como todo o resto. A tela nao congela: o pedido
        e enfileirado e a barra lateral continua respondendo.
        """
        client = self._client
        snapshot = self._snapshot
        if client is None or snapshot is None:
            return
        if snapshot.get("inventory_ready"):
            self._emit("device_inventory_ready", snapshot)
            return
        provision.fetch_device_inventory(
            client, snapshot,
            progress=lambda texto: self._emit("discovery_progress", texto),
        )
        self._emit("device_inventory_ready", snapshot)
    def save_snapshot(self, path: str) -> None:
        snapshot = self._snapshot
        if snapshot is None:
            self._emit("snapshot_failed", "Nada para salvar: ambiente ainda nao consultado.")
            return
        try:
            destination = provision.save_snapshot(snapshot, path)
        except Exception as exc:
            self._emit("snapshot_failed", f"Nao foi possivel salvar o schema: {exc}")
            return
        self._emit("snapshot_saved", str(destination))
    def provision_references(self, references: list) -> None:
        """Cria as referencias que faltam. Fabricantes antes dos device-types."""
        client = self._client
        snapshot = self._snapshot
        if client is None or snapshot is None:
            self._emit("provision_failed", "Sessao desconectada. Conecte novamente.")
            return

        fabricantes = [ref for ref in references if ref.kind == "manufacturer"]
        tipos = [ref for ref in references if ref.kind == "device_type"]
        criados: list[dict] = []

        try:
            for ref in fabricantes:
                obj = provision.create_reference(client, ref.kind, dict(ref.payload))
                criados.append({"kind": ref.kind, "label": ref.label, "id": obj.get("id")})
            if fabricantes:
                provision.refresh_reference_objects(client, snapshot, ("manufacturers",))

            for ref in tipos:
                manufacturer_id = import_plan.find_object_id(
                    snapshot, "manufacturers", ref.manufacturer_name
                )
                if manufacturer_id is None:
                    self._emit("provision_failed",
                        f"Fabricante '{ref.manufacturer_name}' nao encontrado. "
                        "Crie-o antes de repetir."
                    )
                    return
                payload = dict(ref.payload)
                payload["manufacturer"] = manufacturer_id
                obj = provision.create_reference(client, ref.kind, payload)
                criados.append({"kind": ref.kind, "label": ref.label, "id": obj.get("id")})
            if tipos:
                provision.refresh_reference_objects(client, snapshot, ("device_types",))
        except Exception as exc:
            self._emit("provision_failed", f"Falha ao criar referencia: {exc}")
            return

        self._emit("provision_done", {"created": criados, "snapshot": snapshot})

    def _apply_network(
        self, client, device, device_id: int | None
    ) -> tuple[list[str], list[str]]:
        """Interface (com o MAC) -> IP vinculado -> primary_ip4.

        Roda **depois** do device existir: no NetBox o IP so se vincula a uma
        interface do device, entao a ordem importa.

        Cada passo e independente de proposito. O caso real: a interface ja existe
        (criada pelo template do device-type) e o PATCH do MAC falha por uma
        validacao que nao e nossa (PoE sem modo). Isso **nao** pode impedir o IP -
        o IP so precisa do id da interface, nao do MAC.

        Retorna (passos_concluidos, problemas).
        """
        partes: list[str] = []
        problemas: list[str] = []

        if device_id is None:
            return partes, ["device sem id; nao da para criar a interface."]

        interface_id = None
        try:
            status, interface_id = provision.upsert_interface(
                client,
                device_id,
                name=device.interface_name or provision.DEFAULT_INTERFACE_NAME,
                mac_address=device.mac,
            )
            partes.append(f"interface {status}")
        except Exception as exc:
            problemas.append(f"interface (MAC): {exc}")

        if interface_id is None:
            # O PATCH falhou, mas a interface existe: sem o id nao ha como vincular o IP.
            interface_id = self._existing_interface_id(client, device_id)
        if interface_id is None:
            problemas.append("IP nao criado: nao ha interface no device para vincular.")
            return partes, problemas

        if device.ip:
            ip_id = None
            try:
                ip_status, ip_id = provision.upsert_ip_address(
                    client,
                    device.ip,
                    interface_id,
                    custom_fields=device.ip_custom_fields,
                    description=device.name,
                )
                partes.append(f"ip {ip_status}")
            except Exception as exc:
                problemas.append(f"ip: {exc}")

            if ip_id is not None:
                try:
                    provision.set_primary_ip4(client, device_id, ip_id)
                    partes.append("primary_ip4 definido")
                except Exception as exc:
                    problemas.append(f"primary_ip4: {exc}")

        return partes, problemas

    @staticmethod
    def _existing_interface_id(client, device_id: int) -> int | None:
        try:
            existentes = client.fetch_all(
                provision.INTERFACE_ENDPOINT, params={"device_id": device_id}
            )
        except Exception:
            return None
        return existentes[0].get("id") if existentes else None
    def run_import(self, plan) -> None:
        """Executa o plano, device a device, gravando o relatorio no fim."""
        client = self._client
        if client is None:
            self._emit("import_failed", "Sessao desconectada. Conecte novamente.")
            return
        if not plan.can_import:
            self._emit("import_failed",
                "O plano ainda tem pendencias (referencias a criar ou linhas com erro)."
            )
            return

        self._cancel = False
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        devices = plan.ready_devices
        total = len(devices)

        linhas_log = [f"=== Importacao iniciada em {timestamp} ===", f"Devices: {total}"]
        resultados: list[dict] = []
        contagem = {"created": 0, "updated": 0, "exists": 0, "error": 0}
        contagem_avisos = 0
        cancelado = False

        for indice, device in enumerate(devices, start=1):
            if self._cancel:
                cancelado = True
                linhas_log.append("Execucao cancelada pelo usuario.")
                break

            request_id = ""
            avisos: list[str] = []
            try:
                status, object_id, request_id = provision.upsert_device(
                    client,
                    device.payload(),
                    changelog_message="Importacao via planilha de cameras",
                )
            except Exception as exc:
                status, object_id, message = "error", None, str(exc)
            else:
                message = "ok"
                if device.include_network:
                    partes, avisos = self._apply_network(client, device, object_id)
                    if partes:
                        message = ", ".join(partes)
                    if avisos:
                        # O device esta gravado: rede incompleta e aviso, nao erro.
                        message += " | aviso: " + " | ".join(avisos)

            contagem[status] = contagem.get(status, 0) + 1
            if avisos:
                contagem_avisos += 1
            resultados.append(
                {
                    "row_number": device.row_number,
                    "name": device.name,
                    "site": device.site,
                    "device_type": device.device_type_label,
                    "status": status,
                    "message": message,
                    "warnings": "; ".join(avisos),
                    "request_id": request_id,
                }
            )
            linhas_log.append(f"{status:<8} | {device.name} | {message}")
            self._emit("progress", {"index": indice, "total": total, "name": device.name, "status": status})

        # Alguns erros vao no resumo: assim a tela mostra a causa sem abrir o JSON.
        amostras_erro = [
            {"name": item["name"], "message": item["message"]}
            for item in resultados
            if item["status"] == "error"
        ][:3]
        amostras_aviso = [
            {"name": item["name"], "message": item["warnings"]}
            for item in resultados
            if item.get("warnings")
        ][:3]

        summary = {
            "timestamp": timestamp,
            "url": client.base_url,
            "api_version": client.api_version,
            "role": plan.options.role,
            "device_status": plan.options.status,
            "total": total,
            "processed": len(resultados),
            "created": contagem["created"],
            "updated": contagem["updated"],
            "exists": contagem["exists"],
            "errors": contagem["error"],
            "canceled": cancelado,
            "deferred": list(plan.deferred),
            # Registra os valores fixos enviados: nao podem ser invisiveis.
            "custom_fields": dict(plan.custom_fields_used),
            "warnings": contagem_avisos,
            "error_samples": amostras_erro,
            "warning_samples": amostras_aviso,
        }

        try:
            paths = reports.write_reports(timestamp, summary, resultados, linhas_log)
        except Exception as exc:
            self._emit("import_failed", f"Falha ao salvar os relatorios: {exc}")
            return

        summary["report_paths"] = {key: str(value) for key, value in paths.items()}
        # Resultado por linha para a tela de resumo: o relatorio ja foi gravado,
        # entao isso nao altera o arquivo nem o contrato dele.
        summary["results"] = resultados
        self._emit("import_done", summary)

    def _ensure_device(self, client, row) -> tuple[dict | None, str, list[str]]:
        """Device da linha: acha no site ou **cria** (com fabricante e device-type).

        Retorna (device, o que foi criado, problemas). Criar aqui e o que permite
        uma planilha so: o roteador do site nasce junto com o link, no site da linha.
        """
        try:
            device = provision.device_by_name(client, row.device, row.site_id)
        except Exception as exc:
            return None, "", [f"device '{row.device}': {exc}"]
        if device is not None:
            return device, "", []

        if not row.vendor or not row.model:
            return (
                None,
                "",
                [
                    f"device '{row.device}' nao existe e a linha nao traz Fabricante e "
                    "Modelo para cria-lo."
                ],
            )

        snapshot = self._snapshot or {}
        passos: list[str] = []
        try:
            manufacturer_id = row.manufacturer_id
            if manufacturer_id is None:
                criado = provision.create_reference(
                    client,
                    "manufacturer",
                    {"name": row.vendor, "slug": import_plan.slugify(row.vendor)},
                )
                manufacturer_id = criado.get("id")
                provision.refresh_reference_objects(client, snapshot, ("manufacturers",))
                passos.append(f"fabricante '{row.vendor}'")

            device_type_id = row.device_type_id
            if device_type_id is None:
                criado = provision.create_reference(
                    client,
                    "device_type",
                    {
                        "model": row.model,
                        "slug": import_plan.slugify(f"{row.vendor} {row.model}"),
                        "manufacturer": manufacturer_id,
                    },
                )
                device_type_id = criado.get("id")
                provision.refresh_reference_objects(client, snapshot, ("device_types",))
                passos.append(f"device-type '{row.vendor} {row.model}'")

            criado = client.create(
                provision.DEVICE_ENDPOINT, row.device_payload(device_type_id)
            )
            passos.append(f"device '{row.device}'")
        except Exception as exc:
            return None, "", passos + [f"criacao do device: {exc}"]
        return criado, ", ".join(passos), []

    def _apply_link(
        self, client, plan, row, processados: set[str]
    ) -> tuple[str, str, list[str], str, bool]:
        """Executa uma linha de link: device -> prefixos -> interface -> IP.

        O status da linha e o do **IP** (o endereco do link). Prefixo que falha vira
        aviso, como no importador de cameras: um prefixo sem permissao nao pode
        impedir o registro do endereco, e o aviso aparece na tela e no relatorio.
        """
        partes: list[str] = []
        avisos: list[str] = []
        request_id = ""

        device, criado, problemas = self._ensure_device(client, row)
        if device is None:
            return "error", " | ".join(problemas) or f"device '{row.device}'", avisos, "", False
        if criado:
            partes.append(f"criado: {criado}")
        device_criado = bool(criado)

        site_do_device = (device.get("site") or {}).get("id")
        if row.site_id is not None and site_do_device is not None and site_do_device != row.site_id:
            # Sem isso, o prefixo iria para um site e o IP para o device de outro.
            return (
                "error",
                f"device '{row.device}' existe, mas em outro site "
                f"(a linha pede o site '{row.site}').",
                avisos,
                "",
                device_criado,
            )

        for rotulo, payload in (
            ("prefixo", row.public_prefix_payload(plan.scope_field)),
            ("prefixo", row.lan_prefix_payload(plan.scope_field)),
        ):
            if payload is None:
                continue
            chave = str(payload.get("prefix") or "")
            if chave in processados:
                # O mesmo bloco em duas linhas (dois links do mesmo site): quem manda
                # e a primeira linha. Sem isso, cada linha reescreveria a descricao do
                # mesmo prefixo e a importacao nunca convergiria.
                partes.append(f"prefixo {chave} mantido (ja processado nesta execucao)")
                continue
            try:
                status, _prefixo_id, request_id = provision.upsert_prefix(
                    client,
                    payload,
                    changelog_message="Importacao de links via planilha",
                )
            except Exception as exc:
                # Nao marca como processado: se outra linha usa o mesmo bloco, ela
                # ainda pode conseguir grava-lo.
                avisos.append(f"{rotulo} {chave}: {exc}")
                continue
            processados.add(chave)
            partes.append(f"{rotulo} {chave} {status}")

        try:
            status, interface_id = provision.upsert_named_interface(
                client, device["id"], row.interface
            )
            partes.append(f"interface {row.interface} {status}")
        except Exception as exc:
            avisos.append(f"interface {row.interface}: {exc}")
            interface_id = None

        if interface_id is None:
            interface_id = self._existing_interface_id_by_name(
                client, device["id"], row.interface
            )
        if interface_id is None:
            return (
                "error",
                "IP nao criado: o device nao tem a interface "
                f"'{row.interface}' e nao foi possivel criar.",
                avisos,
                request_id,
                device_criado,
            )

        try:
            status, ip_id = provision.upsert_ip_address(
                client,
                row.link_ip,
                interface_id,
                custom_fields=row.ip_custom_fields,
                description=row.ip_description(),
            )
            partes.append(f"ip {row.link_ip} {status}")
        except Exception as exc:
            return "error", f"ip {row.link_ip}: {exc}", avisos, request_id, device_criado

        if ip_id is not None:
            try:
                if provision.set_primary_ip4_if_empty(client, device, ip_id):
                    partes.append("primary_ip4 definido")
                elif device.get("primary_ip4"):
                    # Nao sobrescrevemos: o primario do roteador costuma ser o IP de
                    # gerencia. Fica registrado para nao parecer que o app esqueceu.
                    partes.append("primary_ip4 mantido (o device ja tinha um)")
            except Exception as exc:
                avisos.append(f"primary_ip4: {exc}")

        return status, ", ".join(partes), avisos, request_id, device_criado

    @staticmethod
    def _existing_interface_id_by_name(client, device_id: int, name: str) -> int | None:
        try:
            existentes = client.fetch_all(
                provision.INTERFACE_ENDPOINT, params={"device_id": device_id, "name": name}
            )
        except Exception:
            return None
        for item in existentes:
            if str(item.get("name") or "").casefold() == (name or "").casefold():
                return item.get("id")
        return None
    def run_links_import(self, plan) -> None:
        """Executa o plano de links, linha a linha, gravando o relatorio no fim."""
        client = self._client
        if client is None:
            self._emit("links_failed", "Sessao desconectada. Conecte novamente.")
            return
        if not plan.can_import:
            self._emit("links_failed",
                "O plano de links ainda tem pendencias (linhas com erro ou campo "
                "obrigatorio do NetBox sem valor)."
            )
            return

        self._cancel = False
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        rows = plan.ready_rows
        total = len(rows)

        linhas_log = [f"=== Importacao de links iniciada em {timestamp} ===", f"Links: {total}"]
        resultados: list[dict] = []
        contagem = {"created": 0, "updated": 0, "exists": 0, "error": 0}
        contagem_avisos = 0
        cancelado = False
        devices_criados = 0
        processados: set[str] = set()

        for indice, row in enumerate(rows, start=1):
            if self._cancel:
                cancelado = True
                linhas_log.append("Execucao cancelada pelo usuario.")
                break

            try:
                status, message, avisos, request_id, device_criado = self._apply_link(
                    client, plan, row, processados
                )
            except Exception as exc:  # rede caiu no meio: nao perde o relatorio
                status, message, avisos, request_id, device_criado = "error", str(exc), [], "", False

            if avisos:
                message += " | aviso: " + " | ".join(avisos)
                contagem_avisos += 1
            contagem[status] = contagem.get(status, 0) + 1

            resultados.append(
                {
                    "row_number": row.row_number,
                    "site": row.site,
                    "device": row.device,
                    "public_block": row.public_block,
                    "link_ip": row.link_ip,
                    "status": status,
                    "message": message,
                    "warnings": "; ".join(avisos),
                    "request_id": request_id,
                    "device_created": device_criado,
                }
            )
            if device_criado:
                devices_criados += 1
            linhas_log.append(
                f"{status:<8} | {row.site} | {row.link_ip} | {message}"
            )
            self._emit(
                "links_progress",
                {"index": indice, "total": total, "name": f"{row.device} {row.link_ip}", "status": status},
            )

        amostras_erro = [
            {"name": f"{item['site']} ({item['link_ip']})", "message": item["message"]}
            for item in resultados
            if item["status"] == "error"
        ][:3]
        amostras_aviso = [
            {"name": f"{item['site']} ({item['link_ip']})", "message": item["warnings"]}
            for item in resultados
            if item.get("warnings")
        ][:3]

        summary = {
            "timestamp": timestamp,
            "kind": "links",
            "url": client.base_url,
            "api_version": client.api_version,
            "total": total,
            "processed": len(resultados),
            "created": contagem["created"],
            "updated": contagem["updated"],
            "exists": contagem["exists"],
            "errors": contagem["error"],
            "canceled": cancelado,
            "warnings": contagem_avisos,
            "prefixes": plan.prefix_count,
            "devices_created": devices_criados,
            "deduced_ips": sum(1 for row in rows if row.link_ip_deduced),
            # Registra os valores fixos enviados: nao podem ser invisiveis.
            "custom_fields": dict(plan.custom_fields_used),
            "error_samples": amostras_erro,
            "warning_samples": amostras_aviso,
        }

        try:
            paths = reports.write_reports(
                timestamp,
                summary,
                resultados,
                linhas_log,
                prefix=reports.LINK_PREFIX,
                fieldnames=reports.LINK_RESULT_FIELDS,
            )
        except Exception as exc:
            self._emit("links_failed", f"Falha ao salvar os relatorios: {exc}")
            return

        summary["report_paths"] = {key: str(value) for key, value in paths.items()}
        summary["results"] = resultados
        self._emit("links_done", summary)

    def cancel(self) -> None:
        self._cancel = True

    def logout(self) -> None:
        if self._client is not None:
            self._client.close()
        self._client = None
        self._snapshot = None
        self._emit("disconnected")


# Nome antigo (QObject/Sinais): mantido como alias para nao obrigar quem ja
# importa `SessionWorker` a mudar junto. O codigo novo usa `WebSession`.
SessionWorker = WebSession


class SessionThread:
    """Thread dedicada da sessao, com fila de pedidos (o lugar do QThread).

    A UI chama `submit(metodo, *args)` e segue; os metodos rodam um de cada vez,
    na mesma thread e sobre o mesmo `WebSession` - exatamente a conexao
    enfileirada que os sinais Qt garantiam.
    """

    def __init__(self, session: WebSession) -> None:
        self._session = session
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._loop, name="netbox-session", daemon=True)
        self._thread.start()

    def submit(self, method: str, *args: Any) -> None:
        self._queue.put((method, args, None))

    def _loop(self) -> None:
        while True:
            item = self._queue.get()
            try:
                if item is None:
                    return
                method, args, done = item
                try:
                    getattr(self._session, method)(*args)
                except Exception as exc:  # ultimo recurso: nunca matar a thread calado
                    self._session._emit("log", f"Erro na thread da sessao ({method}): {exc}")
                finally:
                    if done is not None:
                        done.set()
            finally:
                self._queue.task_done()

    def submit_sync(self, method: str, *args: Any, timeout: float = 30.0) -> bool:
        """Enfileira e espera terminar (testes e encerramento ordenado)."""
        done = threading.Event()
        self._queue.put((method, args, done))
        return done.wait(timeout)

    def stop(self) -> None:
        self._queue.put(None)
        self._thread.join(timeout=5)

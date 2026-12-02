"""Runtime assembly. One object that owns every subsystem for one tenant.

This is the composition root. Everything else takes its dependencies explicitly,
which is what makes the components individually testable and individually
replaceable. Swap the vector store, swap the provider, swap the connector set, the
rest of the system does not notice.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .accounts import AccountStore, DraftStore
from .config import Settings, load_settings
from .governance import ApprovalStore, AuditLog, AutonomyEngine, Principal, SecretStore
from .integrations import ConnectorRegistry, GenericRESTConnector, LocalCSVConnector
from .memory import MemoryManager
from .models import ModelRouter, ProviderRegistry
from .rag import Embedder, Ingestor, Retriever, VectorStore
from .rag.rerank import HeuristicReranker, LLMReranker
from .store import connect
from .tools import build_default_registry
from .util.log import get_logger

log = get_logger("runtime")


class AgentRuntime:
    def __init__(self, settings: Settings | None = None, db_path: str | Path | None = None):
        self.settings = settings or load_settings()
        self.tenant_id = self.settings.tenant_id

        self.secrets = SecretStore(env_file=Path.cwd() / ".env")
        self.conn = connect(db_path or self.settings.db_path())

        self.audit = AuditLog(self.conn)
        self.approvals = ApprovalStore(self.conn)
        self.autonomy = AutonomyEngine(self.settings.autonomy, self.settings.autonomy_level)

        self.providers = ProviderRegistry(self.settings.models)
        self.router = ModelRouter(self.settings.models, self.providers)
        self.router._allowed_regions = lambda: self.settings.agent.get("privacy", {}).get("allowed_model_regions", [])  # type: ignore[method-assign]

        self.vectors = VectorStore(self.conn)
        self.embedder = Embedder(self.router, self.conn, model_tag=self._embedding_tag())
        reranker = LLMReranker(self.router) if self._has_remote_model() else HeuristicReranker()
        self.retriever = Retriever(self.vectors, self.embedder, reranker=reranker)
        self.ingestor = Ingestor(
            self.vectors, self.embedder, tenant_id=self.tenant_id, audit=self.audit,
            pii_mode=self.settings.agent.get("knowledge", {}).get("pii_mode", "detect"),
        )

        self.memory = MemoryManager(
            self.conn, self.tenant_id, audit=self.audit,
            retention_days=int(self.settings.agent.get("knowledge", {}).get("retention_days", 1095)),
        )
        self.accounts = AccountStore(self.conn, self.tenant_id)
        self.opportunities: list[dict] = self._load_opportunities()
        self.drafts = DraftStore(self.conn, self.tenant_id)
        self.connectors = self._build_connectors()
        self.tools = build_default_registry(self)

        self.health_weights = self.settings.health_weights
        self.principal = Principal(id="agent", tenant_id=self.tenant_id, roles=["agent"], is_human=False)

    # ------------------------------------------------------------------ setup
    def _embedding_tag(self) -> str:
        targets = self.settings.models.get("routing", {}).get("tasks", {}).get("embedding", {}).get("targets", [])
        return targets[0] if targets else "default"

    def _has_remote_model(self) -> bool:
        return any(p not in ("echo",) for p in self.providers.configured())

    def _build_connectors(self) -> ConnectorRegistry:
        reg = ConnectorRegistry()
        for name, conf in (self.settings.integrations.get("connectors") or {}).items():
            if not conf.get("enabled"):
                continue
            try:
                if conf.get("kind") == "file":
                    c = LocalCSVConnector(conf, self.secrets)
                    c.name = name
                    reg.register(c)
                elif conf.get("kind") == "custom":
                    c = GenericRESTConnector(conf, self.secrets)
                    c.name = name
                    reg.register(c)
                else:
                    log.info("connector '%s' is enabled but has no adapter yet, see docs/INTEGRATIONS.md", name)
            except Exception as e:  # noqa: BLE001
                log.error("failed to build connector '%s': %s", name, str(e)[:160])
        return reg

    def _load_opportunities(self) -> list[dict]:
        """Open opportunities. The lifecycle starts before the contract exists."""
        import json
        from pathlib import Path as _P

        path = _P(self.settings.data_dir) / "samples" / "opportunities.json"
        if not path.exists():
            return []
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            log.error("could not load opportunities: %s", str(e)[:160])
            return []

    # ------------------------------------------------------------------ sync
    def sync_accounts(self) -> int:
        total = 0
        for name in self.connectors.names():
            connector = self.connectors.get(name)
            try:
                for record in connector.fetch_accounts():
                    self.accounts.upsert(record)
                    total += 1
            except NotImplementedError:
                continue
            except Exception as e:  # noqa: BLE001
                log.error("account sync failed for '%s': %s", name, str(e)[:200])
        if total:
            self.audit.record(tenant_id=self.tenant_id, actor="sync", event_type="account_sync",
                              outcome="success", detail={"records": total})
        return total

    def sync_documents(self) -> int:
        total = 0
        for name in self.connectors.names():
            connector = self.connectors.get(name)
            try:
                for doc in connector.fetch_documents():
                    self.ingestor.ingest_text(
                        doc["text"], source=doc.get("source", name), account_id=doc.get("account_id")
                    )
                    total += 1
            except NotImplementedError:
                continue
            except Exception as e:  # noqa: BLE001
                log.error("document sync failed for '%s': %s", name, str(e)[:200])
        return total

    def refresh_health(self) -> dict[str, Any]:
        from .domain import compute_health

        bands: dict[str, int] = {}
        for acct in self.accounts.all():
            h = compute_health(acct, self.health_weights)
            self.accounts.record_health(acct["account_id"], h)
            bands[h.band] = bands.get(h.band, 0) + 1
        return bands

    def status(self) -> dict[str, Any]:
        return {
            "tenant": self.tenant_id,
            "agent_name": self.settings.agent_name,
            "autonomy_level": self.settings.autonomy_level,
            "accounts": self.accounts.count(),
            "knowledge": self.vectors.stats(self.tenant_id),
            "providers_configured": self.providers.configured(),
            "connectors": self.connectors.names(),
            "tools": len(self.tools.names()),
            "pending_approvals": len(self.approvals.pending(self.tenant_id)),
            "spend": self.router.spend_summary(),
        }

    def close(self) -> None:
        self.conn.close()

"""Role based access control with least privilege defaults.

Scopes are strings of the form `resource:action` with optional wildcards. A role is
a set of scopes. A principal has roles, a tenant and optionally an account allowlist,
which is how a pooled CSM is restricted to their own book of business.
"""
from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field

ROLE_SCOPES: dict[str, set[str]] = {
    "viewer": {"account:read", "knowledge:read", "health:read", "report:read"},
    "csm": {
        "account:read", "account:annotate", "knowledge:read", "knowledge:write",
        "health:read", "report:read", "report:create", "task:create",
        "draft:create", "playbook:run", "approval:request", "commercial:read",
    },
    "support_agent": {
        "account:read", "ticket:read", "ticket:comment_internal", "knowledge:read", "approval:request",
    },
    "renewal_manager": {
        "account:read", "commercial:read", "commercial:propose", "report:create",
        "approval:request", "approval:decide:commercial",
    },
    "cs_leader": {
        "account:*", "report:*", "health:*", "knowledge:*", "playbook:*",
        "approval:decide:*", "policy:read", "audit:read",
    },
    "admin": {"*"},
    "security_admin": {"policy:*", "audit:*", "integration:*", "secret:rotate", "approval:decide:security_sensitive"},
    "agent": {  # the agent's own principal, deliberately narrow
        # commercial:read is included because renewal forecasting is a core read path.
        # commercial:propose is deliberately absent: proposing terms is a human act.
        "account:read", "knowledge:read", "health:read", "commercial:read",
        "draft:create", "report:create", "approval:request", "playbook:run",
    },
}


@dataclass
class Principal:
    id: str
    tenant_id: str
    roles: list[str] = field(default_factory=list)
    account_allowlist: list[str] | None = None   # None means all accounts in tenant
    is_human: bool = True

    @property
    def scopes(self) -> set[str]:
        out: set[str] = set()
        for role in self.roles:
            out |= ROLE_SCOPES.get(role, set())
        return out


class RBAC:
    @staticmethod
    def allows(principal: Principal, scope: str) -> bool:
        return any(fnmatch.fnmatch(scope, granted) for granted in principal.scopes)

    @staticmethod
    def check(principal: Principal, scope: str) -> None:
        if not RBAC.allows(principal, scope):
            raise PermissionError(
                f"principal '{principal.id}' lacks scope '{scope}' (roles: {', '.join(principal.roles) or 'none'})"
            )

    @staticmethod
    def can_access_account(principal: Principal, tenant_id: str, account_id: str) -> bool:
        if principal.tenant_id != tenant_id:
            return False
        if principal.account_allowlist is None:
            return True
        return account_id in principal.account_allowlist

    @staticmethod
    def assert_account(principal: Principal, tenant_id: str, account_id: str) -> None:
        if not RBAC.can_access_account(principal, tenant_id, account_id):
            raise PermissionError(f"principal '{principal.id}' may not access account '{account_id}'")

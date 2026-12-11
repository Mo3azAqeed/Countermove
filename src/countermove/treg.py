"""The one place this product talks to treg.

Two clients with the same interface:
- TregClient: live HTTP (POST {base}/call/<endpoint-id>), org-scoped token in X-Treg-Token,
  every call tagged with the customer (X-Treg-Meta) and capped (X-Treg-Route-Max-Cost).
- ReplayClient: answers from saved responses in a folder, for tests and demos at zero cost.

Every call is written to a ledger (endpoint, params, cost, call id) so we can bill customers
and replay any answer later.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class CallResult:
    endpoint_id: str
    params: dict
    status: int
    body: object
    cost_usd: float = 0.0
    call_id: str | None = None

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300 and self.status != 204 and self.body not in (None, "", {})


@dataclass
class Ledger:
    calls: list[CallResult] = field(default_factory=list)

    @property
    def total_usd(self) -> float:
        return round(sum(c.cost_usd for c in self.calls), 6)


class BudgetExceeded(RuntimeError):
    pass


class TregClient:
    def __init__(self, token: str | None = None, base: str | None = None,
                 customer: str = "dev", budget_usd: float = 1.0, max_cost_per_call: float = 0.05):
        self.token = token or os.environ.get("TREG_TOKEN")
        if not self.token:
            raise RuntimeError("TREG_TOKEN is not set (mint an org-scoped token: treg org agent-new <name>)")
        self.base = (base or os.environ.get("TREG_URL") or "https://treg.to").rstrip("/")
        self.customer = re.sub(r"[^A-Za-z0-9._:-]", "-", customer)[:128]
        self.budget_usd = budget_usd
        self.max_cost_per_call = max_cost_per_call
        self.ledger = Ledger()

    def call(self, endpoint_id: str, params: dict, prefer: str | None = None) -> CallResult:
        if self.ledger.total_usd + self.max_cost_per_call > self.budget_usd:
            raise BudgetExceeded(f"budget ${self.budget_usd} reached (spent ${self.ledger.total_usd})")
        headers = {
            "X-Treg-Token": self.token,
            "X-Treg-Meta": f"customer={self.customer}",
            "X-Treg-Route-Max-Cost": str(self.max_cost_per_call),
            "Content-Type": "application/json",
        }
        if prefer:
            headers["X-Treg-Route-Prefer"] = prefer
        req = urllib.request.Request(f"{self.base}/call/{endpoint_id}",
                                     data=json.dumps(params).encode(), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                status, raw, h = r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            status, raw, h = e.code, e.read(), e.headers
        try:
            body = json.loads(raw) if raw else None
        except ValueError:
            body = raw.decode(errors="replace")
        res = CallResult(endpoint_id, params, status, body,
                         cost_usd=int(h.get("X-Treg-Cost-Micro") or 0) / 1e6,
                         call_id=h.get("X-Treg-Call-Id"))
        self.ledger.calls.append(res)
        return res


def fixture_key(endpoint_id: str, params: dict) -> str:
    vals = "_".join(re.sub(r"\W", "", str(v))[:24] for v in params.values())
    return f"{endpoint_id}__{vals}"


class ReplayClient:
    """Serves saved answers. A request with no saved answer comes back as a 404 miss, never a guess."""

    def __init__(self, folder: str | Path):
        self.folder = Path(folder)
        self.ledger = Ledger()

    def call(self, endpoint_id: str, params: dict, prefer: str | None = None) -> CallResult:
        p = self.folder / f"{fixture_key(endpoint_id, params)}.json"
        if not p.exists():
            res = CallResult(endpoint_id, params, 404, None)
        else:
            d = json.loads(p.read_text())
            res = CallResult(endpoint_id, params, d.get("status") or 200, d.get("body"),
                             cost_usd=d.get("cost_usd") or 0.0, call_id=d.get("call_id"))
        self.ledger.calls.append(res)
        return res


class RecordingClient:
    """Wraps a live client and saves every answer as a fixture, so any run can be replayed."""

    def __init__(self, inner: TregClient, folder: str | Path):
        self.inner, self.folder = inner, Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.ledger = inner.ledger

    def call(self, endpoint_id: str, params: dict, prefer: str | None = None) -> CallResult:
        res = self.inner.call(endpoint_id, params, prefer)
        (self.folder / f"{fixture_key(endpoint_id, params)}.json").write_text(json.dumps(
            {"endpoint_id": endpoint_id, "params": params, "status": res.status,
             "cost_usd": res.cost_usd, "call_id": res.call_id, "body": res.body}, indent=1))
        return res

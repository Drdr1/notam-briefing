"""Human approval for anything the assistant wants to send.

The assistant can only *propose*. A proposal is released when a named person approves
it, and release refuses anything that is not approved.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


class NotApproved(RuntimeError):
    pass


@dataclass
class Proposal:
    id: int
    kind: str
    title: str
    body: str
    cites: list[str]
    status: str = "pending"          # pending, approved, rejected, released
    decided_by: str | None = None
    decided_at: datetime | None = None
    log: list[str] = field(default_factory=list)


class ApprovalQueue:
    def __init__(self) -> None:
        self._items: dict[int, Proposal] = {}

    def propose(self, kind: str, title: str, body: str, cites: list[str]) -> Proposal:
        p = Proposal(len(self._items) + 1, kind, title, body, list(cites))
        p.log.append("proposed by assistant")
        self._items[p.id] = p
        return p

    def pending(self) -> list[Proposal]:
        return [p for p in self._items.values() if p.status == "pending"]

    def get(self, proposal_id: int) -> Proposal:
        return self._items[proposal_id]

    def decide(self, proposal_id: int, approve: bool, by: str) -> Proposal:
        p = self._items[proposal_id]
        if p.status != "pending":
            raise ValueError(f"proposal {proposal_id} was already {p.status}")
        if not by.strip():
            raise ValueError("a decision needs the name of the person making it")
        p.status = "approved" if approve else "rejected"
        p.decided_by, p.decided_at = by, datetime.now(timezone.utc)
        p.log.append(f"{p.status} by {by}")
        return p

    def release(self, proposal_id: int, send) -> Proposal:
        """Call `send(proposal)` only if a person approved it."""
        p = self._items[proposal_id]
        if p.status != "approved":
            raise NotApproved(f"proposal {proposal_id} is {p.status}, not approved")
        send(p)
        p.status = "released"
        p.log.append("released")
        return p

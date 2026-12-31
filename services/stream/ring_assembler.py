"""Pseudonymous cross-bank alert graph and time-windowed ring assembly."""

from __future__ import annotations

import hashlib
import math
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AlertNode:
    """Flagged or monitored pseudonymous account node in the alert graph."""

    token: str
    bank_id: str
    score: float
    flagged: bool
    last_seen_sec: int


@dataclass
class AlertEdge:
    """Directed transaction edge in the alert graph."""

    src_token: str
    dst_token: str
    src_bank: str
    dst_bank: str
    amount: float
    timestamp_sec: int
    currency: str = "US Dollar"
    payment_format: str = "Wire"


@dataclass
class RingCandidate:
    """Assembled cross-bank mule-ring candidate."""

    ring_id: str
    accounts: list[str]
    banks: list[str]
    edges: list[dict[str, Any]]
    max_score: float
    mean_score: float
    ring_score: float
    amount_at_risk: float
    first_seen_sec: int
    last_seen_sec: int
    node_scores: dict[str, float] = field(default_factory=dict)
    node_banks: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize ring candidate to JSON-safe dict."""
        return {
            "ring_id": self.ring_id,
            "accounts": self.accounts,
            "banks": self.banks,
            "num_accounts": len(self.accounts),
            "num_banks": len(self.banks),
            "edges": self.edges,
            "max_score": self.max_score,
            "mean_score": self.mean_score,
            "ring_score": self.ring_score,
            "amount_at_risk": self.amount_at_risk,
            "first_seen_sec": self.first_seen_sec,
            "last_seen_sec": self.last_seen_sec,
            "node_scores": self.node_scores,
            "node_banks": self.node_banks,
        }


class RingAssembler:
    """Maintains a sliding-window pseudonymous alert graph and detects cross-bank rings."""

    def __init__(
        self,
        threshold: float = 0.5,
        window_seconds: int = 3600,
        min_banks: int = 2,
        min_accounts: int = 3,
    ) -> None:
        self.threshold = threshold
        self.window_seconds = window_seconds
        self.min_banks = min_banks
        self.min_accounts = min_accounts
        self.nodes: dict[str, AlertNode] = {}
        self.edges: list[AlertEdge] = []
        self.adj: dict[str, list[AlertEdge]] = defaultdict(list)
        self.rings: dict[str, RingCandidate] = {}

    def set_threshold(self, threshold: float) -> None:
        """Update flagging threshold and refresh node flagged states."""
        self.threshold = threshold
        for node in self.nodes.values():
            node.flagged = node.score >= threshold

    def _prune_old_edges(self, current_ts: int) -> None:
        cutoff = current_ts - self.window_seconds
        if not self.edges or self.edges[0].timestamp_sec >= cutoff:
            return
        self.edges = [e for e in self.edges if e.timestamp_sec >= cutoff]
        new_adj: dict[str, list[AlertEdge]] = defaultdict(list)
        for e in self.edges:
            new_adj[e.src_token].append(e)
            new_adj[e.dst_token].append(e)
        self.adj = new_adj

    def ingest_event(
        self,
        src_token: str,
        dst_token: str,
        src_bank: str,
        dst_bank: str,
        src_score: float,
        dst_score: float,
        amount: float,
        timestamp_sec: int,
        currency: str = "US Dollar",
        payment_format: str = "Wire",
    ) -> RingCandidate | None:
        """Update alert graph with one scored transaction and return a RingCandidate if triggered."""
        self.nodes[src_token] = AlertNode(
            token=src_token,
            bank_id=src_bank,
            score=src_score,
            flagged=src_score >= self.threshold,
            last_seen_sec=timestamp_sec,
        )
        self.nodes[dst_token] = AlertNode(
            token=dst_token,
            bank_id=dst_bank,
            score=dst_score,
            flagged=dst_score >= self.threshold,
            last_seen_sec=timestamp_sec,
        )

        edge = AlertEdge(
            src_token=src_token,
            dst_token=dst_token,
            src_bank=src_bank,
            dst_bank=dst_bank,
            amount=amount,
            timestamp_sec=timestamp_sec,
            currency=currency,
            payment_format=payment_format,
        )
        self.edges.append(edge)
        self.adj[src_token].append(edge)
        self.adj[dst_token].append(edge)
        self._prune_old_edges(timestamp_sec)

        # Check weakly connected component of flagged nodes starting from src or dst
        start = src_token if self.nodes[src_token].flagged else (dst_token if self.nodes[dst_token].flagged else None)
        if start is None:
            return None

        visited: set[str] = {start}
        q: deque[str] = deque([start])
        comp_edges: list[AlertEdge] = []
        seen_edge_ids: set[int] = set()

        while q:
            cur = q.popleft()
            for e in self.adj.get(cur, []):
                other = e.dst_token if e.src_token == cur else e.src_token
                other_node = self.nodes.get(other)
                if other_node is not None and other_node.flagged:
                    if id(e) not in seen_edge_ids:
                        seen_edge_ids.add(id(e))
                        comp_edges.append(e)
                    if other not in visited:
                        visited.add(other)
                        q.append(other)

        if len(visited) < self.min_accounts:
            return None

        banks = sorted({self.nodes[t].bank_id for t in visited})
        if len(banks) < self.min_banks:
            return None

        sorted_accounts = sorted(visited)
        ring_hash = hashlib.sha256("|".join(sorted_accounts).encode("utf-8")).hexdigest()[:10]
        ring_id = f"ring_{ring_hash}"

        scores = [self.nodes[t].score for t in sorted_accounts]
        max_s = float(max(scores))
        mean_s = float(sum(scores) / len(scores))
        amt_risk = float(sum(e.amount for e in comp_edges))
        ts_list = [e.timestamp_sec for e in comp_edges] or [timestamp_sec]
        span = max(max(ts_list) - min(ts_list), 1)
        speed_factor = min(3600.0 / float(span), 1.0)

        ring_score = (
            0.40 * max_s
            + 0.25 * mean_s
            + 0.15 * min(len(banks) / 4.0, 1.0)
            + 0.10 * min(math.log1p(amt_risk) / 15.0, 1.0)
            + 0.10 * speed_factor
        )

        edge_dicts = [
            {
                "src_token": e.src_token,
                "dst_token": e.dst_token,
                "src_bank": e.src_bank,
                "dst_bank": e.dst_bank,
                "amount": e.amount,
                "timestamp_sec": e.timestamp_sec,
                "currency": e.currency,
                "payment_format": e.payment_format,
            }
            for e in sorted(comp_edges, key=lambda x: x.timestamp_sec)
        ]

        cand = RingCandidate(
            ring_id=ring_id,
            accounts=sorted_accounts,
            banks=banks,
            edges=edge_dicts,
            max_score=max_s,
            mean_score=mean_s,
            ring_score=float(ring_score),
            amount_at_risk=amt_risk,
            first_seen_sec=min(ts_list),
            last_seen_sec=max(ts_list),
            node_scores={t: self.nodes[t].score for t in sorted_accounts},
            node_banks={t: self.nodes[t].bank_id for t in sorted_accounts},
        )
        self.rings[ring_id] = cand
        return cand

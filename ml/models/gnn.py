"""Switchable 2-layer GraphSAGE / GAT model for RingRadar node classification."""

from __future__ import annotations

import torch.nn.functional as fn
from torch import Tensor, nn
from torch_geometric.nn import GATConv, SAGEConv


class RingRadarGNN(nn.Module):
    """2-layer GraphSAGE or GAT with optional cross-bank message injection."""

    def __init__(
        self,
        in_dim: int,
        hidden_dim: int = 64,
        model_type: str = "graphsage",
        dropout: float = 0.2,
    ) -> None:
        super().__init__()
        self.model_type = model_type.lower()
        self.hidden_dim = hidden_dim
        self.dropout = dropout

        if self.model_type == "graphsage":
            self.conv1: nn.Module = SAGEConv(in_dim, hidden_dim)
            self.conv2: nn.Module = SAGEConv(hidden_dim, hidden_dim)
        elif self.model_type == "gat":
            heads = 4
            head_dim = max(hidden_dim // heads, 8)
            self.conv1 = GATConv(in_dim, head_dim, heads=heads, concat=True, dropout=dropout)
            self.conv2 = GATConv(head_dim * heads, hidden_dim, heads=1, concat=False, dropout=dropout)
        else:
            raise ValueError(f"Unsupported model_type: {model_type}. Expected 'graphsage' or 'gat'.")

        self.classifier = nn.Linear(hidden_dim, 1)

    def encode(self, x: Tensor, edge_index: Tensor, remote_msg: Tensor | None = None) -> Tensor:
        """Compute hidden node embeddings after 2 GNN layers."""
        h = self.conv1(x, edge_index)
        h = fn.relu(h)
        h = fn.dropout(h, p=self.dropout, training=self.training)
        if remote_msg is not None:
            h = h + remote_msg
        h = self.conv2(h, edge_index)
        out: Tensor = fn.relu(h)
        return out

    def forward(self, x: Tensor, edge_index: Tensor, remote_msg: Tensor | None = None) -> Tensor:
        """Return raw logits of shape [num_nodes] for binary classification."""
        h = self.encode(x, edge_index, remote_msg=remote_msg)
        logits: Tensor = self.classifier(h).squeeze(-1)
        return logits

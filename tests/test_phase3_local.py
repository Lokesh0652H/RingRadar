"""Gate 3 tests: metric agreement with sklearn, GNN forward pass, and reproducibility."""

from __future__ import annotations

import numpy as np
import torch
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score
from torch_geometric.data import Data

from ml.eval.metrics import compute_classification_metrics, precision_at_k, precision_at_recall
from ml.models.gnn import RingRadarGNN
from ml.models.train_local import train_single_bank


def test_metrics_agree_with_sklearn() -> None:
    """Verify metric functions match hand-computed / sklearn values."""
    y_true = np.array([1, 0, 1, 0, 0, 1, 0, 0, 0, 0], dtype=np.int64)
    y_prob = np.array([0.95, 0.80, 0.70, 0.60, 0.55, 0.40, 0.30, 0.20, 0.10, 0.05], dtype=np.float64)

    m = compute_classification_metrics(y_true, y_prob, threshold=0.5)
    assert np.isclose(m["auc_roc"], roc_auc_score(y_true, y_prob), atol=1e-9)
    assert np.isclose(m["pr_auc"], average_precision_score(y_true, y_prob), atol=1e-9)
    assert np.isclose(m["f1"], f1_score(y_true, (y_prob >= 0.5).astype(int)), atol=1e-9)
    # Top 2 predictions (0.95, 0.80) have 1 positive -> p@2 = 0.5
    assert np.isclose(precision_at_k(y_true, y_prob, 2), 0.5, atol=1e-9)
    # At recall >= 1/3 (first positive at rank 1 has precision 1.0)
    assert np.isclose(precision_at_recall(y_true, y_prob, 0.10), 1.0, atol=1e-9)


def test_gnn_forward_shapes() -> None:
    """RingRadarGNN produces [num_nodes] logits for both GraphSAGE and GAT."""
    x = torch.randn(10, 26)
    edge_index = torch.tensor([[0, 1, 2, 3], [1, 2, 3, 0]], dtype=torch.long)
    for mtype in ("graphsage", "gat"):
        model = RingRadarGNN(in_dim=26, hidden_dim=32, model_type=mtype)
        out = model(x, edge_index)
        assert out.shape == (10,)


def test_local_training_reproducible_same_seed() -> None:
    """Two runs with identical seed produce identical metrics to 4+ decimal places."""
    rng = np.random.default_rng(7)
    x = torch.tensor(rng.normal(size=(40, 8)), dtype=torch.float32)
    ei = torch.tensor([[i for i in range(39)], [i + 1 for i in range(39)]], dtype=torch.long)
    y = torch.zeros(40, dtype=torch.long)
    y[[1, 5, 10, 15, 20]] = 1
    mask = torch.ones(40, dtype=torch.bool)
    d = Data(x=x, edge_index=ei, y=y, mask=mask)

    r1 = train_single_bank("b0", d, d, d, hidden_dim=16, epochs=5, seed=99)
    r2 = train_single_bank("b0", d, d, d, hidden_dim=16, epochs=5, seed=99)
    assert abs(r1["test_metrics"]["auc_roc"] - r2["test_metrics"]["auc_roc"]) < 1e-6
    assert abs(r1["test_metrics"]["pr_auc"] - r2["test_metrics"]["pr_auc"]) < 1e-6

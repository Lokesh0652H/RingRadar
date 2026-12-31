export const API_BASE = import.meta.env.VITE_API_BASE || "/api";

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (!resp.ok) {
    const text = await resp.text();
    throw new Error(text || `HTTP ${resp.status}`);
  }
  return (await resp.json()) as T;
}

export interface HealthResponse {
  status: string;
  gateway: string;
  coordinator: string;
  banks: Record<string, { status: string; bank_id?: string; num_nodes?: number }>;
}

export interface TrainingRun {
  run_id: string;
  mode: string;
  status: string;
  seed?: number;
  config: Record<string, unknown>;
  metrics?: {
    pooled_test_metrics?: Record<string, number>;
    rounds?: Array<{
      round_num: number;
      avg_train_loss: number;
      val_pr_auc: number;
      val_auc_roc: number;
      epsilon_spent: number;
      bytes_exchanged: number;
      round_time_sec: number;
    }>;
  };
  rounds?: Array<{
    round_num: number;
    avg_train_loss: number;
    val_pr_auc: number;
    val_auc_roc: number;
    epsilon_spent: number;
    bytes_exchanged: number;
    round_time_sec: number;
  }>;
}

export interface RingCandidate {
  ring_id: string;
  accounts: string[];
  banks: string[];
  num_accounts: number;
  num_banks: number;
  edges: Array<{
    src_token: string;
    dst_token: string;
    src_bank: string;
    dst_bank: string;
    amount: number;
    timestamp_sec: number;
    currency: string;
    payment_format: string;
  }>;
  max_score: number;
  mean_score: number;
  ring_score: number;
  amount_at_risk: number;
  first_seen_sec: number;
  last_seen_sec: number;
  node_scores: Record<string, number>;
  node_banks: Record<string, string>;
}

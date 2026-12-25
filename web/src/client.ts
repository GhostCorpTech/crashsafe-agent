export type Variant = "naive" | "checkpoint" | "full";
export type Mode = "A" | "B" | "C";
export type Fault = "kill" | "freeze" | "drop_after";
export type Session = {
  id: string;
  status: "active" | "queued";
  queue_position: number;
  expires_at: string;
  live: boolean;
  key: boolean;
  can_freeze: boolean;
  runs: Array<{ id: string; status: string; variant: Variant; mode: Mode }>;
};
export type Run = {
  id: string;
  status: string;
  terminal: boolean;
  mode: Mode;
  variant: Variant;
  scenario_id: string;
  threshold_minor: number;
  available_minor: number;
  returned_minor: number;
  reserved_minor: number;
  decision: {
    decision: string;
    reason_code: string;
    amount_minor?: number;
    missing_fields?: string[];
  } | null;
  decision_source: string | null;
  decision_id: string | null;
  order_id: string;
  event_seq: number;
  fence: number;
  fault: { kind: Fault; status: string } | null;
  plan_version: number;
  amount_minor: number | null;
  approved: boolean;
  usage: {
    status: string;
    diagnostic_id: string;
    elapsed_ms: number;
    error_code: string | null;
    charged_micro: number | null;
    prompt_tokens: number;
    completion_tokens: number;
  } | null;
  effects: { step: string; state: string; posts: number; probes: number }[];
  recovery: string | null;
  world_ready: boolean;
};
export type Trace = {
  seq: number;
  kind: string;
  details: Record<string, string | number | boolean>;
  at: string;
};
export type Ledger = {
  at: string | null;
  payments: {
    seq: number;
    payload: { amount_minor: number };
    receipt_id: string;
    committed_at: string;
    visible_at: string;
  }[];
  requests: {
    seq: number;
    kind: string;
    outcome: string;
    recorded_at: string;
    receipt_id?: string;
  }[];
  crm: unknown[];
  mail: unknown[];
};
export type Snapshot = { run: Run; events: Trace[] };
export type Trial = Snapshot & { ledger: Ledger | null };
const prefix = "/api/v1";
const initial = new URLSearchParams(location.hash.split("?")[1] || "").get(
  "key",
);
if (location.hash) history.replaceState(null, "", location.pathname);
let token = initial ? "" : sessionStorage.getItem("demo-session") || "";
let pendingKey = initial;
let activeController: AbortController | undefined;
function auth(secret: string) {
  return secret
    ? { Authorization: "Bearer " + secret }
    : ({} as Record<string, string>);
}
export class ApiError extends Error {
  constructor(
    public status: number,
    code: string,
  ) {
    super(code);
  }
}

export async function call<T>(
  path: string,
  body?: Record<string, unknown>,
  secret = token,
): Promise<T> {
  const controller = new AbortController();
  const payable = path.endsWith("/start") && Boolean(body?.text);
  if (payable) activeController = controller;
  try {
    const response = await fetch(prefix + path, {
      method: body ? "POST" : "GET",
      headers: { ...auth(secret), "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
      cache: "no-store",
    });
    if (!response.ok) {
      const error = await response
        .json()
        .catch(() => ({ detail: "network_error" }));
      throw new ApiError(response.status, error.detail || "network_error");
    }
    return (await response.json()) as T;
  } finally {
    if (payable) activeController = undefined;
  }
}
export const submit = <T = { id: string }>(
  path: string,
  fields: Record<string, unknown> = {},
) => call<T>(path, { command_id: crypto.randomUUID(), ...fields });
export function forget() {
  sessionStorage.removeItem("demo-session");
  token = "";
}
export async function session(newKey?: string): Promise<Session> {
  const exchange = newKey ?? pendingKey;
  pendingKey = null;
  if (!token || exchange != null) {
    const value = await call<{ token: string }>(
      "/sessions",
      {},
      exchange || "",
    );
    if (token) await call("/close", {}).catch(() => undefined);
    token = value.token;
    sessionStorage.setItem("demo-session", token);
  }
  return call<Session>("/heartbeat", {});
}

export function cancelOnExit() {
  activeController?.abort();
  if (token)
    void fetch(prefix + "/close", {
      method: "POST",
      headers: { ...auth(token), "Content-Type": "application/json" },
      body: "{}",
      keepalive: true,
    });
  forget();
}

export async function observe(
  id: string,
  signal: AbortSignal,
  apply: (snapshot: Snapshot) => void,
) {
  const response = await fetch(prefix + "/runs/" + id + "/events", {
    signal,
    headers: auth(token),
    cache: "no-store",
  });
  if (!response.ok || !response.body)
    throw new ApiError(response.status, "stream_unavailable");
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (!signal.aborted) {
    const packet = await reader.read();
    if (packet.done) return;
    buffer += packet.value;
    const frames = buffer.split("\n\n");
    buffer = frames.pop() || "";
    for (const frame of frames) {
      const data = frame.split("\n").find((l) => l.startsWith("data: "));
      if (data) apply(JSON.parse(data.slice(6)) as Snapshot);
    }
  }
}

export function total(ledger: Ledger | null) {
  return (
    ledger?.payments.reduce((sum, p) => sum + p.payload.amount_minor, 0) ?? 0
  );
}

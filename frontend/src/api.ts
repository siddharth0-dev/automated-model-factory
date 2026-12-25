export type Organization = {
  id: string;
  name: string;
  slug: string;
  status: string;
};

export type Project = {
  id: string;
  organization_id: string;
  name: string;
  slug: string;
  status: string;
};

export type Dataset = {
  id: string;
  project_id: string;
  name: string;
  description: string | null;
  status: string;
  created_at: string;
};

export type Pipeline = {
  id: string;
  project_id: string;
  name: string;
  definition: { steps?: PipelineStep[] };
  definition_sha256: string;
  status: string;
  created_at: string;
};

export type PipelineStep = {
  key: string;
  type: string;
  command?: string[] | string;
  timeout_seconds?: number;
};

export type Run = {
  id: string;
  project_id: string;
  pipeline_definition_id: string;
  pipeline_name: string;
  status: string;
  parameters: Record<string, unknown>;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
  attempts?: RunAttempt[];
};

export type RunAttempt = {
  id: string;
  attempt_number: number;
  worker_id: string | null;
  status: string;
  heartbeat_at: string | null;
  lease_until: string | null;
  steps?: {
    id: string;
    key: string;
    type: string;
    status: string;
    sequence: number;
    started_at: string | null;
    finished_at: string | null;
    exit_code: number | null;
    log_object_key: string | null;
  }[];
};

export type ModelVersion = {
  id: string;
  name: string;
  version: string;
  artifact_id: string;
  source_run_id: string;
  model_format: string;
  metrics: Record<string, unknown>;
  status: string;
};

export type Artifact = {
  id: string;
  run_id: string | null;
  kind: string;
  name: string;
  object_key: string;
  content_type: string;
  size_bytes: number;
  sha256: string;
  status: string;
};

export type Policy = {
  id: string;
  scope: string;
  policy_key: string;
  policy: Record<string, unknown>;
  sha256: string;
  status: string;
  created_at: string;
};

const API_ROOT = "/api";
const SUBJECT_KEY = "amf.actorSubject";
const TOKEN_KEY = "amf.bearerToken";

export function getActorSubject(): string {
  return localStorage.getItem(SUBJECT_KEY) || "local-user";
}

export function setActorSubject(subject: string): void {
  localStorage.setItem(SUBJECT_KEY, subject);
}

export function getBearerToken(): string {
  return sessionStorage.getItem(TOKEN_KEY) || "";
}

export function setBearerToken(token: string): void {
  if (token) sessionStorage.setItem(TOKEN_KEY, token);
  else sessionStorage.removeItem(TOKEN_KEY);
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("X-Actor-Subject", getActorSubject());
  const token = getBearerToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_ROOT}${path}`, { ...init, headers });
  if (!response.ok) {
    let message = `${response.status} ${response.statusText}`;
    const bodyText = await response.text();
    try {
      const body = JSON.parse(bodyText) as { detail?: unknown };
      if (typeof body.detail === "string") message = body.detail;
      else if (body.detail) message = JSON.stringify(body.detail);
    } catch {
      if (bodyText) message = bodyText;
    }
    throw new Error(message);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function jsonBody(value: unknown): string {
  return JSON.stringify(value);
}

export function newIdempotencyKey(): string {
  return `amf-ui-${crypto.randomUUID()}`;
}

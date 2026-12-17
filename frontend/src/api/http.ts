import type { ApiFailure, ApiResponse } from "../types";

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly extra: Record<string, unknown>;

  constructor(code: string, message: string, status = 0, extra: Record<string, unknown> = {}) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.extra = extra;
  }
}

function getBaseUrl(): string {
  const raw = import.meta.env.VITE_API_URL ?? "";
  return raw.replace(/\/+$/, "");
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const url = `${getBaseUrl()}${path}`;
  const headers = new Headers(init.headers);
  if (init.body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(url, { ...init, headers });

  let payload: ApiResponse<T> | null = null;
  try {
    payload = (await response.json()) as ApiResponse<T>;
  } catch {
    throw new ApiError(
      "INVALID_RESPONSE",
      `Server returned non-JSON response (HTTP ${response.status})`,
      response.status,
    );
  }

  if (!payload || typeof payload !== "object" || !("ok" in payload)) {
    throw new ApiError(
      "INVALID_RESPONSE",
      `Unexpected response envelope (HTTP ${response.status})`,
      response.status,
    );
  }

  if (!payload.ok) {
    const failure = payload as ApiFailure;
    const { ok: _ok, error, message, ...extra } = failure;
    void _ok;
    throw new ApiError(
      error || "UNKNOWN_ERROR",
      message || `Request failed with HTTP ${response.status}`,
      response.status,
      extra,
    );
  }

  return payload.data;
}

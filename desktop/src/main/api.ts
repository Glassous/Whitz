import crypto from "node:crypto";
import { loadConfig } from "./config";
import { readSecrets } from "./secureStore";

export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(status: number, detail: unknown) {
    super(typeof detail === "string" ? detail : JSON.stringify(detail));
    this.status = status;
    this.detail = detail;
  }
}

export interface ApiRequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  token?: string | null;
  timeoutMs?: number;
  headers?: Record<string, string>;
}

async function parseBody(resp: Response): Promise<unknown> {
  const text = await resp.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

export function computeHmacSignature(
  secret: string,
  method: string,
  fullPath: string,
  timestamp: string,
  nonce: string,
  bodyBytes: string | Buffer,
): string {
  const bodyHash = crypto.createHash("sha256").update(bodyBytes).digest("hex");
  const canonical = `${method.toUpperCase()}\n${fullPath}\n${timestamp}\n${nonce}\n${bodyHash}`;
  return crypto.createHmac("sha256", secret).update(canonical, "utf-8").digest("hex");
}

export async function apiRequest<T>(path: string, options: ApiRequestOptions = {}): Promise<T> {
  const config = loadConfig();
  const method = (options.method ?? "GET").toUpperCase();
  const bodyStr = options.body === undefined ? "" : JSON.stringify(options.body);
  const fullUrl = new URL(`${config.apiBase}${path}`);
  const headers: Record<string, string> = {
    Accept: "application/json",
    "User-Agent": "WhitzDesktop/1.0",
    "X-Whitz-Client": "desktop",
    ...(options.headers ?? {}),
  };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.token) headers.Authorization = `Bearer ${options.token}`;
  const sessionSecret = !path.startsWith("/auth/") ? readSecrets().session_secret : undefined;
  if (sessionSecret) {
    const ts = String(Math.floor(Date.now() / 1000));
    const nonce = crypto.randomUUID();
    headers["X-Whitz-Timestamp"] = ts;
    headers["X-Whitz-Nonce"] = nonce;
    headers["X-Whitz-Signature"] = computeHmacSignature(sessionSecret, method, fullUrl.pathname, ts, nonce, bodyStr);
  }

  const resp = await fetch(fullUrl.toString(), {
    method,
    headers,
    body: options.body === undefined ? undefined : bodyStr,
    signal: AbortSignal.timeout(options.timeoutMs ?? config.requestTimeoutMs),
  }).catch((err: unknown) => {
    throw new ApiError(0, err instanceof Error ? err.message : "network_error");
  });

  if (!resp.ok) {
    throw new ApiError(resp.status, await parseBody(resp));
  }
  if (resp.status === 204) return undefined as T;
  return (await parseBody(resp)) as T;
}

export function errorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiError) {
    const detail = err.detail;
    if (typeof detail === "string") return detail;
    if (detail && typeof detail === "object") {
      const obj = detail as Record<string, unknown>;
      if (typeof obj.detail === "string") return obj.detail;
      if (typeof obj.message === "string") return obj.message;
    }
    if (err.status === 0) return "网络不可用，请检查连接";
    return fallback;
  }
  if (err instanceof Error && err.message) return err.message;
  return fallback;
}

import { getHost, type RefreshResult } from "../host";
import type { AuthResponse } from "../types";

const USER_KEY = "whitz_user";

export type { RefreshResult };

function baseUrl(): string {
  return getHost().transport.baseUrl;
}

function credentials(): RequestCredentials {
  return getHost().transport.credentials;
}

// The access token and per-session HMAC secret stay in memory; refresh token lives in HttpOnly cookie / OS store.
let accessToken: string | null = null;
let sessionSecret: string | null = null;
let refreshTimer: ReturnType<typeof setTimeout> | null = null;
let lastRefreshAt = 0;

function toHex(buf: ArrayBuffer): string {
  const bytes = new Uint8Array(buf);
  let out = "";
  for (let i = 0; i < bytes.length; i++) {
    out += bytes[i].toString(16).padStart(2, "0");
  }
  return out;
}

function resolveRequestPathname(fullUrl: string): string {
  try {
    const origin =
      typeof window !== "undefined" && window.location?.origin
        ? window.location.origin
        : "http://localhost";
    return new URL(fullUrl, origin).pathname;
  } catch {
    const q = fullUrl.indexOf("?");
    return q >= 0 ? fullUrl.slice(0, q) : fullUrl;
  }
}

export function getSessionSecret(): string | null {
  return sessionSecret;
}

export async function signRequestHeaders(
  method: string,
  fullUrl: string,
  bodyStr = "",
): Promise<Record<string, string>> {
  const host = getHost();
  const headers: Record<string, string> = {
    "X-Whitz-Client": host.kind === "desktop" ? "desktop" : "web",
  };
  const secret = sessionSecret;
  const subtle = globalThis.crypto?.subtle;
  if (!secret || !subtle) {
    return headers;
  }
  const ts = String(Math.floor(Date.now() / 1000));
  const nonce =
    typeof globalThis.crypto?.randomUUID === "function"
      ? globalThis.crypto.randomUUID()
      : `${ts}-${Math.random().toString(36).slice(2, 14)}`;
  const enc = new TextEncoder();
  const bodyDigest = await subtle.digest("SHA-256", enc.encode(bodyStr));
  const bodyHash = toHex(bodyDigest);
  const path = resolveRequestPathname(fullUrl);
  const canonical = `${method.toUpperCase()}\n${path}\n${ts}\n${nonce}\n${bodyHash}`;
  const hmacKey = await subtle.importKey(
    "raw",
    enc.encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const sigBuf = await subtle.sign("HMAC", hmacKey, enc.encode(canonical));
  headers["X-Whitz-Timestamp"] = ts;
  headers["X-Whitz-Nonce"] = nonce;
  headers["X-Whitz-Signature"] = toHex(sigBuf);
  return headers;
}

function parseJwtExpMs(token: string): number | null {
  try {
    const parts = token.split(".");
    if (parts.length !== 3) return null;
    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const pad = base64.length % 4 === 0 ? "" : "=".repeat(4 - (base64.length % 4));
    const json = JSON.parse(atob(base64 + pad)) as { exp?: unknown };
    return typeof json.exp === "number" ? json.exp * 1000 : null;
  } catch {
    return null;
  }
}

export function isAccessTokenExpiringSoon(bufferMs = 30_000): boolean {
  if (!accessToken) return true;
  const expMs = parseJwtExpMs(accessToken);
  if (expMs === null) return false;
  return Date.now() >= expMs - bufferMs;
}

export function getAccessToken(): string | null {
  return accessToken;
}

export function getUserStorageKey(): string {
  return USER_KEY;
}

export function setSession(auth: AuthResponse): void {
  applySession(auth, true);
}

function applySession(auth: AuthResponse, persist: boolean): void {
  accessToken = auth.access_token;
  if (typeof auth.session_secret === "string" && auth.session_secret) {
    sessionSecret = auth.session_secret;
  }
  lastRefreshAt = Date.now();
  localStorage.setItem(USER_KEY, JSON.stringify(auth.user));
  scheduleAutoRefresh(auth.expires_in);
  if (persist) getHost().persistSession(auth);
}

export function updateAccessToken(token: string): void {
  accessToken = token;
}

export function clearSession(): void {
  accessToken = null;
  sessionSecret = null;
  lastRefreshAt = 0;
  if (refreshTimer) {
    clearTimeout(refreshTimer);
    refreshTimer = null;
  }
  localStorage.removeItem(USER_KEY);
}

export function readStoredUser(): AuthResponse["user"] | null {
  const raw = localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthResponse["user"];
  } catch {
    return null;
  }
}

export function hasStoredSession(): boolean {
  return readStoredUser() !== null;
}

function scheduleAutoRefresh(expiresIn?: number): void {
  if (refreshTimer) clearTimeout(refreshTimer);
  const ttlMs = (expiresIn && expiresIn > 0 ? expiresIn : 15 * 60) * 1000;
  const delay = Math.max(30_000, ttlMs - 60_000);
  refreshTimer = setTimeout(() => {
    void refreshOnce();
  }, delay);
}

let unauthorizedHandler: (() => void) | null = null;
export function setUnauthorizedHandler(fn: () => void): void {
  unauthorizedHandler = fn;
}

export function handleUnauthorized(): void {
  clearSession();
  unauthorizedHandler?.();
}

export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, detail: unknown) {
    super(typeof detail === "string" ? detail : JSON.stringify(detail));
    this.status = status;
    this.detail = detail;
  }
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

let refreshPromise: Promise<RefreshResult> | null = null;

async function callRefresh(): Promise<Response> {
  return fetch(baseUrl() + "/auth/refresh", {
    method: "POST",
    credentials: credentials(),
    headers: { "Content-Type": "application/json" },
    body: "{}",
  });
}

async function doRefresh(): Promise<RefreshResult> {
  const host = getHost();
  if (host.kind === "desktop") {
    try {
      const result = await host.refresh();
      if (result.reason === "ok" && result.auth) {
        applySession(result.auth, false);
        return "ok";
      }
      return result.reason;
    } catch {
      return "error";
    }
  }
  try {
    let resp = await callRefresh();
    if (resp.status === 401) {
      // Another tab may have rotated the cookie a moment ago; retry once with the fresh cookie.
      await new Promise((resolve) => setTimeout(resolve, 300));
      resp = await callRefresh();
    }
    if (resp.status === 401 || resp.status === 403) return "unauthorized";
    if (!resp.ok) return "error";
    const auth = (await resp.json()) as AuthResponse;
    applySession(auth, false);
    return "ok";
  } catch {
    return "error";
  }
}

function refreshOnce(): Promise<RefreshResult> {
  if (!refreshPromise) {
    refreshPromise = doRefresh().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

export function tryRefreshDetail(): Promise<RefreshResult> {
  return refreshOnce();
}

export async function tryRefresh(): Promise<boolean> {
  return (await refreshOnce()) === "ok";
}

if (typeof document !== "undefined") {
  document.addEventListener("visibilitychange", () => {
    if (
      document.visibilityState === "visible" &&
      accessToken &&
      (isAccessTokenExpiringSoon(90_000) || Date.now() - lastRefreshAt > 5 * 60_000)
    ) {
      void refreshOnce();
    }
  });
}

export interface RequestOptions {
  body?: unknown;
  signal?: AbortSignal;
  raw?: boolean;
  headers?: Record<string, string>;
}

export async function request<T>(method: string, path: string, opts: RequestOptions = {}): Promise<T> {
  const isAuthPath = path.startsWith("/auth/");
  if (!isAuthPath && (accessToken || hasStoredSession()) && isAccessTokenExpiringSoon()) {
    await refreshOnce();
  }

  const fullUrl = baseUrl() + path;
  const bodyStr = opts.body !== undefined ? JSON.stringify(opts.body) : "";
  const buildHeaders = async (): Promise<Record<string, string>> => {
    const signed = isAuthPath ? {} : await signRequestHeaders(method, fullUrl, bodyStr);
    const out: Record<string, string> = { ...signed, ...(opts.headers ?? {}) };
    if (opts.body !== undefined) out["Content-Type"] = "application/json";
    const token = getAccessToken();
    if (token) out["Authorization"] = "Bearer " + token;
    return out;
  };

  let resp = await fetch(fullUrl, {
    method,
    headers: await buildHeaders(),
    credentials: credentials(),
    body: opts.body !== undefined ? bodyStr : undefined,
    signal: opts.signal,
  });

  if (resp.status === 401 && !isAuthPath) {
    const res = await refreshOnce();
    if (res === "ok") {
      resp = await fetch(fullUrl, {
        method,
        headers: await buildHeaders(),
        credentials: credentials(),
        body: opts.body !== undefined ? bodyStr : undefined,
        signal: opts.signal,
      });
    }
  }

  if (resp.status === 401 && !isAuthPath) {
    handleUnauthorized();
    throw new ApiError(401, "登录已过期，请重新登录");
  }

  if (!resp.ok) {
    throw new ApiError(resp.status, await parseBody(resp));
  }

  if (opts.raw) return resp as unknown as T;
  if (resp.status === 204) return undefined as unknown as T;
  return (await parseBody(resp)) as T;
}

export async function revokeSession(): Promise<void> {
  await getHost().revokeSession();
}

export const api = {
  get: <T>(path: string, opts?: RequestOptions) => request<T>("GET", path, opts),
  post: <T>(path: string, body?: unknown, opts?: RequestOptions) => request<T>("POST", path, { ...opts, body }),
  patch: <T>(path: string, body?: unknown, opts?: RequestOptions) => request<T>("PATCH", path, { ...opts, body }),
  put: <T>(path: string, body?: unknown, opts?: RequestOptions) => request<T>("PUT", path, { ...opts, body }),
  delete: <T>(path: string, opts?: RequestOptions) => request<T>("DELETE", path, opts),
};

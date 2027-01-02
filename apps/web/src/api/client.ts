import { demoApi, demoRefreshSession } from "../demo/client";
import type { components } from "./schema";

export const IS_DEMO = import.meta.env.VITE_DEMO_MODE === "true";
export const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
export const IMAGE_BASE_URL = import.meta.env.VITE_IMAGE_BASE_URL ?? `${API_URL}/images`;

export type CardStatus = components["schemas"]["CardStatus"];
export type CollectionFilter = components["schemas"]["CollectionFilter"];
export type CardSort = components["schemas"]["CardSort"];
export type Card = components["schemas"]["CardOut"];
export type CardPage = components["schemas"]["CardPageOut"];
export type CardSet = components["schemas"]["CardSetOut"];
export type CollectionEntry = components["schemas"]["CollectionEntryOut"];
export type CollectionCard = components["schemas"]["CollectionCardOut"];
export type CollectionProgress = components["schemas"]["SetProgressOut"];

export interface CardQueryFilters {
  setId?: string;
  status?: CollectionFilter | "";
  sort?: CardSort;
}

let accessToken: string | null = null;

export const session = {
  token: (): string | null => accessToken,
  saveAccessToken: (token: string): void => {
    accessToken = token;
  },
  clear: (): void => {
    accessToken = null;
  },
};

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function parseErrorMessage(res: Response): Promise<string> {
  const fallback = res.statusText || `Request failed (${res.status})`;
  try {
    const body = (await res.json()) as {
      detail?: string | Array<{ msg?: string }>;
    };
    if (typeof body.detail === "string" && body.detail.trim()) return body.detail;
    if (Array.isArray(body.detail)) {
      const messages = body.detail
        .map((item) => item?.msg)
        .filter((msg): msg is string => typeof msg === "string" && msg.length > 0);
      if (messages.length > 0) return messages.join("; ");
    }
  } catch {
    // Non-JSON error body; fall back to status text.
  }
  return fallback;
}

type SessionResponse = components["schemas"]["TokenOut"];

let refreshInFlight: Promise<SessionResponse> | null = null;

export function refreshSession(): Promise<SessionResponse> {
  if (IS_DEMO) {
    return demoRefreshSession().then((result) => {
      session.saveAccessToken(result.access_token);
      return result;
    });
  }
  refreshInFlight ??= fetch(`${API_URL}/auth/refresh`, {
    method: "POST",
    credentials: "include",
  })
    .then(async (res) => {
      if (!res.ok) throw new ApiError(res.status, await parseErrorMessage(res));
      const result = (await res.json()) as SessionResponse;
      session.saveAccessToken(result.access_token);
      return result;
    })
    .finally(() => {
      refreshInFlight = null;
    });
  return refreshInFlight;
}

async function request<T>(path: string, init: RequestInit = {}, canRefresh = true): Promise<T> {
  const token = session.token();
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(`${API_URL}${path}`, { ...init, headers, credentials: "include" });
  if (res.status === 401 && canRefresh && !path.startsWith("/auth/")) {
    if (token && token !== session.token()) return request<T>(path, init, false);
    try {
      await refreshSession();
      return await request<T>(path, init, false);
    } catch {
      session.clear();
    }
  }
  if (!res.ok) throw new ApiError(res.status, await parseErrorMessage(res));
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

export const api = IS_DEMO
  ? demoApi
  : {
      listSets: (language?: string) => {
        const params = new URLSearchParams();
        if (language) params.set("language", language);
        const qs = params.toString();
        return request<CardSet[]>(qs ? `/sets?${qs}` : "/sets");
      },
      listCards: (
        language: string,
        cursor: string | null,
        limit: number,
        q: string,
        filters: CardQueryFilters = {},
      ) => {
        const params = new URLSearchParams({ language, limit: String(limit), q });
        if (cursor) params.set("cursor", cursor);
        if (filters.setId) params.set("set_id", filters.setId);
        if (filters.status) params.set("status", filters.status);
        if (filters.sort && filters.sort !== "number") params.set("sort", filters.sort);
        return request<CardPage>(`/cards?${params}`);
      },
      listCollection: () => request<CollectionEntry[]>("/collection"),
      listCollectionCards: (status: CardStatus) =>
        request<CollectionCard[]>(`/collection/cards?status=${status}`),
      listCollectionProgress: () => request<CollectionProgress[]>("/collection/progress"),
      setStatus: (cardId: string, status: CardStatus | null) =>
        request<undefined>(`/collection/${encodeURIComponent(cardId)}`, {
          method: "PUT",
          body: JSON.stringify({ status }),
        }),
      auth: (mode: "login" | "register", email: string, password: string) =>
        request<SessionResponse>(`/auth/${mode}`, {
          method: "POST",
          body: JSON.stringify({ email, password }),
        }),
      logout: () => request<void>("/auth/logout", { method: "POST" }),
    };

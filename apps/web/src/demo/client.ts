import type {
  CardPage,
  CardQueryFilters,
  CardSet,
  CardStatus,
  CollectionCard,
  CollectionEntry,
  CollectionImportEntry,
  CollectionImportResult,
  CollectionProgress,
  PasswordResetRequestResult,
} from "../api/client";
import { DEMO_CARDS, DEMO_EMAIL, DEMO_INITIAL_COLLECTION, DEMO_SETS } from "./seed";

const STORAGE_KEY = "card-tracker:demo-state:v1";
const VALID_CARD_IDS = new Set(DEMO_CARDS.map((card) => card.id));

function isCardStatus(value: unknown): value is CardStatus {
  return value === "have" || value === "want";
}

interface DemoState {
  email: string;
  signedIn: boolean;
  collection: Record<string, CardStatus>;
}

function defaultState(): DemoState {
  return {
    email: DEMO_EMAIL,
    signedIn: true,
    collection: Object.fromEntries(DEMO_INITIAL_COLLECTION.map((e) => [e.card_id, e.status])),
  };
}

function sanitizeCollection(raw: Record<string, unknown>): Record<string, CardStatus> {
  const cleaned: Record<string, CardStatus> = {};
  for (const [cardId, status] of Object.entries(raw)) {
    if (VALID_CARD_IDS.has(cardId) && isCardStatus(status)) {
      cleaned[cardId] = status;
    }
  }
  return cleaned;
}

function loadState(): DemoState {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return defaultState();
    const parsed = JSON.parse(raw) as Partial<DemoState>;
    if (
      typeof parsed.email !== "string" ||
      typeof parsed.signedIn !== "boolean" ||
      typeof parsed.collection !== "object" ||
      parsed.collection === null ||
      Array.isArray(parsed.collection)
    ) {
      return defaultState();
    }
    return {
      email: parsed.email,
      signedIn: parsed.signedIn,
      collection: sanitizeCollection(parsed.collection as Record<string, unknown>),
    };
  } catch {
    return defaultState();
  }
}

function saveState(state: DemoState): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Ignore storage quota or private-browsing errors in demo mode.
  }
}

let state: DemoState | null = null;

function currentState(): DemoState {
  state ??= loadState();
  return state;
}

export function resetDemoState(): void {
  state = defaultState();
  saveState(state);
}

export interface DemoSessionResponse {
  access_token: string;
  email: string;
  token_type: string;
}

function makeSession(email: string): DemoSessionResponse {
  return {
    access_token: "demo-access-token",
    email,
    token_type: "bearer",
  };
}

export async function demoRefreshSession(): Promise<DemoSessionResponse> {
  const s = currentState();
  if (!s.signedIn) throw new Error("Demo session signed out");
  return makeSession(s.email);
}

export const demoApi = {
  listSets: async (language?: string): Promise<CardSet[]> =>
    DEMO_SETS.filter((set) => !language || set.language === language),

  listCards: async (
    language: string,
    cursor: string | null,
    limit: number,
    q: string,
    filters: CardQueryFilters = {},
  ): Promise<CardPage> => {
    const s = currentState();
    const offset = cursor ? Math.max(0, Number.parseInt(cursor, 10) || 0) : 0;
    const needle = q.trim().toLowerCase();
    const filtered = DEMO_CARDS.filter((card) => {
      if (language && card.language !== language) return false;
      if (filters.setId && card.set_id !== filters.setId) return false;
      if (needle && !card.name.toLowerCase().includes(needle)) return false;
      if (filters.status) {
        const entry = s.collection[card.id];
        if (filters.status === "unowned" && entry !== undefined) return false;
        if (filters.status !== "unowned" && entry !== filters.status) return false;
      }
      return true;
    });
    const sort = filters.sort ?? "number";
    const sorted = [...filtered].sort((a, b) => {
      if (sort === "name") return a.name.localeCompare(b.name) || a.id.localeCompare(b.id);
      if (sort === "set") {
        return (
          a.set_id.localeCompare(b.set_id) ||
          a.number.localeCompare(b.number) ||
          a.id.localeCompare(b.id)
        );
      }
      return (
        a.language.localeCompare(b.language) ||
        a.set_id.localeCompare(b.set_id) ||
        a.number.localeCompare(b.number) ||
        a.id.localeCompare(b.id)
      );
    });
    const items = sorted.slice(offset, offset + limit);
    const nextOffset = offset + items.length;
    return {
      items,
      next_cursor: nextOffset < sorted.length ? String(nextOffset) : null,
    };
  },

  listCollection: async (): Promise<CollectionEntry[]> => {
    const s = currentState();
    return Object.entries(s.collection).map(([card_id, status]) => ({ card_id, status }));
  },

  listCollectionCards: async (status: CardStatus): Promise<CollectionCard[]> => {
    const s = currentState();
    return DEMO_CARDS.filter((card) => s.collection[card.id] === status).map((card) => ({
      ...card,
      status,
    }));
  },

  listCollectionProgress: async (): Promise<CollectionProgress[]> => {
    const s = currentState();
    const setMeta = new Map(DEMO_SETS.map((set) => [`${set.language}:${set.external_id}`, set]));
    const groups = new Map<string, CollectionProgress>();
    for (const card of DEMO_CARDS) {
      const key = `${card.language}:${card.set_id}`;
      const meta = setMeta.get(key);
      const existing = groups.get(key) ?? {
        language: card.language,
        set_id: card.set_id,
        total: 0,
        have: 0,
        want: 0,
        set_name: meta?.name ?? null,
        series: meta?.series ?? null,
        release_date: meta?.release_date ?? null,
      };
      existing.total += 1;
      const status = s.collection[card.id];
      if (status === "have") existing.have += 1;
      else if (status === "want") existing.want += 1;
      groups.set(key, existing);
    }
    return [...groups.values()].sort(
      (a, b) => a.language.localeCompare(b.language) || a.set_id.localeCompare(b.set_id),
    );
  },

  setStatus: async (cardId: string, status: CardStatus | null): Promise<undefined> => {
    const s = currentState();
    if (status === null) delete s.collection[cardId];
    else s.collection[cardId] = status;
    saveState(s);
    return undefined;
  },

  exportCollection: async (format: "json" | "csv"): Promise<string> => {
    const s = currentState();
    const entries = Object.entries(s.collection).sort(([a], [b]) => a.localeCompare(b));
    if (format === "csv") {
      return ["card_id,status", ...entries.map(([id, status]) => `${id},${status}`)].join("\n");
    }
    return JSON.stringify(
      entries.map(([card_id, status]) => ({ card_id, status })),
      null,
      2,
    );
  },

  importCollection: async (
    entries: CollectionImportEntry[],
    replace = false,
  ): Promise<CollectionImportResult> => {
    const s = currentState();
    if (replace) s.collection = {};
    let imported = 0;
    let skipped = 0;
    for (const entry of entries) {
      if (!VALID_CARD_IDS.has(entry.card_id)) {
        skipped += 1;
        continue;
      }
      if (entry.status === null) delete s.collection[entry.card_id];
      else s.collection[entry.card_id] = entry.status;
      imported += 1;
    }
    saveState(s);
    return { imported, skipped };
  },

  auth: async (_mode: "login" | "register", email: string): Promise<DemoSessionResponse> => {
    const normalized = email.trim().toLowerCase() || DEMO_EMAIL;
    const s = currentState();
    s.email = normalized;
    s.signedIn = true;
    saveState(s);
    return makeSession(normalized);
  },

  changePassword: async (_currentPassword: string, _newPassword: string): Promise<void> =>
    undefined,

  requestPasswordReset: async (_email: string): Promise<PasswordResetRequestResult> => ({
    detail: "Demo mode: use the sample reset token below.",
    reset_token: "demo-reset-token",
  }),

  confirmPasswordReset: async (_token: string, _newPassword: string): Promise<void> => undefined,

  deleteAccount: async (_password: string): Promise<void> => {
    const s = currentState();
    s.signedIn = false;
    s.collection = {};
    saveState(s);
  },

  logout: async (): Promise<void> => {
    const s = currentState();
    s.signedIn = false;
    saveState(s);
  },
};

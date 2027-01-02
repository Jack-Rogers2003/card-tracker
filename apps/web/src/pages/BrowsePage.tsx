import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { type Card, type CardSort, type CollectionFilter, IS_DEMO } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { Button } from "../components/Button";
import { SearchIcon } from "../components/Icons";
import { CardGrid, CardGridSkeleton } from "../features/cards/CardGrid";
import { CardModal } from "../features/cards/CardModal";
import { useCards, useCollection, useSets } from "../features/cards/useCards";
import { useDebounced } from "../hooks";

export const LANGUAGES: Record<string, string> = {
  en: "English",
  ja: "Japanese",
  fr: "French",
  de: "German",
  es: "Spanish",
  it: "Italian",
  pt: "Portuguese",
};

const SORT_OPTIONS: { value: CardSort; label: string }[] = [
  { value: "number", label: "Sort: Number" },
  { value: "name", label: "Sort: Name (A–Z)" },
  { value: "set", label: "Sort: Set" },
];

const STATUS_OPTIONS: { value: CollectionFilter; label: string }[] = [
  { value: "have", label: "Status: Owned" },
  { value: "want", label: "Status: Wishlist" },
  { value: "unowned", label: "Status: Unowned" },
];

export function BrowsePage() {
  const { isAuthenticated } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const language = searchParams.get("language") ?? "en";
  const search = searchParams.get("q") ?? "";
  const setId = searchParams.get("set") ?? "";
  const rawStatus = searchParams.get("status");
  const statusFilter: CollectionFilter | "" =
    rawStatus === "have" || rawStatus === "want" || rawStatus === "unowned" ? rawStatus : "";
  const rawSort = searchParams.get("sort");
  const sort: CardSort = rawSort === "name" || rawSort === "set" ? rawSort : "number";
  const [selected, setSelected] = useState<Card | null>(null);
  const query = useDebounced(search.trim());

  const { data: sets = [] } = useSets(language);
  const {
    cards,
    isLoading,
    isError,
    isFetching,
    isFetchingNextPage,
    hasNextPage,
    fetchNextPage,
    refetch,
  } = useCards(language, query, { setId, status: statusFilter, sort });
  const { entriesById, statuses, counts, setStatus } = useCollection();

  function updateParam(key: string, value: string, defaultValue = "") {
    const next = new URLSearchParams(searchParams);
    if (value && value !== defaultValue) next.set(key, value);
    else next.delete(key);
    setSearchParams(next, { replace: true });
  }

  return (
    <div className="mx-auto max-w-7xl px-4 sm:px-6">
      <div className="pt-8 pb-4">
        <h1 className="text-3xl font-bold tracking-tight">Browse cards</h1>
        <p className="mt-1 text-slate-600">
          {isAuthenticated ? (
            `${counts.have} owned · ${counts.want} on your wishlist`
          ) : (
            <>
              <Link to="/login" className="font-medium text-indigo-600 hover:underline">
                Log in
              </Link>{" "}
              to track what you own.
            </>
          )}
        </p>
      </div>

      <div className="sticky top-16 z-20 -mx-4 flex flex-wrap items-center gap-3 border-b border-slate-200/80 bg-slate-50/90 px-4 py-3 backdrop-blur sm:-mx-6 sm:px-6">
        <div className="relative min-w-56 flex-1">
          <SearchIcon className="pointer-events-none absolute top-1/2 left-3 size-5 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(e) => {
              const next = new URLSearchParams(searchParams);
              if (e.target.value) next.set("q", e.target.value);
              else next.delete("q");
              setSearchParams(next, { replace: true });
            }}
            placeholder="Search by card name…"
            aria-label="Search cards"
            className="h-11 w-full rounded-lg bg-white pr-3 pl-10 shadow-sm ring-1 ring-slate-300 ring-inset placeholder:text-slate-400 focus:ring-2 focus:ring-indigo-500 focus:outline-none"
          />
        </div>
        <select
          aria-label="Language"
          value={language}
          onChange={(e) => {
            const next = new URLSearchParams(searchParams);
            if (e.target.value === "en") next.delete("language");
            else next.set("language", e.target.value);
            next.delete("set");
            setSearchParams(next, { replace: true });
          }}
          className="h-11 rounded-lg bg-white px-3 shadow-sm ring-1 ring-slate-300 focus:ring-2 focus:ring-indigo-500 focus:outline-none"
        >
          {Object.entries(LANGUAGES).map(([code, name]) => (
            <option key={code} value={code}>
              {name}
            </option>
          ))}
        </select>
        <select
          aria-label="Set"
          value={setId}
          onChange={(e) => updateParam("set", e.target.value)}
          className="h-11 max-w-48 rounded-lg bg-white px-3 shadow-sm ring-1 ring-slate-300 focus:ring-2 focus:ring-indigo-500 focus:outline-none"
        >
          <option value="">All sets</option>
          {sets.map((set) => (
            <option key={set.id} value={set.external_id}>
              {set.name}
            </option>
          ))}
        </select>
        {isAuthenticated && (
          <select
            aria-label="Collection status"
            value={statusFilter}
            onChange={(e) => updateParam("status", e.target.value)}
            className="h-11 rounded-lg bg-white px-3 shadow-sm ring-1 ring-slate-300 focus:ring-2 focus:ring-indigo-500 focus:outline-none"
          >
            <option value="">All statuses</option>
            {STATUS_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        )}
        <select
          aria-label="Sort cards"
          value={sort}
          onChange={(e) => updateParam("sort", e.target.value, "number")}
          className="h-11 rounded-lg bg-white px-3 shadow-sm ring-1 ring-slate-300 focus:ring-2 focus:ring-indigo-500 focus:outline-none"
        >
          {SORT_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
        <span className="ml-auto text-sm text-slate-500" aria-live="polite">
          {isFetching ? "Loading…" : `${cards.length}${hasNextPage ? "+" : ""} cards`}
        </span>
      </div>

      <div className="py-6">
        {isLoading ? (
          <>
            <CardGridSkeleton />
            {!IS_DEMO && (
              <p className="mt-6 text-center text-sm text-slate-500">
                Loading cards… the server may be waking up.
              </p>
            )}
          </>
        ) : isError ? (
          <div role="alert" className="py-20 text-center text-slate-600">
            <p>
              {IS_DEMO
                ? "Could not load sample cards."
                : "Could not load cards. The server may be waking up."}
            </p>
            <Button
              variant="secondary"
              className="mt-4"
              loading={isFetching}
              onClick={() => void refetch()}
            >
              {isFetching ? "Retrying…" : "Try again"}
            </Button>
          </div>
        ) : cards.length === 0 ? (
          <div className="py-20 text-center">
            <p className="text-lg font-medium">No cards found</p>
            <p className="mt-1 text-slate-600">
              {query
                ? `Nothing matches "${query}" in ${LANGUAGES[language] ?? language}.`
                : IS_DEMO
                  ? `No sample cards are included for ${LANGUAGES[language] ?? language}.`
                  : "No cards have been synced yet."}
            </p>
          </div>
        ) : (
          <CardGrid
            cards={cards}
            statuses={statuses}
            onStatusChange={setStatus}
            onOpen={setSelected}
            onEndReached={() => {
              if (hasNextPage && !isFetchingNextPage) void fetchNextPage();
            }}
          />
        )}
      </div>

      {selected && (
        <CardModal
          card={selected}
          status={statuses[selected.id]}
          entry={entriesById[selected.id]}
          onStatusChange={(s, details) => setStatus(selected.id, s, details)}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  );
}

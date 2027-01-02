import { useQueryClient } from "@tanstack/react-query";
import { type ChangeEvent, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  api,
  type Card,
  type CardCondition,
  type CardStatus,
  type CardVariant,
  type CollectionImportEntry,
} from "../api/client";
import { Button, buttonClass } from "../components/Button";
import { CardGrid, CardGridSkeleton } from "../features/cards/CardGrid";
import { CardModal } from "../features/cards/CardModal";
import {
  useCollection,
  useCollectionCards,
  useCollectionProgress,
} from "../features/cards/useCards";

const TABS: { id: CardStatus; label: string }[] = [
  { id: "have", label: "Owned" },
  { id: "want", label: "Wishlist" },
];
const EMPTY: Record<CardStatus, string> = {
  have: "You have not marked any cards as owned yet.",
  want: "Your wishlist is empty. Mark cards you are hunting for with Want.",
};

function parseImportText(text: string): CollectionImportEntry[] {
  const trimmed = text.trim();
  if (!trimmed) return [];
  if (trimmed.startsWith("[")) {
    const parsed = JSON.parse(trimmed) as unknown;
    if (!Array.isArray(parsed)) throw new Error("Expected a JSON array of collection entries.");
    return parsed
      .filter(
        (item): item is CollectionImportEntry =>
          typeof item === "object" &&
          item !== null &&
          typeof (item as { card_id?: unknown }).card_id === "string" &&
          ((item as { status?: unknown }).status === "have" ||
            (item as { status?: unknown }).status === "want" ||
            (item as { status?: unknown }).status === null),
      )
      .map((item) => ({
        card_id: item.card_id,
        status: item.status,
        quantity: typeof item.quantity === "number" ? item.quantity : 1,
        variant: item.variant ?? "normal",
        condition: item.condition ?? "near_mint",
        notes: typeof item.notes === "string" ? item.notes : null,
      }));
  }
  const lines = trimmed.split(/\r?\n/).filter((line) => line.trim().length > 0);
  const rows: CollectionImportEntry[] = [];
  for (const [index, line] of lines.entries()) {
    const [rawId, rawStatus, rawQty, rawVariant, rawCond, rawNotes] = line
      .split(",")
      .map((part) => part.trim().replace(/^"|"$/g, ""));
    if (index === 0 && rawId === "card_id") continue;
    if (!rawId) continue;
    const status = rawStatus === "have" || rawStatus === "want" ? rawStatus : null;
    const parsedQty = rawQty ? Number.parseInt(rawQty, 10) : 1;
    rows.push({
      card_id: rawId,
      status,
      quantity: Number.isFinite(parsedQty) && parsedQty >= 1 ? parsedQty : 1,
      variant: (rawVariant as CardVariant) || "normal",
      condition: (rawCond as CardCondition) || "near_mint",
      notes: rawNotes || null,
    });
  }
  return rows;
}

export function CollectionPage() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<CardStatus>("have");
  const [selected, setSelected] = useState<Card | null>(null);
  const [transferNotice, setTransferNotice] = useState<string | null>(null);
  const [isTransferring, setIsTransferring] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const { entriesById, statuses, counts, setStatus } = useCollection();
  const { data, isLoading, isError, isFetching, refetch: refetchCards } = useCollectionCards(tab);
  const progress = useCollectionProgress();
  const setProgress = progress.data ?? [];
  const cards = data ?? [];

  async function handleExport(format: "json" | "csv") {
    setIsTransferring(true);
    setTransferNotice(null);
    try {
      const content = await api.exportCollection(format);
      const blob = new Blob([content], {
        type: format === "csv" ? "text/csv;charset=utf-8" : "application/json;charset=utf-8",
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `collection.${format}`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setTransferNotice(err instanceof Error ? err.message : "Could not export collection.");
    } finally {
      setIsTransferring(false);
    }
  }

  async function handleImport(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setIsTransferring(true);
    setTransferNotice(null);
    try {
      const entries = parseImportText(await file.text());
      if (entries.length === 0) {
        setTransferNotice("No valid collection entries found in file.");
        return;
      }
      const result = await api.importCollection(entries);
      await queryClient.invalidateQueries({ queryKey: ["collection"] });
      setTransferNotice(`Imported ${result.imported} entries (${result.skipped} skipped).`);
    } catch (err) {
      setTransferNotice(err instanceof Error ? err.message : "Could not import collection.");
    } finally {
      setIsTransferring(false);
    }
  }

  return (
    <div className="mx-auto max-w-7xl px-4 pb-12 sm:px-6">
      <div className="pt-8 pb-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <h1 className="text-3xl font-bold tracking-tight">My collection</h1>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="secondary"
              disabled={isTransferring}
              onClick={() => void handleExport("csv")}
            >
              Export CSV
            </Button>
            <Button
              variant="secondary"
              disabled={isTransferring}
              onClick={() => void handleExport("json")}
            >
              Export JSON
            </Button>
            <Button
              variant="secondary"
              disabled={isTransferring}
              onClick={() => fileInputRef.current?.click()}
            >
              Import CSV/JSON
            </Button>
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv,.json,text/csv,application/json"
              aria-label="Import collection file"
              className="sr-only"
              onChange={(e) => void handleImport(e)}
            />
          </div>
        </div>
        {transferNotice && (
          <output aria-live="polite" className="mt-3 block text-sm text-slate-600">
            {transferNotice}
          </output>
        )}
        <div className="mt-6 inline-flex rounded-xl bg-slate-200/70 p-1" role="tablist">
          {TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={tab === t.id}
              onClick={() => setTab(t.id)}
              className={`rounded-lg px-4 py-2 text-sm font-medium transition ${
                tab === t.id
                  ? "bg-white text-slate-900 shadow-sm"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              {t.label} <span className="ml-1 text-slate-400">{counts[t.id]}</span>
            </button>
          ))}
        </div>
      </div>

      <section aria-labelledby="set-progress-heading" className="mb-8">
        <h2 id="set-progress-heading" className="mb-3 text-lg font-semibold">
          Set progress
        </h2>
        {progress.isLoading ? (
          <p className="text-sm text-slate-500">Loading set progress…</p>
        ) : progress.isError ? (
          <div role="alert" className="flex flex-wrap items-center gap-3 text-sm text-slate-600">
            <p>Could not load set progress.</p>
            <Button
              variant="secondary"
              loading={progress.isFetching}
              onClick={() => void progress.refetch()}
            >
              Try again
            </Button>
          </div>
        ) : setProgress.length === 0 ? (
          <p className="text-sm text-slate-500">No synced sets yet.</p>
        ) : (
          <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {setProgress.map((set) => {
              const percent = Math.round((set.have / set.total) * 100);
              return (
                <li
                  key={`${set.language}:${set.set_id}`}
                  className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
                >
                  <div className="flex items-baseline justify-between gap-3">
                    <div>
                      <h3 className="font-medium">
                        {set.set_name ?? set.set_id}{" "}
                        <span className="text-xs text-slate-500">{set.language}</span>
                      </h3>
                      {(set.series || set.release_date) && (
                        <p className="text-xs text-slate-500">
                          {[set.series, set.release_date].filter(Boolean).join(" · ")}
                        </p>
                      )}
                    </div>
                    <span className="text-sm text-slate-600">
                      {set.have} / {set.total} owned
                    </span>
                  </div>
                  <div
                    role="progressbar"
                    aria-label={`${set.language} ${set.set_id} collection progress`}
                    aria-valuemin={0}
                    aria-valuemax={set.total}
                    aria-valuenow={set.have}
                    className="mt-3 h-2 overflow-hidden rounded-full bg-slate-100"
                  >
                    <div
                      className="h-full rounded-full bg-indigo-600 transition-[width]"
                      style={{ width: `${percent}%` }}
                    />
                  </div>
                  <p className="mt-2 text-xs text-slate-500">
                    {set.want} wanted · {percent}% collected
                  </p>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {isLoading ? (
        <CardGridSkeleton />
      ) : isError ? (
        <div
          role="alert"
          className="flex flex-col items-center gap-4 py-20 text-center text-slate-600"
        >
          <p>Could not load your collection.</p>
          <Button variant="secondary" loading={isFetching} onClick={() => void refetchCards()}>
            Try again
          </Button>
        </div>
      ) : cards.length === 0 ? (
        <div className="rounded-2xl border-2 border-dashed border-slate-300 py-20 text-center">
          <p className="text-lg font-medium">{EMPTY[tab]}</p>
          <Link to="/browse" className={`${buttonClass("primary")} mt-6`}>
            Browse cards
          </Link>
        </div>
      ) : (
        <CardGrid
          cards={cards}
          statuses={statuses}
          onStatusChange={setStatus}
          onOpen={setSelected}
        />
      )}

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

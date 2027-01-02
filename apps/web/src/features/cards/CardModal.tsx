import { useEffect, useRef, useState } from "react";
import {
  type Card,
  type CardCondition,
  type CardStatus,
  type CardVariant,
  type CollectionEntry,
  type CollectionEntryDetails,
  IMAGE_BASE_URL,
} from "../../api/client";
import { Button } from "../../components/Button";
import { CheckIcon, CloseIcon, StarIcon } from "../../components/Icons";

interface Props {
  card: Card;
  status?: CardStatus;
  entry?: Pick<CollectionEntry, "quantity" | "variant" | "condition" | "notes">;
  onStatusChange: (status: CardStatus | null, details?: Partial<CollectionEntryDetails>) => void;
  onClose: () => void;
}

const VARIANTS: { value: CardVariant; label: string }[] = [
  { value: "normal", label: "Normal" },
  { value: "holo", label: "Holo" },
  { value: "reverse_holo", label: "Reverse holo" },
  { value: "first_edition", label: "First edition" },
];

const CONDITIONS: { value: CardCondition; label: string }[] = [
  { value: "mint", label: "Mint" },
  { value: "near_mint", label: "Near mint" },
  { value: "lightly_played", label: "Lightly played" },
  { value: "moderately_played", label: "Moderately played" },
  { value: "heavily_played", label: "Heavily played" },
  { value: "damaged", label: "Damaged" },
];

export function CardModal({ card, status, entry, onStatusChange, onClose }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const [quantity, setQuantity] = useState(entry?.quantity ?? 1);
  const [variant, setVariant] = useState<CardVariant>(entry?.variant ?? "normal");
  const [condition, setCondition] = useState<CardCondition>(entry?.condition ?? "near_mint");
  const [notes, setNotes] = useState(entry?.notes ?? "");

  useEffect(() => {
    ref.current?.showModal();
  }, []);

  useEffect(() => {
    setQuantity(entry?.quantity ?? 1);
    setVariant(entry?.variant ?? "normal");
    setCondition(entry?.condition ?? "near_mint");
    setNotes(entry?.notes ?? "");
  }, [entry?.quantity, entry?.variant, entry?.condition, entry?.notes]);

  const src =
    card.image_hires_url ?? (card.image_path ? `${IMAGE_BASE_URL}/${card.image_path}` : null);

  const currentDetails = (): CollectionEntryDetails => ({
    quantity: Math.max(1, Math.min(999, quantity || 1)),
    variant,
    condition,
    notes: notes.trim() ? notes.trim() : null,
  });

  const toggle = (option: CardStatus) => () => {
    if (status === option) {
      onStatusChange(null);
      return;
    }
    const details = currentDetails();
    const hasCustomDetails =
      details.quantity !== 1 ||
      details.variant !== "normal" ||
      details.condition !== "near_mint" ||
      details.notes !== null;
    if (hasCustomDetails) onStatusChange(option, details);
    else onStatusChange(option);
  };

  return (
    // biome-ignore lint/a11y/useKeyWithClickEvents: backdrop click is a convenience; Esc closes a modal dialog natively
    <dialog
      ref={ref}
      onClose={onClose}
      onClick={(e) => {
        if (e.target === ref.current) ref.current.close();
      }}
      className="m-auto w-[min(92vw,52rem)] overflow-hidden rounded-2xl bg-white p-0 shadow-2xl backdrop:bg-slate-950/70 backdrop:backdrop-blur-sm"
    >
      <div className="grid gap-0 md:grid-cols-[minmax(0,22rem)_1fr]">
        <div className="bg-gradient-to-br from-slate-900 to-indigo-950 p-6">
          {src ? (
            <img src={src} alt={card.name} className="mx-auto max-h-[70vh] rounded-xl shadow-2xl" />
          ) : (
            <div className="grid aspect-[5/7] place-items-center rounded-xl bg-slate-800 text-slate-400">
              No image
            </div>
          )}
        </div>
        <div className="flex flex-col p-6">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h2 className="text-2xl font-semibold tracking-tight">{card.name}</h2>
              <p className="mt-1 text-sm text-slate-500">
                #{card.number} · {card.set_id} · {card.language.toUpperCase()}
              </p>
            </div>
            <button
              type="button"
              onClick={() => ref.current?.close()}
              aria-label="Close"
              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"
            >
              <CloseIcon />
            </button>
          </div>

          <div className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-3">
            <label className="block text-xs font-medium text-slate-600">
              Quantity
              <input
                type="number"
                min={1}
                max={999}
                value={quantity}
                onChange={(e) => setQuantity(Math.max(1, Number.parseInt(e.target.value, 10) || 1))}
                className="mt-1 h-10 w-full rounded-lg bg-white px-3 text-sm text-slate-900 ring-1 ring-slate-300 focus:ring-2 focus:ring-indigo-500 focus:outline-none"
              />
            </label>
            <label className="block text-xs font-medium text-slate-600">
              Variant
              <select
                value={variant}
                onChange={(e) => setVariant(e.target.value as CardVariant)}
                className="mt-1 h-10 w-full rounded-lg bg-white px-2.5 text-sm text-slate-900 ring-1 ring-slate-300 focus:ring-2 focus:ring-indigo-500 focus:outline-none"
              >
                {VARIANTS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="block text-xs font-medium text-slate-600">
              Condition
              <select
                value={condition}
                onChange={(e) => setCondition(e.target.value as CardCondition)}
                className="mt-1 h-10 w-full rounded-lg bg-white px-2.5 text-sm text-slate-900 ring-1 ring-slate-300 focus:ring-2 focus:ring-indigo-500 focus:outline-none"
              >
                {CONDITIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <label className="mt-3 block text-xs font-medium text-slate-600">
            Notes
            <textarea
              rows={2}
              maxLength={500}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Binder location, trade notes, grading…"
              className="mt-1 w-full rounded-lg bg-white px-3 py-2 text-sm text-slate-900 ring-1 ring-slate-300 placeholder:text-slate-400 focus:ring-2 focus:ring-indigo-500 focus:outline-none"
            />
          </label>

          {status && (
            <div className="mt-3 flex justify-end">
              <Button variant="secondary" onClick={() => onStatusChange(status, currentDetails())}>
                Save details
              </Button>
            </div>
          )}

          <div className="mt-auto grid grid-cols-2 gap-3 pt-6">
            <button
              type="button"
              aria-pressed={status === "have"}
              onClick={toggle("have")}
              className={`inline-flex h-11 items-center justify-center gap-2 rounded-lg font-medium ring-1 transition ${
                status === "have"
                  ? "bg-emerald-700 text-white ring-emerald-700"
                  : "bg-white ring-slate-300 hover:bg-slate-50"
              }`}
            >
              <CheckIcon /> {status === "have" ? "In collection" : "I have this"}
            </button>
            <button
              type="button"
              aria-pressed={status === "want"}
              onClick={toggle("want")}
              className={`inline-flex h-11 items-center justify-center gap-2 rounded-lg font-medium ring-1 transition ${
                status === "want"
                  ? "bg-amber-400 text-amber-950 ring-amber-400"
                  : "bg-white ring-slate-300 hover:bg-slate-50"
              }`}
            >
              <StarIcon /> {status === "want" ? "On wishlist" : "I want this"}
            </button>
          </div>
        </div>
      </div>
    </dialog>
  );
}

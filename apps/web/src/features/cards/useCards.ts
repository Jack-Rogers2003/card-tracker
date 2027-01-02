import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  ApiError,
  api,
  type CardQueryFilters,
  type CardStatus,
  type CollectionEntry,
  type CollectionEntryDetails,
} from "../../api/client";
import { useAuth } from "../../auth/AuthContext";

const PAGE_SIZE = 200;

export function useSets(language: string) {
  return useQuery({
    queryKey: ["sets", language],
    queryFn: () => api.listSets(language),
  });
}

export function useCards(language: string, query: string, filters: CardQueryFilters = {}) {
  const result = useInfiniteQuery({
    queryKey: [
      "cards",
      language,
      query,
      filters.setId ?? "",
      filters.status ?? "",
      filters.sort ?? "number",
    ],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => api.listCards(language, pageParam, PAGE_SIZE, query, filters),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
  return { ...result, cards: result.data?.pages.flatMap((page) => page.items) ?? [] };
}

export function useCollectionCards(status: CardStatus) {
  const { isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["collection", "cards", status],
    queryFn: () => api.listCollectionCards(status),
    enabled: isAuthenticated,
  });
}

export function useCollectionProgress() {
  const { isAuthenticated } = useAuth();
  return useQuery({
    queryKey: ["collection", "progress"],
    queryFn: api.listCollectionProgress,
    enabled: isAuthenticated,
  });
}

/** Status map plus a setter that sends logged-out users to the login page. */
export function useCollection() {
  const { isAuthenticated, logout } = useAuth();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();

  const entries = useQuery({
    queryKey: ["collection", "entries"],
    queryFn: api.listCollection,
    enabled: isAuthenticated,
    retry: false,
  });

  useEffect(() => {
    if (entries.error instanceof ApiError && entries.error.status === 401) logout();
  }, [entries.error, logout]);

  const mutation = useMutation({
    mutationFn: ({
      cardId,
      status,
      details,
    }: {
      cardId: string;
      status: CardStatus | null;
      details?: Partial<CollectionEntryDetails>;
    }) => api.setStatus(cardId, status, details),
    onMutate: async ({ cardId, status, details }) => {
      const key = ["collection", "entries"];
      await queryClient.cancelQueries({ queryKey: key });
      const previous = queryClient.getQueryData<CollectionEntry[]>(key);
      queryClient.setQueryData<CollectionEntry[]>(key, (old = []) => {
        const existing = old.find((e) => e.card_id === cardId);
        const rest = old.filter((e) => e.card_id !== cardId);
        if (!status) return rest;
        return [
          ...rest,
          {
            card_id: cardId,
            status,
            quantity: details?.quantity ?? existing?.quantity ?? 1,
            variant: details?.variant ?? existing?.variant ?? "normal",
            condition: details?.condition ?? existing?.condition ?? "near_mint",
            notes: details?.notes !== undefined ? details.notes : (existing?.notes ?? null),
          },
        ];
      });
      return { previous };
    },
    onError: (_err, _vars, context) => {
      queryClient.setQueryData(["collection", "entries"], context?.previous);
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["collection"] }),
  });

  const entriesById = useMemo<Record<string, CollectionEntry>>(
    () => Object.fromEntries((entries.data ?? []).map((e) => [e.card_id, e])),
    [entries.data],
  );
  const statuses = useMemo<Record<string, CardStatus>>(
    () => Object.fromEntries((entries.data ?? []).map((e) => [e.card_id, e.status])),
    [entries.data],
  );
  const counts = useMemo(() => {
    let have = 0;
    let want = 0;
    for (const status of Object.values(statuses)) {
      if (status === "have") have += 1;
      else want += 1;
    }
    return { have, want };
  }, [statuses]);

  const setStatus = (
    cardId: string,
    status: CardStatus | null,
    details?: Partial<CollectionEntryDetails>,
  ) => {
    if (!isAuthenticated) {
      void navigate("/login", { state: { from: location.pathname } });
      return;
    }
    mutation.mutate({ cardId, status, details });
  };

  return { entriesById, statuses, counts, setStatus };
}

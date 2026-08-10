/**
 * The recommendation store — suggested fixes, and accepting one.
 *
 * Like the validation store, this holds an *answer the API gave about the
 * draft*, never the draft itself. Only `projectStore` holds that.
 *
 * `accept` is the method it would be tempting to get wrong. It does not edit
 * the draft. It posts the draft and a suggestion id to `/v1/recommend/apply`,
 * receives the derived document, and hands it to `projectStore.loadDocument`.
 * The derivation runs once, in Python, through `Suggestion.apply` — which wraps
 * a single `Project.with_*` call and therefore re-runs every invariant the model
 * enforces. A TypeScript `applySuggestion` would be a second definition of the
 * model that does not (ADR-0003, ADR-0015).
 */

import { create } from "zustand";
import { immer } from "zustand/middleware/immer";
import {
  ApiError,
  api,
  type NetworkError,
  type RecommendResponse,
  type RejectedModel,
  type SuggestionModel,
} from "../api/client";
import { type ProjectDocument } from "../api/model";

type RecommendationError = ApiError | NetworkError;

interface RecommendationState {
  suggestions: SuggestionModel[];
  /** Proposed and then held back, with what applying them would have broken. */
  rejected: RejectedModel[];
  summary: string;
  loading: boolean;
  /** The suggestion currently being applied, so one card can show a spinner. */
  applying: string | null;
  error: RecommendationError | null;
  /** Set when an accepted suggestion had gone stale, so the UI can say why. */
  staleId: string | null;

  fetch: (project: ProjectDocument) => Promise<void>;
  accept: (
    project: ProjectDocument,
    suggestionId: string,
    onApplied: (derived: ProjectDocument) => void,
  ) => Promise<void>;
  clear: () => void;
}

export const useRecommendationStore = create<RecommendationState>()(
  immer((set) => ({
    suggestions: [],
    rejected: [],
    summary: "",
    loading: false,
    applying: null,
    error: null,
    staleId: null,

    fetch: async (project) => {
      set((state) => {
        state.loading = true;
        state.error = null;
        state.staleId = null;
      });
      try {
        const result: RecommendResponse = await api.recommend(project);
        set((state) => {
          state.suggestions = result.suggestions;
          state.rejected = result.rejected;
          state.summary = result.summary;
          state.loading = false;
        });
      } catch (err) {
        set((state) => {
          state.loading = false;
          state.error = err as RecommendationError;
        });
      }
    },

    accept: async (project, suggestionId, onApplied) => {
      set((state) => {
        state.applying = suggestionId;
        state.error = null;
        state.staleId = null;
      });
      try {
        const derived = (await api.applySuggestion(project, suggestionId)) as ProjectDocument;
        onApplied(derived);
        set((state) => {
          state.applying = null;
          // The set is computed from the project, and the project just changed, so
          // every id in it is now stale. Drop them rather than show ids that would
          // 404 — the caller refetches against the derived draft.
          state.suggestions = [];
          state.rejected = [];
          state.summary = "";
        });
      } catch (err) {
        // A stale or already-applied id is ordinary, not exceptional (ADR-0015).
        // Surface the current set instead of an error, so the user sees the list
        // refresh rather than a failure they cannot act on.
        if (err instanceof ApiError && err.code === "unknown_suggestion") {
          const available = availableIds(err.detail);
          set((state) => {
            state.applying = null;
            state.staleId = suggestionId;
            state.suggestions = state.suggestions.filter((s) => available.includes(s.id));
          });
          return;
        }
        set((state) => {
          state.applying = null;
          state.error = err as RecommendationError;
        });
      }
    },

    clear: () =>
      set((state) => {
        state.suggestions = [];
        state.rejected = [];
        state.summary = "";
        state.error = null;
        state.staleId = null;
      }),
  })),
);

/** The ids the server says would still work, from a 404's `detail.available`. */
function availableIds(detail: unknown): string[] {
  if (typeof detail !== "object" || detail === null) return [];
  const available = (detail as { available?: unknown }).available;
  if (!Array.isArray(available)) return [];
  return available.filter((id): id is string => typeof id === "string");
}

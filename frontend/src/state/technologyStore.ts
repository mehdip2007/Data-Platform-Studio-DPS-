/**
 * The technology store — what the *server* has installed, and each
 * technology's settings schema.
 *
 * Never touches the draft. It answers "what could this component be" and "what
 * settings does that technology take", from `GET /v1/technologies` (fetched once
 * per session) and `GET /v1/technologies/{technology}` (fetched once per
 * technology, then cached). The schema is used to *render* `SettingsForm`;
 * nothing in the frontend validates against it (ADR-0017).
 */

import { create } from "zustand";
import { immer } from "zustand/middleware/immer";
import {
  ApiError,
  api,
  type NetworkError,
  type TechnologyDetail,
  type TechnologySummary,
} from "../api/client";

type TechnologyError = ApiError | NetworkError;

/** What is known about one technology's schema. */
export type SchemaEntry =
  | { status: "loading" }
  | { status: "loaded"; detail: TechnologyDetail }
  /** Nothing installed provides it - a validation issue, not a UI failure. */
  | { status: "unknown" }
  | { status: "error"; message: string };

interface TechnologyState {
  /** The installed technologies, sorted by name; null until fetched. */
  installed: TechnologySummary[] | null;
  listError: TechnologyError | null;
  schemas: Record<string, SchemaEntry>;

  /** Fetch the installed list, once. Later calls are no-ops unless the first failed. */
  fetchAll: () => Promise<void>;
  /** Fetch one technology's schema, once. */
  fetchSchema: (technology: string) => Promise<void>;
  /** Forget everything (tests). */
  reset: () => void;
}

let listing: Promise<void> | null = null;

export const useTechnologyStore = create<TechnologyState>()(
  immer((set, get) => ({
    installed: null,
    listError: null,
    schemas: {},

    fetchAll: () => {
      if (listing !== null) return listing;
      listing = (async () => {
        try {
          const response = await api.listTechnologies();
          set((state) => {
            state.installed = response.technologies;
            state.listError = null;
          });
        } catch (err) {
          listing = null;
          set((state) => {
            state.listError = err as TechnologyError;
          });
        }
      })();
      return listing;
    },

    fetchSchema: async (technology) => {
      const known = get().schemas[technology];
      if (technology === "" || (known !== undefined && known.status !== "error")) return;
      set((state) => {
        state.schemas[technology] = { status: "loading" };
      });
      try {
        const detail = await api.getTechnology(technology);
        set((state) => {
          state.schemas[technology] = { status: "loaded", detail };
        });
      } catch (err) {
        set((state) => {
          if (err instanceof ApiError && err.code === "unknown_technology") {
            state.schemas[technology] = { status: "unknown" };
          } else {
            state.schemas[technology] = {
              status: "error",
              message: (err as TechnologyError).message,
            };
          }
        });
      }
    },

    reset: () => {
      listing = null;
      set((state) => {
        state.installed = null;
        state.listError = null;
        state.schemas = {};
      });
    },
  })),
);

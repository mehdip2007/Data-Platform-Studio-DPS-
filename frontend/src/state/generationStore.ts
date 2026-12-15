/**
 * The generation store — rendered artifacts, and why a run was refused.
 *
 * Generation is gated on validation (ADR-0011): a project with errors produces
 * a 422 rather than an empty success. Two different 422s, distinguished by the
 * error code and not by the status, because they have different fixes:
 *
 *   validation_failed  — the project is broken; fix the issues
 *   nothing_generated  — the project is fine, but no installed plugin had a
 *                        template for any of its technologies
 *
 * A client that only looked at the status could not tell a user which of those
 * happened, which is exactly why the codes exist.
 */

import { create } from "zustand";
import { immer } from "zustand/middleware/immer";
import { ApiError, api, type GenerateResponse, type NetworkError } from "../api/client";
import { type ProjectDocument } from "../api/model";

type GenerationError = ApiError | NetworkError;

/** Why a generation run produced nothing, in terms the UI can act on. */
export type Refusal =
  | { kind: "validation_failed"; message: string }
  | { kind: "nothing_generated"; message: string };

interface GenerationState {
  /** Relative path to file content. Empty until a run succeeds. */
  artifacts: Record<string, string>;
  /** Components that did not render, on an otherwise successful run. */
  problems: GenerateResponse["problems"];
  loading: boolean;
  refusal: Refusal | null;
  error: GenerationError | null;
  /** The draft the current artifacts were rendered from, by identity; null when empty. */
  subject: ProjectDocument | null;

  generate: (project: ProjectDocument) => Promise<void>;
  clear: () => void;
}

/** Sequence number of the newest run; `clear` bumps it so an old draft's artifacts never land. */
let latest = 0;

export const useGenerationStore = create<GenerationState>()(
  immer((set) => ({
    artifacts: {},
    problems: [],
    loading: false,
    refusal: null,
    error: null,
    subject: null,

    generate: async (project) => {
      const ticket = ++latest;
      set((state) => {
        state.subject = project;
        state.loading = true;
        state.error = null;
        state.refusal = null;
      });
      try {
        const result = await api.generate(project);
        if (ticket !== latest) return;
        set((state) => {
          state.artifacts = result.artifacts;
          state.problems = result.problems;
          state.loading = false;
        });
      } catch (err) {
        if (ticket !== latest) return;
        set((state) => {
          state.loading = false;
          state.artifacts = {};
          state.problems = [];
          if (err instanceof ApiError && isRefusal(err.code)) {
            state.refusal = { kind: err.code, message: err.message };
          } else {
            state.error = err as GenerationError;
          }
        });
      }
    },

    clear: () => {
      latest++;
      set((state) => {
        state.artifacts = {};
        state.problems = [];
        state.loading = false;
        state.refusal = null;
        state.error = null;
        state.subject = null;
      });
    },
  })),
);

function isRefusal(code: string): code is Refusal["kind"] {
  return code === "validation_failed" || code === "nothing_generated";
}

/**
 * The validation store — the most recent validation report and loading state.
 *
 * Separate from the project store because the report is *derived*: it is the
 * API's answer to a question about the draft, not a part of the draft itself.
 * One store per concern, not one global god-store.
 */

import { create } from "zustand";
import { immer } from "zustand/middleware/immer";
import { api, type ApiError, type NetworkError, type ValidateResult } from "../api/client";

type ValidationError = ApiError | NetworkError;

interface ValidationState {
  /** The most recent validation result, or null if not yet validated. */
  report: ValidateResult | null;
  loading: boolean;
  error: ValidationError | null;

  /** Validate the given project document against the API. */
  validate: (project: unknown) => Promise<void>;
  /** Clear the current report and error. */
  clear: () => void;
}

export const useValidationStore = create<ValidationState>()(
  immer((set) => ({
    report: null,
    loading: false,
    error: null,

    validate: async (project) => {
      set((state) => {
        state.loading = true;
        state.error = null;
      });

      try {
        const result = await api.validate(project);
        set((state) => {
          state.report = result;
          state.loading = false;
        });
      } catch (err) {
        set((state) => {
          state.loading = false;
          state.error = err as ValidationError;
        });
      }
    },

    clear: () =>
      set((state) => {
        state.report = null;
        state.error = null;
      }),
  })),
);

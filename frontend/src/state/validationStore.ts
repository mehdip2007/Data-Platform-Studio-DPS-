/**
 * The validation store — the most recent validation report and loading state.
 *
 * Separate from the project store because the report is *derived*: it is the
 * API's answer to a question about the draft, not a part of the draft itself.
 * One store per concern, not one global god-store.
 *
 * Latest request wins. Validate-on-edit sends a request after every pause in
 * typing, so two can be in flight at once and the older can answer last. Each
 * request takes a sequence number; a response that is not the newest is dropped,
 * so a slow answer about an old draft can never overwrite a fresh one.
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
  /**
   * The draft the current report (or the request in flight) is about, by
   * identity. Lets validate-on-edit skip a draft that has already been asked
   * about, e.g. one the Review step validated straight after accepting a fix.
   */
  subject: unknown;

  /** Validate the given project document against the API. */
  validate: (project: unknown) => Promise<void>;
  /** Clear the current report and error, and ignore any request still in flight. */
  clear: () => void;
}

/** Sequence number of the newest request. Module state, not store state: it is never rendered. */
let latest = 0;

export const useValidationStore = create<ValidationState>()(
  immer((set) => ({
    report: null,
    loading: false,
    error: null,
    subject: null,

    validate: async (project) => {
      const ticket = ++latest;
      set((state) => {
        state.subject = project;
        state.loading = true;
        state.error = null;
      });

      try {
        const result = await api.validate(project);
        if (ticket !== latest) return;
        set((state) => {
          state.report = result;
          state.loading = false;
        });
      } catch (err) {
        if (ticket !== latest) return;
        set((state) => {
          state.loading = false;
          state.error = err as ValidationError;
        });
      }
    },

    clear: () => {
      latest++;
      set((state) => {
        state.report = null;
        state.error = null;
        state.loading = false;
        state.subject = null;
      });
    },
  })),
);

/**
 * The persistence store — saved projects and their version history.
 *
 * Two numbers per version, and they are not the same number:
 *
 *   version         the author's own string, e.g. "0.1.0". NOT unique — nothing
 *                   requires changing it between saves, so three versions may
 *                   all say 0.1.0.
 *   version_number  the repository's counter. 1-based, unique per project, and
 *                   the only unambiguous address for one version.
 *
 * The UI shows both for exactly that reason. Loading by `version` gets the
 * *newest* version carrying that string; loading by `version_number` gets the
 * one you named. See docs/backend/overview.md.
 *
 * Saving is append-only (ADR-0012): every save inserts a new version and nothing
 * is ever overwritten, so rollback is "load version N, save it".
 */

import { create } from "zustand";
import { immer } from "zustand/middleware/immer";
import {
  ApiError,
  api,
  type NetworkError,
  type ProjectSummary,
  type SavedVersion,
  type VersionEntry,
} from "../api/client";
import { type ProjectDocument } from "../api/model";

type PersistenceError = ApiError | NetworkError;

/** A save refused because someone else got there first. */
export interface Conflict {
  name: string;
  /** The version this client thought was newest. */
  expected: number;
  /** The version that actually is. Load this one. */
  actual: number;
  message: string;
}

interface PersistenceState {
  projects: ProjectSummary[];
  /**
   * The version_number this draft came from, or null for a draft that has never
   * been saved or loaded. Sent as If-Match on the next save, which is what makes
   * a lost edit impossible rather than merely unlikely (ADR-0016).
   */
  baseVersion: number | null;
  /** Set when the last save was refused. Cleared on the next successful save. */
  conflict: Conflict | null;
  /** The version list for `selected`, newest first. */
  versions: VersionEntry[];
  selected: string | null;
  /** The version the last save produced, for a confirmation line. */
  lastSaved: SavedVersion | null;
  loading: boolean;
  saving: boolean;
  error: PersistenceError | null;

  save: (project: ProjectDocument) => Promise<void>;
  /** Load the version a conflict named, and rebase the draft onto it. */
  resolveConflict: (onLoaded: (doc: ProjectDocument) => void) => Promise<void>;
  listProjects: () => Promise<void>;
  openVersions: (name: string) => Promise<void>;
  load: (
    name: string,
    versionNumber: number,
    onLoaded: (doc: ProjectDocument) => void,
  ) => Promise<void>;
  clear: () => void;
}

export const usePersistenceStore = create<PersistenceState>()(
  immer((set, get) => ({
    projects: [],
    versions: [],
    selected: null,
    lastSaved: null,
    baseVersion: null,
    conflict: null,
    loading: false,
    saving: false,
    error: null,

    save: async (project) => {
      set((state) => {
        state.saving = true;
        state.error = null;
        state.conflict = null;
      });
      try {
        const saved = await api.saveProject(project, get().baseVersion);
        set((state) => {
          state.lastSaved = saved;
          // The draft is now derived from what we just wrote, so that is what the
          // next save must match.
          state.baseVersion = saved.version_number;
          state.saving = false;
        });
        // The history the user is looking at is now one version out of date.
        if (get().selected === saved.name) await get().openVersions(saved.name);
      } catch (err) {
        // A conflict is not a failure of the request - it is news about the world,
        // and it carries the version to load. Kept separate from `error` so the UI
        // can offer recovery rather than just an apology.
        if (err instanceof ApiError && err.code === "version_conflict") {
          const detail = conflictDetail(err.detail);
          set((state) => {
            state.saving = false;
            state.conflict = detail && { ...detail, message: err.message };
          });
          return;
        }
        set((state) => {
          state.saving = false;
          state.error = err as PersistenceError;
        });
      }
    },

    /** Adopt the version a conflict pointed at: load it, and rebase on it. */
    resolveConflict: async (onLoaded) => {
      const conflict = get().conflict;
      if (conflict === null) return;
      await get().load(conflict.name, conflict.actual, onLoaded);
      set((state) => {
        state.conflict = null;
      });
    },

    listProjects: async () => {
      set((state) => {
        state.loading = true;
        state.error = null;
      });
      try {
        const result = await api.listProjects();
        set((state) => {
          state.projects = result.projects;
          state.loading = false;
        });
      } catch (err) {
        set((state) => {
          state.loading = false;
          state.error = err as PersistenceError;
        });
      }
    },

    openVersions: async (name) => {
      set((state) => {
        state.loading = true;
        state.selected = name;
        state.error = null;
      });
      try {
        const result = await api.listVersions(name);
        set((state) => {
          state.versions = result.versions;
          state.loading = false;
        });
      } catch (err) {
        set((state) => {
          state.loading = false;
          state.versions = [];
          state.error = err as PersistenceError;
        });
      }
    },

    load: async (name, versionNumber, onLoaded) => {
      set((state) => {
        state.loading = true;
        state.error = null;
      });
      try {
        // By version_number, never by the version string: the string is not
        // unique, so "load version 0.1.0" cannot mean one thing.
        const body = await api.loadVersion(name, versionNumber);
        onLoaded(body.project as ProjectDocument);
        set((state) => {
          state.loading = false;
          // Loading rebases the draft: from here, edits are derived from this
          // version, so this is what the next save must match.
          state.baseVersion = body.versionNumber ?? versionNumber;
          state.conflict = null;
        });
      } catch (err) {
        set((state) => {
          state.loading = false;
          state.error = err as PersistenceError;
        });
      }
    },

    clear: () =>
      set((state) => {
        state.projects = [];
        state.versions = [];
        state.selected = null;
        state.lastSaved = null;
        state.baseVersion = null;
        state.conflict = null;
        state.error = null;
      }),
  })),
);

/** Pull the three numbers out of a 409's `detail`, or null if it is not shaped as expected. */
function conflictDetail(detail: unknown): Omit<Conflict, "message"> | null {
  if (typeof detail !== "object" || detail === null) return null;
  const { name, expected, actual } = detail as Record<string, unknown>;
  if (typeof name !== "string" || typeof expected !== "number" || typeof actual !== "number") {
    return null;
  }
  return { name, expected, actual };
}

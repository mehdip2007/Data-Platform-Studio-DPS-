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
  type ApiError,
  api,
  type NetworkError,
  type ProjectSummary,
  type SavedVersion,
  type VersionEntry,
} from "../api/client";
import { type ProjectDocument } from "../api/model";

type PersistenceError = ApiError | NetworkError;

interface PersistenceState {
  projects: ProjectSummary[];
  /** The version list for `selected`, newest first. */
  versions: VersionEntry[];
  selected: string | null;
  /** The version the last save produced, for a confirmation line. */
  lastSaved: SavedVersion | null;
  loading: boolean;
  saving: boolean;
  error: PersistenceError | null;

  save: (project: ProjectDocument) => Promise<void>;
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
    loading: false,
    saving: false,
    error: null,

    save: async (project) => {
      set((state) => {
        state.saving = true;
        state.error = null;
      });
      try {
        const saved = await api.saveProject(project);
        set((state) => {
          state.lastSaved = saved;
          state.saving = false;
        });
        // The history the user is looking at is now one version out of date.
        if (get().selected === saved.name) await get().openVersions(saved.name);
      } catch (err) {
        set((state) => {
          state.saving = false;
          state.error = err as PersistenceError;
        });
      }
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
        state.error = null;
      }),
  })),
);

/**
 * The project builder store — the draft project the Wizard is building.
 *
 * One Zustand store with the Immer middleware, because the project document is
 * deeply nested (components[].ports[], connections[], environments[].variables)
 * and Immer makes updating `components[2].ports[0].host_port` ergonomic without
 * manual spread. The store holds the draft in the canonical document shape;
 * `toDocument()` produces the exact wire format the API expects.
 *
 * Editing the form never touches the network. Validation is an explicit action
 * (the Validate button on the Review step), not a keystroke-time request.
 */

import { create } from "zustand";
import { immer } from "zustand/middleware/immer";
import {
  type Component,
  type Connection,
  type Environment,
  type ProjectDocument,
  type StackCategory,
  emptyProject,
} from "../api/model";

interface ProjectState {
  /** The draft being built. */
  project: ProjectDocument;

  // --- Metadata ---
  setMeta: (fields: Partial<Pick<ProjectDocument, "name" | "display_name" | "description" | "version">>) => void;

  // --- Components ---
  addComponent: () => void;
  updateComponent: (index: number, fields: Partial<Component>) => void;
  removeComponent: (index: number) => void;
  moveComponent: (from: number, to: number) => void;

  // --- Connections ---
  addConnection: (connection: Connection) => void;
  updateConnection: (index: number, fields: Partial<Connection>) => void;
  removeConnection: (index: number) => void;

  // --- Environments ---
  addEnvironment: (env: Environment) => void;
  updateEnvironment: (index: number, fields: Partial<Environment>) => void;
  removeEnvironment: (index: number) => void;

  // --- Lifecycle ---
  reset: () => void;
  loadDocument: (doc: ProjectDocument) => void;

  /** Selector: the draft as the canonical wire-format document. */
  toDocument: () => ProjectDocument;
}

/** A blank component with a generated placeholder id. */
function blankComponent(): Component {
  return {
    id: "",
    technology: "",
    category: "storage",
  };
}

export const useProjectStore = create<ProjectState>()(
  immer((set, get) => ({
    project: emptyProject(),

    setMeta: (fields) =>
      set((state) => {
        Object.assign(state.project, fields);
      }),

    addComponent: () =>
      set((state) => {
        state.project.components.push(blankComponent());
      }),

    updateComponent: (index, fields) =>
      set((state) => {
        const component = state.project.components[index];
        if (component) Object.assign(component, fields);
      }),

    removeComponent: (index) =>
      set((state) => {
        state.project.components.splice(index, 1);
      }),

    moveComponent: (from, to) =>
      set((state) => {
        const [moved] = state.project.components.splice(from, 1);
        if (moved) state.project.components.splice(to, 0, moved);
      }),

    addConnection: (connection) =>
      set((state) => {
        if (!state.project.connections) state.project.connections = [];
        state.project.connections.push(connection);
      }),

    updateConnection: (index, fields) =>
      set((state) => {
        const conn = state.project.connections?.[index];
        if (conn) Object.assign(conn, fields);
      }),

    removeConnection: (index) =>
      set((state) => {
        state.project.connections?.splice(index, 1);
      }),

    addEnvironment: (env) =>
      set((state) => {
        if (!state.project.environments) state.project.environments = [];
        state.project.environments.push(env);
      }),

    updateEnvironment: (index, fields) =>
      set((state) => {
        const env = state.project.environments?.[index];
        if (env) Object.assign(env, fields);
      }),

    removeEnvironment: (index) =>
      set((state) => {
        state.project.environments?.splice(index, 1);
      }),

    reset: () =>
      set((state) => {
        state.project = emptyProject();
      }),

    loadDocument: (doc) =>
      set((state) => {
        state.project = doc;
      }),

    toDocument: () => get().project,
  })),
);

/**
 * Convenience selectors for components that only need one slice.
 * Using these avoids re-rendering on unrelated store updates.
 */
export const componentIds = (state: ProjectState): string[] =>
  state.project.components.map((c) => c.id).filter(Boolean);

export const stackCategories: readonly StackCategory[] = [
  "storage",
  "streaming",
  "processing",
  "transformation",
  "scheduling",
  "warehouse",
  "visualization",
  "monitoring",
  "observability",
  "data_quality",
  "machine_learning",
  "lakehouse",
] as const;

/**
 * The project builder store — the draft project the Wizard is building.
 *
 * One Zustand store with the Immer middleware, because the project document is
 * deeply nested (components[].ports[], connections[], environments[].variables)
 * and Immer makes updating `components[2].ports[0].host_port` ergonomic without
 * manual spread. The store holds the draft in the canonical document shape;
 * `toDocument()` produces the exact wire format the API expects.
 *
 * Editing the form never touches the network itself. `useAutoValidate` watches
 * this store and validates the draft after a pause in editing; this store does
 * not know that happens.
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
import { readPositions, writePositions, type Position } from "../canvas/layout";

interface ProjectState {
  /** The draft being built. */
  project: ProjectDocument;

  // --- Metadata ---
  setMeta: (fields: Partial<Pick<ProjectDocument, "name" | "display_name" | "description" | "version">>) => void;

  // --- Components ---
  addComponent: () => void;
  /**
   * Merge fields into a component. Changing its `id` carries its connections
   * and its Canvas position along, so a rename never strands them.
   */
  updateComponent: (index: number, fields: Partial<Component>) => void;
  /** Remove a component, every connection to or from it, and its Canvas position. */
  removeComponent: (index: number) => void;
  /** Record where the user placed a component on the Canvas (ADR-0019). */
  setPosition: (componentId: string, position: Position) => void;
  /**
   * Set one key of a component's settings, or remove it with `undefined` - so
   * the plugin's default applies, rather than the default being written into
   * the document as if the author had chosen it (ADR-0017).
   */
  setComponentSetting: (index: number, key: string, value: unknown) => void;
  /** Replace a component's settings wholesale; `undefined` removes them. */
  setComponentSettings: (index: number, settings: Record<string, unknown> | undefined) => void;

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
  /**
   * Replace the draft wholesale - after an accept, a load, or a rollback.
   *
   * Every other action edits the draft in place; this one swaps it. A view that
   * refers to components by position (the Canvas selects by index) cannot tell
   * those apart from the outside, because Immer gives every edit a new object.
   * So this is the one place that announces a swap, with the draft before and
   * after; `onReplace` listeners hear about it.
   */
  loadDocument: (doc: ProjectDocument) => void;
  /** Hear about every wholesale replacement. Returns an unsubscribe function. */
  onReplace: (listener: (before: ProjectDocument, after: ProjectDocument) => void) => () => void;

  /** Selector: the draft as the canonical wire-format document. */
  toDocument: () => ProjectDocument;
}

type ReplaceListener = (before: ProjectDocument, after: ProjectDocument) => void;

/** Listeners told when `loadDocument` swaps the draft. Module state: never rendered. */
const replaceListeners = new Set<ReplaceListener>();

/** A blank component with a generated placeholder id. */
function blankComponent(): Component {
  return {
    id: "",
    technology: "",
    category: "storage",
  };
}

/**
 * Whether no remaining component has this id. A rename or removal only carries
 * connections and positions with it when the id was the component's alone - with
 * a duplicate (a validation error the user is mid-way through fixing), they
 * belong to the other component just as much.
 *
 * The empty id is treated like any other, so clearing an ID field and typing a
 * new one keeps the component's connections and position throughout.
 */
function isUnique(project: ProjectDocument, id: string): boolean {
  return !project.components.some((c) => c.id === id);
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
        if (!component) return;
        const before = component.id;
        Object.assign(component, fields);
        if (fields.id !== undefined && fields.id !== before && isUnique(state.project, before)) {
          for (const connection of state.project.connections ?? []) {
            if (connection.source === before) connection.source = fields.id;
            if (connection.target === before) connection.target = fields.id;
          }
          const positions = readPositions(state.project);
          const position = positions[before];
          if (position) {
            delete positions[before];
            positions[fields.id] = position;
            writePositions(state.project, positions);
          }
        }
      }),

    removeComponent: (index) =>
      set((state) => {
        const removed = state.project.components[index];
        if (!removed) return;
        state.project.components.splice(index, 1);
        if (!isUnique(state.project, removed.id)) return;
        if (state.project.connections) {
          state.project.connections = state.project.connections.filter(
            (c) => c.source !== removed.id && c.target !== removed.id,
          );
        }
        const positions = readPositions(state.project);
        if (positions[removed.id]) {
          delete positions[removed.id];
          writePositions(state.project, positions);
        }
      }),

    setPosition: (componentId, position) =>
      set((state) => {
        if (!state.project.components.some((c) => c.id === componentId)) return;
        const positions = readPositions(state.project);
        positions[componentId] = { x: position.x, y: position.y };
        writePositions(state.project, positions);
      }),

    setComponentSetting: (index, key, value) =>
      set((state) => {
        const component = state.project.components[index];
        if (!component) return;
        const settings = { ...(component.settings ?? {}) };
        if (value === undefined) delete settings[key];
        else settings[key] = value;
        if (Object.keys(settings).length === 0) delete component.settings;
        else component.settings = settings;
      }),

    setComponentSettings: (index, settings) =>
      set((state) => {
        const component = state.project.components[index];
        if (!component) return;
        if (settings === undefined || Object.keys(settings).length === 0) {
          delete component.settings;
        } else {
          component.settings = settings;
        }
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

    loadDocument: (doc) => {
      const before = get().project;
      set((state) => {
        state.project = doc;
      });
      for (const listener of replaceListeners) listener(before, doc);
    },

    onReplace: (listener) => {
      replaceListeners.add(listener);
      return () => {
        replaceListeners.delete(listener);
      };
    },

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

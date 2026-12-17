/**
 * The draft as React Flow nodes and edges - a pure function of the draft, the
 * latest validation report, and what is selected (ADR-0020).
 *
 * React Flow is controlled: these arrays are recomputed from `projectStore` on
 * every render and are never edited in place. Nothing here is a second copy of
 * the project.
 *
 * Node ids are component *indices*, not component ids: a component's id is
 * editable, and keying by it would remount the node (and lose focus) on every
 * keystroke of a rename. Edge ids are indices too; an edge's connection is
 * carried in its `data` so a removal can be matched against the current draft
 * rather than a possibly stale index.
 */

import type { Edge, Node } from "@xyflow/react";
import type { Component, Connection, ProjectDocument } from "../api/model";
import type { Issue, ValidateResult } from "../api/client";
import { positionOf, readPositions, type Position, type Positions } from "./layout";

export type Selection =
  | { kind: "component"; index: number }
  | { kind: "connection"; index: number }
  | null;

export interface ComponentNodeData extends Record<string, unknown> {
  component: Component;
  issues: Issue[];
  /** True when a suggestion the user is looking at would change this component. */
  spotlighted: boolean;
}

export type ComponentNode = Node<ComponentNodeData, "component">;

export interface ConnectionEdgeData extends Record<string, unknown> {
  connection: Connection;
}

export type ConnectionEdge = Edge<ConnectionEdgeData>;

export const nodeId = (index: number): string => `c${index}`;
export const edgeId = (index: number): string => `e${index}`;

/** The component index a node id names, or -1 if it is not one of ours. */
export function indexOfNode(id: string): number {
  const match = /^c(\d+)$/.exec(id);
  return match ? Number(match[1]) : -1;
}

/** The connection index an edge id names, or -1. */
export function indexOfEdge(id: string): number {
  const match = /^e(\d+)$/.exec(id);
  return match ? Number(match[1]) : -1;
}

/** The issues that name this component. */
export function issuesFor(report: ValidateResult | null, componentId: string): Issue[] {
  if (report === null || componentId === "") return [];
  return report.issues.filter((issue) => issue.components.includes(componentId));
}

function plural(count: number, word: string): string {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}

/**
 * How a node announces itself: who it is, what it is, whether anything is wrong,
 * and whether the suggestion the user is looking at would change it.
 */
export function describeComponent(
  component: Component,
  issues: Issue[],
  spotlighted = false,
): string {
  const name = component.id || "unnamed component";
  const technology = component.technology || "no technology";
  const problems = issues.length === 0 ? "no issues" : plural(issues.length, "issue");
  const fix = spotlighted ? ", in the selected fix" : "";
  return `${name}: ${technology}, ${component.category}, ${problems}${fix}`;
}

/** How an edge announces itself. */
export function describeConnection(connection: Connection): string {
  return `${connection.source || "?"} ${connection.role || "(no role)"} ${connection.target || "?"}`;
}

/**
 * `highlighted` is the set of component ids a focused suggestion would change -
 * the Canvas's way of pointing at "these nodes" without selecting them.
 */
export function toNodes(
  project: ProjectDocument,
  report: ValidateResult | null,
  selection: Selection,
  dragging: Positions = {},
  highlighted: ReadonlySet<string> = new Set(),
): ComponentNode[] {
  const stored = readPositions(project);
  return project.components.map((component, index) => {
    const id = nodeId(index);
    const issues = issuesFor(report, component.id);
    const position: Position = dragging[id] ?? positionOf(project, index, stored);
    const spotlighted = highlighted.has(component.id);
    return {
      id,
      type: "component",
      position,
      data: { component, issues, spotlighted },
      selected: selection?.kind === "component" && selection.index === index,
      ariaLabel: describeComponent(component, issues, spotlighted),
    };
  });
}

export function toEdges(project: ProjectDocument, selection: Selection): ConnectionEdge[] {
  // A connection names components by id; the node for an id is its first holder.
  const nodeFor = new Map<string, string>();
  project.components.forEach((component, index) => {
    if (component.id !== "" && !nodeFor.has(component.id)) nodeFor.set(component.id, nodeId(index));
  });

  const edges: ConnectionEdge[] = [];
  (project.connections ?? []).forEach((connection, index) => {
    const source = nodeFor.get(connection.source);
    const target = nodeFor.get(connection.target);
    if (source === undefined || target === undefined) return;
    edges.push({
      id: edgeId(index),
      source,
      target,
      label: connection.role || "(no role)",
      data: { connection },
      selected: selection?.kind === "connection" && selection.index === index,
      ariaLabel: describeConnection(connection),
    });
  });
  return edges;
}

/**
 * Carry a selection across a document that was replaced wholesale - an accepted
 * fix, a loaded version. Selection is by index, and an accept can insert or
 * remove components, so the index alone would now mean a different component.
 * The component *id* is what the user had selected; find where it went.
 */
export function carrySelection(selection: Selection, before: ProjectDocument, after: ProjectDocument): Selection {
  if (selection === null) return null;
  if (selection.kind === "connection") {
    const was = before.connections?.[selection.index];
    if (!was) return null;
    const index = (after.connections ?? []).findIndex(
      (c) => c.source === was.source && c.target === was.target && c.role === was.role,
    );
    return index === -1 ? null : { kind: "connection", index };
  }
  const id = before.components[selection.index]?.id;
  if (id === undefined) return null;
  const index = after.components.findIndex((c) => c.id === id);
  return index === -1 ? null : { kind: "component", index };
}

/**
 * Why a new connection cannot be added, or null if it can. These are not
 * validation rules - the core refuses to construct a project with a self-loop or
 * a duplicate edge at all, so the server would answer 422 rather than an issue.
 * The Canvas does not create a document that cannot be a project.
 */
export function connectionRefusal(
  project: ProjectDocument,
  connection: Connection,
): string | null {
  if (connection.source === connection.target) {
    return "A component cannot connect to itself.";
  }
  const duplicate = (project.connections ?? []).some(
    (c) =>
      c.source === connection.source &&
      c.target === connection.target &&
      c.role === connection.role,
  );
  if (duplicate) {
    return `${connection.source} already ${connection.role} ${connection.target}.`;
  }
  return null;
}

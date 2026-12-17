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

/** How a node announces itself: who it is, what it is, and whether anything is wrong. */
export function describeComponent(component: Component, issues: Issue[]): string {
  const name = component.id || "unnamed component";
  const technology = component.technology || "no technology";
  const problems = issues.length === 0 ? "no issues" : plural(issues.length, "issue");
  return `${name}: ${technology}, ${component.category}, ${problems}`;
}

/** How an edge announces itself. */
export function describeConnection(connection: Connection): string {
  return `${connection.source || "?"} ${connection.role || "(no role)"} ${connection.target || "?"}`;
}

export function toNodes(
  project: ProjectDocument,
  report: ValidateResult | null,
  selection: Selection,
  dragging: Positions = {},
): ComponentNode[] {
  const stored = readPositions(project);
  return project.components.map((component, index) => {
    const id = nodeId(index);
    const issues = issuesFor(report, component.id);
    const position: Position = dragging[id] ?? positionOf(project, index, stored);
    return {
      id,
      type: "component",
      position,
      data: { component, issues },
      selected: selection?.kind === "component" && selection.index === index,
      ariaLabel: describeComponent(component, issues),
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

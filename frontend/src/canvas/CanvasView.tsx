/**
 * The Canvas - the draft as a node graph (ADR-0020).
 *
 * React Flow is *controlled*. Its nodes and edges are computed from
 * `projectStore` on every render (`graph.ts`), and each change it reports is
 * turned into a store action:
 *
 *   position, dragging      -> local state only, so the node follows the pointer
 *   position, not dragging  -> setPosition (a drop, or an arrow-key move)
 *   remove (node)           -> removeComponent (its connections and position go too)
 *   remove (edge)           -> removeConnection
 *   select                  -> local selection, which drives the side panel
 *   connect                 -> addConnection with the default role
 *
 * Selection is not part of the draft, so it is local. Intermediate drag
 * positions are local too: writing every pixel into the draft would restart the
 * validate-on-edit debounce on every frame.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Background,
  Controls,
  ReactFlow,
  type Connection as FlowConnection,
  type EdgeChange,
  type NodeChange,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useProjectStore } from "../state/projectStore";
import { useValidationStore } from "../state/validationStore";
import { ComponentNode } from "./ComponentNode";
import { SidePanel, DEFAULT_ROLE } from "./SidePanel";
import {
  carrySelection,
  connectionRefusal,
  indexOfEdge,
  indexOfNode,
  toEdges,
  toNodes,
  type ComponentNode as ComponentNodeType,
  type ConnectionEdge,
  type Selection,
} from "./graph";
import type { Positions } from "./layout";

/**
 * When `projectStore` swaps the draft (`loadDocument`), map the selection onto
 * the new document - see `carrySelection`.
 *
 * The swap is announced outside React, where only the latest rendered
 * `selection` is reachable, so it is mirrored into a ref. The subscription is
 * made once.
 */
function useCarrySelection(
  selection: Selection,
  setSelection: (next: Selection) => void,
): void {
  const current = useRef<Selection>(selection);
  useEffect(() => {
    current.current = selection;
  }, [selection]);
  useEffect(
    () =>
      useProjectStore.getState().onReplace((before, after) => {
        setSelection(carrySelection(current.current, before, after));
      }),
    [setSelection],
  );
}

const NODE_TYPES = { component: ComponentNode };
const DELETE_KEYS = ["Backspace", "Delete"];

export function CanvasView() {
  const project = useProjectStore((s) => s.project);
  const report = useValidationStore((s) => s.report);
  const setPosition = useProjectStore((s) => s.setPosition);
  const removeComponent = useProjectStore((s) => s.removeComponent);
  const removeConnection = useProjectStore((s) => s.removeConnection);
  const addConnection = useProjectStore((s) => s.addConnection);

  const [selection, setSelection] = useState<Selection>(null);
  const [dragging, setDragging] = useState<Positions>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [spotlight, setSpotlight] = useState<ReadonlySet<string>>(new Set());

  const nodes = toNodes(project, report, selection, dragging, spotlight);
  const edges = toEdges(project, selection);

  // The draft can be replaced wholesale - an accepted fix, a loaded version -
  // and an accept can insert or remove components. Keep pointing at the component
  // the user had selected, by id rather than by index.
  useCarrySelection(selection, setSelection);

  const onNodesChange = useCallback(
    (changes: NodeChange<ComponentNodeType>[]) => {
      const { project } = useProjectStore.getState();
      const removed: number[] = [];
      let next: Selection | undefined;

      for (const change of changes) {
        if (change.type === "position") {
          if (change.dragging && change.position) {
            const position = change.position;
            setDragging((d) => ({ ...d, [change.id]: position }));
            continue;
          }
          const final = change.position ?? dragging[change.id];
          const component = project.components[indexOfNode(change.id)];
          if (final && component) setPosition(component.id, final);
          setDragging((d) => {
            const rest = { ...d };
            delete rest[change.id];
            return rest;
          });
        } else if (change.type === "remove") {
          removed.push(indexOfNode(change.id));
        } else if (change.type === "select") {
          const index = indexOfNode(change.id);
          if (change.selected) next = { kind: "component", index };
          else if (next === undefined && selection?.kind === "component" && selection.index === index)
            next = null;
        }
      }

      for (const index of removed.filter((i) => i >= 0).sort((a, b) => b - a)) {
        removeComponent(index);
      }
      if (removed.length > 0) next = null;
      if (next !== undefined) setSelection(next);
    },
    [dragging, selection, setPosition, removeComponent],
  );

  const onEdgesChange = useCallback(
    (changes: EdgeChange<ConnectionEdge>[]) => {
      const removed: number[] = [];
      let next: Selection | undefined;
      for (const change of changes) {
        if (change.type === "remove") {
          removed.push(indexOfEdge(change.id));
        } else if (change.type === "select") {
          const index = indexOfEdge(change.id);
          if (change.selected) next = { kind: "connection", index };
          else if (
            next === undefined &&
            selection?.kind === "connection" &&
            selection.index === index
          )
            next = null;
        }
      }
      for (const index of removed.filter((i) => i >= 0).sort((a, b) => b - a)) {
        removeConnection(index);
      }
      if (removed.length > 0) next = null;
      if (next !== undefined) setSelection(next);
    },
    [selection, removeConnection],
  );

  const onConnect = useCallback(
    (params: FlowConnection) => {
      const { project } = useProjectStore.getState();
      const source = project.components[indexOfNode(params.source)]?.id ?? "";
      const target = project.components[indexOfNode(params.target)]?.id ?? "";
      if (source === "" || target === "") {
        setNotice("Give both components an ID before connecting them.");
        return;
      }
      const connection = { source, target, role: DEFAULT_ROLE };
      const refusal = connectionRefusal(project, connection);
      if (refusal) {
        setNotice(refusal);
        return;
      }
      setNotice(null);
      addConnection(connection);
      setSelection({ kind: "connection", index: project.connections?.length ?? 0 });
    },
    [addConnection],
  );

  return (
    <main className="canvas">
      <h2 className="visually-hidden">Canvas</h2>
      <div className="canvas__graph">
        {project.components.length === 0 ? (
          <p className="canvas__empty">
            No components yet. Use “Add component” to place the first one.
          </p>
        ) : null}
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={NODE_TYPES}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          onConnect={onConnect}
          deleteKeyCode={DELETE_KEYS}
          nodesFocusable
          edgesFocusable
          fitView
          aria-label="Architecture graph"
        >
          <Background />
          <Controls />
        </ReactFlow>
        <p className="canvas__notice" role="status" aria-live="polite">
          {notice ?? ""}
        </p>
      </div>
      <SidePanel
        selection={selection}
        onSelect={setSelection}
        onHighlight={(ids) => setSpotlight(new Set(ids ?? []))}
      />
    </main>
  );
}

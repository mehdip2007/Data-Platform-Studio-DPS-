/**
 * One component on the Canvas: its id, technology and category, and how many
 * issues name it - as text, never colour alone (WCAG 1.4.1).
 *
 * When a suggested fix would change this component, the node says so with a
 * marker (and its accessible name does too - see `graph.ts`), so highlighting is
 * never carried by the outline alone.
 *
 * The node's accessible name is set by `graph.ts` (`ariaLabel`), on the element
 * React Flow makes focusable, so this markup is presentational.
 */

import { Handle, Position, type NodeProps } from "@xyflow/react";
import type { ComponentNode as ComponentNodeType } from "./graph";

export function ComponentNode({ data, selected }: NodeProps<ComponentNodeType>) {
  const { component, issues, spotlighted } = data;
  const errors = issues.filter((i) => i.severity === "error").length;
  const tone = errors > 0 ? "error" : issues.length > 0 ? "warning" : "ok";

  return (
    <div
      className={`canvas-node canvas-node--${tone}${selected ? " canvas-node--selected" : ""}${
        spotlighted ? " canvas-node--spotlight" : ""
      }`}
      aria-hidden="true"
    >
      <Handle type="target" position={Position.Left} />
      <div className="canvas-node__id">{component.id || "(unnamed)"}</div>
      <div className="canvas-node__technology">{component.technology || "no technology"}</div>
      <div className="canvas-node__category">{component.category}</div>
      {spotlighted ? <div className="canvas-node__fix">in selected fix</div> : null}
      {issues.length > 0 ? (
        <div className="canvas-node__issues">
          {issues.length} issue{issues.length === 1 ? "" : "s"}
        </div>
      ) : null}
      <Handle type="source" position={Position.Right} />
    </div>
  );
}

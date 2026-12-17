/**
 * The Canvas side panel - the keyboard path for every structural edit (ADR-0020).
 *
 * A user never has to drag: "Add component" adds one; a selected component is
 * edited with the same `ComponentFields` the Wizard shows, connected with
 * "Connect to...", and removed with a button. Its connections are listed as
 * buttons that select them - a path to an edge that does not depend on the edge
 * being drawn or hit. A selected connection's role, source and target are
 * selects. The selected component's issues are listed
 * with their remedies.
 *
 * Every edit is a `projectStore` action, exactly like the Wizard's form. The
 * panel holds no copy of the draft.
 */

import { useId, useState } from "react";
import { useShallow } from "zustand/react/shallow";
import { useProjectStore } from "../state/projectStore";
import { useValidationStore } from "../state/validationStore";
import { ComponentFields } from "../components/ComponentFields";
import { IssueList } from "../components/IssueList";
import { SelectField } from "../components/Field";
import { CONNECTION_ROLES } from "../api/model";
import { connectionRefusal, describeConnection, issuesFor, type Selection } from "./graph";

/** The role a new connection gets: the least specific one (ADR-0020). */
export const DEFAULT_ROLE = "depends-on";

interface SidePanelProps {
  selection: Selection;
  onSelect: (selection: Selection) => void;
}

export function SidePanel({ selection, onSelect }: SidePanelProps) {
  const addComponent = useProjectStore((s) => s.addComponent);
  const count = useProjectStore((s) => s.project.components.length);

  return (
    <aside className="canvas__panel" aria-label="Selection">
      <button
        type="button"
        onClick={() => {
          addComponent();
          onSelect({ kind: "component", index: count });
        }}
      >
        + Add component
      </button>

      {selection?.kind === "component" ? (
        <ComponentPanel index={selection.index} onSelect={onSelect} />
      ) : selection?.kind === "connection" ? (
        <ConnectionPanel index={selection.index} onSelect={onSelect} />
      ) : (
        <p className="canvas__hint">
          Select a component or connection to edit it. Tab to the graph, then use Tab to move
          between nodes, Enter to select, arrow keys to move a selected node, and Delete to remove
          it.
        </p>
      )}
    </aside>
  );
}

function ComponentPanel({ index, onSelect }: { index: number; onSelect: (s: Selection) => void }) {
  const component = useProjectStore((s) => s.project.components[index]);
  const removeComponent = useProjectStore((s) => s.removeComponent);
  const report = useValidationStore((s) => s.report);

  if (!component) return null;
  const issues = issuesFor(report, component.id);

  return (
    <section className="canvas__section" aria-labelledby={`canvas-component-${index}`}>
      <h3 id={`canvas-component-${index}`}>Component {component.id || index + 1}</h3>
      <ComponentFields index={index} component={component} />
      <ConnectionLinks componentId={component.id} onSelect={onSelect} />
      <ConnectTo index={index} onSelect={onSelect} />
      <h4>Issues</h4>
      {report === null ? (
        <p className="canvas__hint">Not validated yet.</p>
      ) : (
        <IssueList issues={issues} />
      )}
      <button
        type="button"
        className="component-card__remove"
        onClick={() => {
          removeComponent(index);
          onSelect(null);
        }}
      >
        Remove component
      </button>
    </section>
  );
}

/** The connections to and from a component, each one a way to select it. */
function ConnectionLinks({
  componentId,
  onSelect,
}: {
  componentId: string;
  onSelect: (s: Selection) => void;
}) {
  const connections = useProjectStore(useShallow((s) => s.project.connections ?? []));
  if (componentId === "") return null;
  const mine = connections
    .map((connection, index) => ({ connection, index }))
    .filter(({ connection }) => connection.source === componentId || connection.target === componentId);
  if (mine.length === 0) return null;

  return (
    <>
      <h4>Connections</h4>
      <ul className="canvas__connections">
        {mine.map(({ connection, index }) => (
          <li key={index}>
            <button type="button" onClick={() => onSelect({ kind: "connection", index })}>
              {describeConnection(connection)}
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

/** Connect the selected component to another one, without a pointer. */
function ConnectTo({ index, onSelect }: { index: number; onSelect: (s: Selection) => void }) {
  const source = useProjectStore((s) => s.project.components[index]?.id ?? "");
  const others = useProjectStore(
    useShallow((s) =>
      s.project.components.map((c) => c.id).filter((id) => id !== "" && id !== source),
    ),
  );
  const project = useProjectStore((s) => s.project);
  const addConnection = useProjectStore((s) => s.addConnection);
  const [target, setTarget] = useState("");
  const [role, setRole] = useState<string>(DEFAULT_ROLE);
  const [refusal, setRefusal] = useState<string | null>(null);
  const errorId = useId();

  if (source === "") {
    return <p className="canvas__hint">Give this component an ID to connect it.</p>;
  }
  if (others.length === 0) {
    return <p className="canvas__hint">Add another named component to connect this one to.</p>;
  }

  const chosen = others.includes(target) ? target : others[0];

  return (
    <fieldset className="canvas__connect">
      <legend>Connect to…</legend>
      <SelectField label="Target" value={chosen} onChange={setTarget} options={others} />
      <SelectField label="Role" value={role} onChange={setRole} options={CONNECTION_ROLES} />
      <button
        type="button"
        aria-describedby={refusal ? errorId : undefined}
        onClick={() => {
          const connection = { source, target: chosen, role };
          const why = connectionRefusal(project, connection);
          setRefusal(why);
          if (why) return;
          addConnection(connection);
          onSelect({ kind: "connection", index: project.connections?.length ?? 0 });
        }}
      >
        Connect
      </button>
      {refusal ? (
        <p id={errorId} className="field__error" role="alert">
          {refusal}
        </p>
      ) : null}
    </fieldset>
  );
}

function ConnectionPanel({ index, onSelect }: { index: number; onSelect: (s: Selection) => void }) {
  const connection = useProjectStore((s) => s.project.connections?.[index]);
  const ids = useProjectStore(
    useShallow((s) => s.project.components.map((c) => c.id).filter(Boolean)),
  );
  const updateConnection = useProjectStore((s) => s.updateConnection);
  const removeConnection = useProjectStore((s) => s.removeConnection);

  if (!connection) return null;

  const roles: readonly string[] = (CONNECTION_ROLES as readonly string[]).includes(connection.role)
    ? CONNECTION_ROLES
    : [connection.role, ...CONNECTION_ROLES];

  return (
    <section className="canvas__section" aria-labelledby={`canvas-connection-${index}`}>
      <h3 id={`canvas-connection-${index}`}>
        Connection {connection.source} → {connection.target}
      </h3>
      <SelectField
        label="Source"
        value={connection.source}
        onChange={(v) => updateConnection(index, { source: v })}
        options={ids}
        required
      />
      <SelectField
        label="Role"
        value={connection.role}
        onChange={(v) => updateConnection(index, { role: v })}
        options={roles}
        required
      />
      <SelectField
        label="Target"
        value={connection.target}
        onChange={(v) => updateConnection(index, { target: v })}
        options={ids}
        required
      />
      <button
        type="button"
        className="component-card__remove"
        onClick={() => {
          removeConnection(index);
          onSelect(null);
        }}
      >
        Remove connection
      </button>
    </section>
  );
}

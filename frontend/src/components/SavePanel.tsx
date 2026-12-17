/**
 * Save the draft as a new version, and browse what has been saved.
 *
 * Shared by the Wizard's Review step and the Canvas side panel (ADR-0020).
 * Saving is explicit and append-only, and a save conflict is reported with the
 * version to load rather than as a failure (ADR-0016).
 *
 * Two exports, because the two views lay the parts out differently: `SavePanel`
 * is the whole thing (the Canvas), and `SaveButton` / `SaveResults` are its
 * action and its results (the Review step).
 */

import { useProjectStore } from "../state/projectStore";
import { usePersistenceStore } from "../state/persistenceStore";
import { VersionHistory } from "./VersionHistory";

export function SaveButton() {
  const saving = usePersistenceStore((s) => s.saving);
  const save = usePersistenceStore((s) => s.save);
  const named = useProjectStore((s) => s.project.name.trim() !== "");

  return (
    <button
      type="button"
      onClick={() => void save(useProjectStore.getState().project)}
      disabled={saving || !named}
    >
      {saving ? "Saving…" : "Save version"}
    </button>
  );
}

export function SaveResults() {
  const projects = usePersistenceStore((s) => s.projects);
  const versions = usePersistenceStore((s) => s.versions);
  const selected = usePersistenceStore((s) => s.selected);
  const historyLoading = usePersistenceStore((s) => s.loading);
  const lastSaved = usePersistenceStore((s) => s.lastSaved);
  const persistError = usePersistenceStore((s) => s.error);
  const conflict = usePersistenceStore((s) => s.conflict);
  const resolveConflict = usePersistenceStore((s) => s.resolveConflict);
  const listProjects = usePersistenceStore((s) => s.listProjects);
  const openVersions = usePersistenceStore((s) => s.openVersions);
  const load = usePersistenceStore((s) => s.load);
  const loadDocument = useProjectStore((s) => s.loadDocument);

  return (
    <>
      {lastSaved ? (
        <p className="save-result" role="status">
          Saved <strong>{lastSaved.name}</strong> as version #{lastSaved.version_number} (
          {lastSaved.version}).
        </p>
      ) : null}

      {conflict ? (
        <div className="conflict" role="alert">
          <strong>
            Not saved — {conflict.name} is at version #{conflict.actual}, and you were editing #
            {conflict.expected}.
          </strong>
          <p>{conflict.message}</p>
          <p className="conflict__note">
            Nothing was lost: their version is stored, and so is your draft, here in this tab.
            Loading #{conflict.actual} replaces what is on screen, so copy anything you need first.
          </p>
          <button type="button" onClick={() => void resolveConflict(loadDocument)}>
            Load version #{conflict.actual}
          </button>
        </div>
      ) : null}

      {persistError ? (
        <div className="validation-error" role="alert">
          <strong>Store unavailable:</strong> {persistError.message}
        </div>
      ) : null}

      <section aria-label="Saved projects">
        <h3>Saved projects</h3>
        <button type="button" onClick={() => void listProjects()} disabled={historyLoading}>
          {historyLoading ? "Loading…" : "Refresh list"}
        </button>
        <VersionHistory
          projects={projects}
          versions={versions}
          selected={selected}
          loading={historyLoading}
          onOpen={(name) => void openVersions(name)}
          onLoad={(name, versionNumber) => void load(name, versionNumber, loadDocument)}
        />
      </section>
    </>
  );
}

export function SavePanel() {
  return (
    <section className="saving" aria-label="Save">
      <SaveButton />
      <SaveResults />
    </section>
  );
}

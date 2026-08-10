/**
 * Saved projects and their version history.
 *
 * Both numbers are shown side by side because they are not the same number and
 * one of them is ambiguous:
 *
 *   #3        the repository's counter — unique, and the only address that means
 *             exactly one version
 *   0.1.0     the author's own version string — NOT unique; three saves may all
 *             say 0.1.0
 *
 * Loading is always by the counter, for that reason. Showing only the string
 * would produce a history where three rows look identical.
 */

import type { ProjectSummary, VersionEntry } from "../api/client";

interface Props {
  projects: ProjectSummary[];
  versions: VersionEntry[];
  selected: string | null;
  loading: boolean;
  onOpen: (name: string) => void;
  onLoad: (name: string, versionNumber: number) => void;
}

export function VersionHistory({
  projects,
  versions,
  selected,
  loading,
  onOpen,
  onLoad,
}: Props) {
  if (projects.length === 0) {
    return <p className="history__empty">No saved projects yet.</p>;
  }

  return (
    <div className="history">
      <ul className="history__projects">
        {projects.map((project) => (
          <li key={project.name}>
            <button
              type="button"
              onClick={() => onOpen(project.name)}
              aria-expanded={selected === project.name}
            >
              {project.name}
            </button>
            <span className="history__meta">
              {project.version_count} version{project.version_count === 1 ? "" : "s"} · latest{" "}
              {project.latest_version}
            </span>
          </li>
        ))}
      </ul>

      {selected ? (
        <section className="history__versions" aria-label={`Versions of ${selected}`}>
          <h4>{selected}</h4>
          {loading ? <p>Loading…</p> : null}
          <table>
            <caption className="history__caption">
              #N is the repository&apos;s counter and is unique. The version string is the
              author&apos;s own and is not — several saves may carry the same one.
            </caption>
            <thead>
              <tr>
                <th scope="col">#</th>
                <th scope="col">Version</th>
                <th scope="col">Saved</th>
                <th scope="col">
                  <span className="visually-hidden">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {versions.map((version) => (
                <tr key={version.version_number}>
                  <td>{version.version_number}</td>
                  <td>{version.version}</td>
                  <td>{version.created_at}</td>
                  <td>
                    <button
                      type="button"
                      onClick={() => onLoad(selected, version.version_number)}
                      aria-label={`Load ${selected} version number ${version.version_number}`}
                    >
                      Load
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : null}
    </div>
  );
}

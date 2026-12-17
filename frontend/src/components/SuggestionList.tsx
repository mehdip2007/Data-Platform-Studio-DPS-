/**
 * Suggested fixes, each with an Accept button.
 *
 * Accept does not edit the draft here. It calls the store, which posts the draft
 * and the suggestion id to the API and replaces the draft with what comes back
 * (ADR-0015). The model derivation happens in Python, once.
 */

import type { RejectedModel, SuggestionModel } from "../api/client";

interface Props {
  suggestions: SuggestionModel[];
  rejected: RejectedModel[];
  summary: string;
  /** The id currently being applied, or null. */
  applying: string | null;
  /** Set when the last Accept referred to a suggestion that had gone stale. */
  staleId: string | null;
  onAccept: (suggestionId: string) => void;
  /**
   * Called with a suggestion's component ids while its Accept button has focus
   * (or is hovered), and with `null` when it loses both - so the Canvas can
   * point at the nodes the fix would change. The accessible name of each
   * suggestion already lists those components, so nothing depends on this.
   */
  onHighlight?: (componentIds: readonly string[] | null) => void;
}

export function SuggestionList({
  suggestions,
  rejected,
  summary,
  applying,
  staleId,
  onAccept,
  onHighlight,
}: Props) {
  // The stale notice is NOT gated on there being suggestions left. A stale accept
  // that empties the list is precisely when the user needs telling what happened;
  // an early return here would swallow the explanation at the one moment it matters.
  const stale = staleId ? (
    <div className="suggestions__stale" role="status">
      That suggestion no longer applies — the project changed since it was proposed, or the
      gap it addressed is already closed.
      {suggestions.length > 0 ? " The list below is current." : " Nothing else is suggested."}
    </div>
  ) : null;

  if (suggestions.length === 0 && rejected.length === 0) {
    return (
      <div className="suggestions">
        {stale}
        <p className="suggestions__empty">
          No suggestions — nothing here can be fixed automatically.
        </p>
      </div>
    );
  }

  return (
    <div className="suggestions">
      {summary ? <p className="suggestions__summary">{summary}</p> : null}

      {stale}

      <ul className="suggestions__list">
        {suggestions.map((suggestion) => (
          <li key={suggestion.id} className="suggestion">
            <p className="suggestion__summary">{suggestion.summary}</p>
            <p className="suggestion__meta">
              <code>{suggestion.rule}</code>
              {suggestion.components.length > 0 ? (
                <span> · {suggestion.components.join(", ")}</span>
              ) : null}
            </p>
            <button
              type="button"
              onClick={() => onAccept(suggestion.id)}
              disabled={applying !== null}
              aria-label={`Accept: ${suggestion.summary}`}
              onFocus={() => onHighlight?.(suggestion.components)}
              onBlur={() => onHighlight?.(null)}
              onMouseEnter={() => onHighlight?.(suggestion.components)}
              onMouseLeave={() => onHighlight?.(null)}
            >
              {applying === suggestion.id ? "Applying…" : "Accept"}
            </button>
          </li>
        ))}
      </ul>

      {rejected.length > 0 ? (
        <details className="suggestions__rejected">
          <summary>{rejected.length} suggestion(s) were held back</summary>
          {/* Shown rather than hidden so a rule author can see their rule misfiring. */}
          <ul>
            {rejected.map((item) => (
              <li key={item.id}>
                <code>{item.id}</code> — {item.reason}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </div>
  );
}

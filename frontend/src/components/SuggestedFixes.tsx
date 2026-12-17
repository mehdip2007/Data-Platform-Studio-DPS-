/**
 * Suggested fixes: ask for them, read them, accept one.
 *
 * Shared by the Wizard's Review step and the Canvas side panel (ADR-0020), so
 * there is one accept sequence, not two. The accept runs through
 * `useAcceptSuggestion`: apply on the server, re-validate, re-suggest
 * (ADR-0015). Nothing here edits the draft - the store posts it and the
 * suggestion id to the API, and the draft becomes the document that comes back.
 *
 * Two exports, because the two views lay the parts out differently:
 * `SuggestedFixes` is the whole thing (the Canvas), and `SuggestFixesButton` /
 * `SuggestedFixesResults` are its action and its results (the Review step, which
 * keeps its buttons in one row).
 */

import { useProjectStore } from "../state/projectStore";
import { useRecommendationStore } from "../state/recommendationStore";
import { useAcceptSuggestion } from "../state/useAcceptSuggestion";
import { SuggestionList } from "./SuggestionList";

interface Highlight {
  /** Called with a suggestion's component ids when one is focused, and null when none is. */
  onHighlight?: (componentIds: readonly string[] | null) => void;
}

export function SuggestFixesButton() {
  const loading = useRecommendationStore((s) => s.loading);
  const fetchSuggestions = useRecommendationStore((s) => s.fetch);
  const named = useProjectStore((s) => s.project.name.trim() !== "");

  return (
    <button
      type="button"
      onClick={() => void fetchSuggestions(useProjectStore.getState().project)}
      disabled={loading || !named}
    >
      {loading ? "Looking for fixes…" : "Suggest fixes"}
    </button>
  );
}

export function SuggestedFixesResults({ onHighlight }: Highlight) {
  const suggestions = useRecommendationStore((s) => s.suggestions);
  const rejected = useRecommendationStore((s) => s.rejected);
  const summary = useRecommendationStore((s) => s.summary);
  const applying = useRecommendationStore((s) => s.applying);
  const staleId = useRecommendationStore((s) => s.staleId);
  const error = useRecommendationStore((s) => s.error);
  const acceptSuggestion = useAcceptSuggestion();

  if (error) {
    return (
      <div className="validation-error" role="alert">
        <strong>Could not fetch suggestions:</strong> {error.message}
      </div>
    );
  }

  if (!summary && suggestions.length === 0 && !staleId) return null;

  return (
    <section aria-label="Suggested fixes">
      <SuggestionList
        suggestions={suggestions}
        rejected={rejected}
        summary={summary}
        applying={applying}
        staleId={staleId}
        onAccept={(id) => void acceptSuggestion(id)}
        onHighlight={onHighlight}
      />
    </section>
  );
}

export function SuggestedFixes({ onHighlight }: Highlight) {
  return (
    <section className="fixes" aria-label="Suggested fixes">
      <SuggestFixesButton />
      <SuggestedFixesResults onHighlight={onHighlight} />
    </section>
  );
}

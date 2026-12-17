/**
 * Accept a suggested fix, and show the user it worked.
 *
 * The sequence, identical in the Wizard and the Canvas:
 *
 *   1. `recommendationStore.accept` posts the draft and the suggestion id to
 *      `/v1/recommend/apply` and hands back the derived document. The change is
 *      computed by the server - never here (ADR-0015).
 *   2. The derived document becomes the draft.
 *   3. It is validated, so the issue the user was looking at visibly goes.
 *   4. Suggestions are fetched again for the new draft, because every id in the
 *      old set is now stale.
 *
 * Returns whether the accept happened. It did not when the suggestion had gone
 * stale: the store then refreshes its list from `detail.available`, and there is
 * nothing to re-validate.
 */

import { useCallback } from "react";
import type { ProjectDocument } from "../api/model";
import { useProjectStore } from "./projectStore";
import { useValidationStore } from "./validationStore";
import { useRecommendationStore } from "./recommendationStore";

export function useAcceptSuggestion(): (suggestionId: string) => Promise<boolean> {
  const loadDocument = useProjectStore((s) => s.loadDocument);
  const validate = useValidationStore((s) => s.validate);
  const fetchSuggestions = useRecommendationStore((s) => s.fetch);
  const accept = useRecommendationStore((s) => s.accept);

  return useCallback(
    async (suggestionId: string) => {
      const draft = useProjectStore.getState().project;
      let derived: ProjectDocument | null = null;
      await accept(draft, suggestionId, (doc) => {
        derived = doc;
        loadDocument(doc);
      });
      if (derived === null) return false;
      await validate(derived);
      await fetchSuggestions(derived);
      return true;
    },
    [accept, loadDocument, validate, fetchSuggestions],
  );
}

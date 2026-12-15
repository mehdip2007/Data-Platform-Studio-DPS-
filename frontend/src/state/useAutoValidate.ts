/**
 * Validate on edit: after the draft has been still for a moment, ask the API
 * about it.
 *
 * Mounted once, in `WizardLayout`. On every new draft object it:
 *
 * 1. Clears the suggestion and generation stores, unless they are already about
 *    this exact draft. Both describe a project; once the draft changes they
 *    describe a different one. A stale suggestion id would 404 (ADR-0015) and a
 *    stale artifact would be wrong, so they are dropped rather than refreshed -
 *    refreshing them on every pause would be two more requests nobody asked for.
 * 2. Restarts a debounce timer. When it fires, the draft is validated - unless
 *    the validation store is already answering about this draft (the Review
 *    step validates straight after accepting a fix, and the Validate button
 *    still works).
 *
 * The draft is compared by identity. Immer gives every edit a new object and
 * leaves an unedited draft alone, so identity is exactly "has it changed".
 *
 * Nothing is sent for a draft with no name or no components: the answer would be
 * the same two issues on every keystroke of the first step, which teaches
 * nothing and fills the issue count with noise.
 */

import { useEffect } from "react";
import { useProjectStore } from "./projectStore";
import { useValidationStore } from "./validationStore";
import { useRecommendationStore } from "./recommendationStore";
import { useGenerationStore } from "./generationStore";

/** Long enough to cover a pause between words, short enough to feel live. */
export const AUTO_VALIDATE_DELAY_MS = 600;

export function useAutoValidate(delayMs: number = AUTO_VALIDATE_DELAY_MS): void {
  const draft = useProjectStore((s) => s.project);

  useEffect(() => {
    const recommendations = useRecommendationStore.getState();
    if (recommendations.subject !== null && recommendations.subject !== draft) {
      recommendations.clear();
    }
    const generation = useGenerationStore.getState();
    if (generation.subject !== null && generation.subject !== draft) {
      generation.clear();
    }

    if (draft.name.trim() === "" || draft.components.length === 0) return;

    const timer = setTimeout(() => {
      const validation = useValidationStore.getState();
      if (validation.subject === draft) return;
      void validation.validate(draft);
    }, delayMs);
    return () => clearTimeout(timer);
  }, [draft, delayMs]);
}

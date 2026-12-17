/**
 * Why there is nothing to choose from in the Technology field, when there is
 * nothing: the listing failed, or the server has no plugins installed.
 */

import type { NetworkError, ApiError, TechnologySummary } from "../api/client";

interface TechnologyNoticeProps {
  installed: TechnologySummary[] | null;
  listError: ApiError | NetworkError | null;
}

export function TechnologyNotice({ installed, listError }: TechnologyNoticeProps) {
  if (listError) {
    return (
      <p className="step__notice" role="status">
        Could not list the installed technologies ({listError.message}). You can still type one.
      </p>
    );
  }
  if (installed !== null && installed.length === 0) {
    return (
      <p className="step__notice" role="status">
        No plugins are installed on the server, so there are no technologies to choose from or
        settings forms to show. You can still type a technology name.
      </p>
    );
  }
  return null;
}

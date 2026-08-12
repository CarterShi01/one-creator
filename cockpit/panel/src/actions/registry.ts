/**
 * Validation and projection for the L1 action catalog — the catalog itself
 * lives in the contract layer.
 *
 * Why validation lives here rather than in the contract: the exit
 * contract must assert that every commit is an existing L0 write
 * capability, and the L0 capability table lives on the panel — only here
 * can both tables be seen at once.
 *
 * Guarding against menu bloat: actions will keep growing, the biggest
 * long-term risk. Three gates: view-affinity ranking; frequency ranking
 * computed on the private side, using real receipt frequency rather than
 * persisting user preference in the browser; and the catalog being a
 * build-time closed set, never added to, removed from, or changed at runtime.
 */

import {
  ACTION_FLOW_CATALOG,
  assertActionFlows,
  rankActionFlows,
  type ActionFlowDescriptor,
} from "../../../contract/action-flow.js";
import type { NavKey } from "../../../contract/surface.js";
import type { SemanticAudience } from "../../../contract/semantic.js";
import { CAPABILITY_IDS, WRITE_CAPABILITY_IDS } from "../capabilities.js";

// validated at module load — a broken exit contract must surface as the
// process failing to start, never discovered after a user clicks and
// nothing ends up saved
assertActionFlows(ACTION_FLOW_CATALOG, CAPABILITY_IDS, WRITE_CAPABILITY_IDS);

export { ACTION_FLOW_CATALOG as ACTION_FLOWS };

export function actionFlowsFor(
  audience: SemanticAudience,
  view: NavKey | null,
): ActionFlowDescriptor[] {
  return rankActionFlows(ACTION_FLOW_CATALOG, audience, view);
}

export function actionFlowById(
  id: string,
  audience: SemanticAudience,
): ActionFlowDescriptor | null {
  const flow = ACTION_FLOW_CATALOG.find((item) => item.id === id);
  if (!flow) return null;
  // never an existence oracle: a non-founder asking about a founder-only
  // action gets "not found," never "not permitted"
  return flow.audiences.includes(audience) ? flow : null;
}

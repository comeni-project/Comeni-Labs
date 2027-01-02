import { useId } from "react";
import { useLocation, useNavigate } from "react-router";

import { guideAddress } from "../../ui/guides";
import { Tabs } from "../../ui/Tabs";

export type SideTab = "step" | "assistant";

/** Build's right panel (board: Build): the selected step, or the assistant. **Both stay mounted**
 *  while hidden, so a half-typed message or a scrolled conversation survives a look at a step. */
export function SidePanel({ tab, onTab, step, assistant, needsModel = false }: {
  tab: SideTab;
  onTab: (tab: SideTab) => void;
  /** No model is set: the Assistant tab rests, says why, and opens the guide to set one up. */
  needsModel?: boolean;
  step: React.ReactNode;
  assistant: React.ReactNode;
}) {
  const id = useId();
  const shown = needsModel ? "step" : tab;
  return (
    // `living-rail`: the builder's grid places it, and on a phone shows it or the canvas.
    <aside aria-label="Step and assistant" data-guide="build.step-panel" style={{ height: "var(--rail-h)" }}
           className="living-rail flex flex-col min-h-0 min-w-0 ml-0 mr-4 sm:mr-6 mb-6 rounded-panel
                      border border-line bg-surface overflow-hidden">
      <div className="px-3 pt-2 border-b border-line-soft">
        {needsModel ? <RestingTabs onTab={onTab} />
          : <Tabs label="Panel" value={tab} onChange={onTab}
                  tabs={[{ id: "step", label: "Step" }, { id: "assistant", label: "Assistant" }]} />}
      </div>
      <div role="tabpanel" id={`${id}-step`} aria-label="Step" hidden={shown !== "step"} className="flex-1 min-h-0 overflow-auto">
        {step}
      </div>
      <div role="tabpanel" id={`${id}-assistant`} aria-label="Assistant" hidden={shown !== "assistant"}
           className="flex-1 min-h-0 flex flex-col">
        {assistant}
      </div>
    </aside>
  );
}

/** The panel's tabs with no model: Step shown; Assistant says why it rests and opens the guide to set
 *  one up, coming back here. */
function RestingTabs({ onTab }: { onTab: (tab: SideTab) => void }) {
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  return (
    <Tabs label="Panel" value="step"
          onChange={(next) => (next === "assistant" ? navigate(guideAddress("set-up-a-model", pathname + search)) : onTab(next))}
          tabs={[{ id: "step", label: "Step" },
                 { id: "assistant", label: "Assistant", hint: "AI help needs a model. Building, editing and running work without one." }]} />
  );
}

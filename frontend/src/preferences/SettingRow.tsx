import { Refusal } from "../ui/Refusal";
import { drawnFor, type Write } from "./controls";
import { Help } from "./Help";
import { Badge, LockIcon } from "./parts";
import { sourceOf } from "./shared";
import { useBrowserSetting } from "./useBrowserSetting";
import type { Entry, Menu } from "./usePreferences";

/** One setting (#693, board V3): its label, the line that says what it is, its control, and a
 *  status only when there is something to say.
 *
 * **Knows no particular setting.** The catalogue declares each setting's control and the row
 * draws it from the registry in `controls.tsx`; a control it has never heard of is drawn as a
 * report, so a newer API never breaks an older page. The only words it writes itself are the
 * status and its buttons.
 */
type Props = { entry: Entry; onWrite: Write; refusal?: string | null; menu?: Menu };

export function SettingRow(props: Props) {
  return props.entry.setting.where === "browser" ? <InBrowser {...props} /> : <Row {...props} />;
}

function InBrowser({ entry }: Props) {
  const [value, set] = useBrowserSetting(entry.setting.key, String(entry.setting.default));
  const browser = { ...entry, shown: { ...entry.shown, value, source: value === String(entry.setting.default) ? "default" : "installation" } };
  return <Row entry={browser as Entry} value={value} onWrite={(next) => set(String(next))} />;
}

function Row({ entry, onWrite, refusal, menu, value = entry.shown.value }: Props & { value?: unknown }) {
  const { setting, shown } = entry;
  const reason = shown.reason ?? null;
  const designed = reason?.kind === "designed";
  const drawn = drawnFor(entry);
  const from = sourceOf(entry);
  const status = <Status fixed={from === "environment"} changed={drawn.resettable && from === "installation"}
                         label={setting.label} reset={() => onWrite(setting.default ?? null)} />;
  const control = drawn.draw({ entry, value, disabled: shown.locked, onWrite, menu });
  return (
    <div data-testid="preference" data-guide={setting.key} className="setting-row py-[16px] border-t border-line-soft first:border-t-0">
      <div className={`grid gap-x-[20px] gap-y-[8px] items-center grid-cols-[minmax(0,1fr)_auto]
                       ${drawn.inline ? "md:grid-cols-[minmax(0,1fr)_auto_auto]" : ""}`}>
        <div className="relative flex flex-wrap items-center gap-x-[6px] gap-y-[4px] min-w-0">
          <label htmlFor={setting.key} className={`text-body font-medium ${shown.locked && from === "environment" ? "text-ink-2" : "text-ink"}`}>
            {setting.label}
          </label>
          <Help label={setting.label} description={setting.description} consequence={setting.consequence}
                defaultWords={drawn.resettable ? drawn.summary({ ...entry, shown: { ...shown, value: setting.default ?? null } }) : null}
                reason={reason?.says} locked={shown.locked && !designed} />
          {designed && <Badge dashed>Not built</Badge>}
          <span className="basis-full text-secondary text-ink-3">
            {setting.description}
            {shown.note && !drawn.ownsNote && <> · <span className="text-ink-2">{shown.note}</span></>}
          </span>
        </div>
        {drawn.inline ? (
          <>
            <div className="col-span-2 md:col-span-1 min-w-0">{control}</div>
            <div className="justify-self-end">{status}</div>
          </>
        ) : (
          <>
            <div className="justify-self-end">{status}</div>
            <div className="col-span-2 min-w-0">{control}</div>
          </>
        )}
      </div>
      {refusal && <div className="mt-[8px]"><Refusal message={refusal} /></div>}
    </div>
  );
}

/** *Changed · Reset* when a value differs from its default, a lock when it was fixed at setup,
 *  and nothing otherwise (#695): a status on every row says nothing. */
function Status({ fixed, changed, label, reset }: { fixed: boolean; changed: boolean; label: string; reset: () => void }) {
  if (fixed) {
    return <Badge><LockIcon label="Locked" /> Fixed at setup</Badge>;
  }
  if (!changed) return null;
  return (
    <span className="settle flex items-center gap-[8px] text-[12px]">
      <span className="text-now-ink">Changed</span>
      <span aria-hidden className="text-ink-3">·</span>
      <button type="button" onClick={reset} aria-label={`Reset ${label}`}
              className="border-0 bg-transparent p-0 text-ink-2 cursor-pointer hover:text-ink">Reset</button>
    </span>
  );
}

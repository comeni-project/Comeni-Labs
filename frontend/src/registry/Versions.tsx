import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { get } from "../api/client";
import type { components } from "../api/schema";
import { useTitle } from "../app/useTitle";
import { ago } from "../format";
import { useMenu, useWrite } from "../preferences/usePreferences";
import { Failed, Loading } from "../ui/States";
import { RegistryTabs } from "./RegistryTabs";

type VersionsPage = components["schemas"]["VersionsPage"];
const panel = "bg-surface border border-line rounded-panel";
const RELEASE = "registry.release";

/** `/registry/versions` (usability part 6, board row 09): for everyone, the registry version new
 *  pipelines are built from, and each published release with its date, signature and notes. The
 *  choice is the `registry.release` setting, written here as Settings writes it. */
export function Versions() {
  useTitle("Versions");
  const page = useQuery({ queryKey: ["registry-versions"], queryFn: () => get<VersionsPage>("/registry/versions") });
  const menu = useMenu();
  const write = useWrite();
  const [shown, setShown] = useState<string | null>(null);
  if (page.isPending) return <><RegistryTabs /><Loading what="the versions" /></>;
  if (page.isError || !page.data) return <><RegistryTabs /><Failed error={page.error} /></>;
  const v = { ...page.data, releases: page.data.releases ?? [] };
  const setting = (menu.data?.sections ?? []).flatMap((s) => s.entries ?? []).find((e) => e.setting.key === RELEASE);
  const wanted = String(setting?.shown.value ?? v.wanted);
  const open = v.releases.find((r) => r.tag === (shown ?? v.using)) ?? v.releases[0];
  const day = (iso?: string | null) => (iso ? new Date(iso).toLocaleDateString([], { day: "numeric", month: "short", year: "numeric" }) : "");

  return (
    <div className="overflow-y-auto h-full">
      <RegistryTabs />
      <div className="page">
        <h1 className="m-0 text-[22px] font-semibold">Versions</h1>
        <div className="grid gap-[14px] items-start lg:grid-cols-[minmax(0,1fr)_400px]">
          <div className="min-w-0 flex flex-col gap-[14px]">
            <section aria-label="In use" data-guide="registry.versions" className={`${panel} px-5 py-[18px] flex flex-col gap-3`}>
              <div className="grid grid-cols-[180px_minmax(0,1fr)] gap-y-[10px] items-center text-[13.5px]">
                <label htmlFor="release-wanted" className="text-ink-3">New pipelines use</label>
                <select id="release-wanted" aria-label="New pipelines use" value={wanted} disabled={setting?.shown.locked}
                        onChange={(e) => write.mutate({ key: RELEASE, value: e.target.value })}
                        className="h-[36px] max-w-[320px] px-[10px] rounded-control border border-line-2 bg-surface text-[13.5px] font-semibold text-ink">
                  <option value="latest">The newest release{v.releases[0] ? ` (${v.releases[0].tag})` : ""}</option>
                  {v.releases.map((r) => <option key={r.tag} value={r.tag}>Stay on {r.tag}</option>)}
                </select>
                <span className="text-ink-3">In use</span>
                <span className="font-data text-[13px]">{v.using ?? "the tool folder this install was set up with"}
                  {v.releases.find((r) => r.in_use)?.signature === "verified" ? " · signed" : ""}</span>
                <span className="text-ink-3">Last checked</span>
                <span>{v.checked_at ? ago(v.checked_at) : "not yet"}</span>
                <span className="text-ink-3">Checked</span>
                <span>at each launch, and when Registry opens</span>
              </div>
              {setting?.setting.consequence && (
                <p className="m-0 pt-3 border-t border-line-soft text-[13px] text-ink-2">{setting.setting.consequence}</p>
              )}
              {v.problem && <p role="alert" className="m-0 text-[13px] text-needs-you-ink">{v.problem}</p>}
            </section>
            {open && (
              <section aria-label="What changed" className={`${panel} px-5 py-4 flex flex-col gap-2`}>
                <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                  <h2 className="m-0 text-[15px] font-semibold">What <span className="font-data">{open.tag}</span> changed</h2>
                  <span className="text-[12.5px] text-ink-3">{day(open.published_at)}</span>
                  {open.compare_url && (
                    <a href={open.compare_url} target="_blank" rel="noopener" className="ml-auto text-[12.5px] font-semibold text-now-ink no-underline">
                      Compare {v.releases[v.releases.indexOf(open) + 1]?.tag}…{open.tag} on GitHub ↗
                    </a>
                  )}
                </div>
                <p className="m-0 whitespace-pre-wrap text-[13.5px] leading-[1.55] text-ink">{open.notes || "This release says nothing of its changes."}</p>
              </section>
            )}
          </div>
          <section aria-label="Published" className={`${panel} overflow-hidden`}>
            <h2 className="m-0 px-4 py-[14px] text-[15px] font-semibold">Releases</h2>
            {v.releases.length === 0 && <p className="m-0 px-4 pb-4 text-[13px] text-ink-3">None seen yet: they are checked at launch and when Registry opens.</p>}
            <ul aria-label="Releases" className="list-none m-0 p-0">
              {v.releases.map((r) => (
                <li key={r.tag}>
                  <button type="button" onClick={() => setShown(r.tag)} aria-pressed={r.tag === open?.tag}
                          className={`w-full flex items-center gap-3 px-4 py-[10px] border-0 border-t border-line-soft text-left cursor-pointer
                                      ${r.tag === open?.tag ? "bg-now-soft" : "bg-transparent hover:bg-surface-2"}`}>
                    <span className={`font-data text-[13px] w-[68px] ${r.tag === open?.tag ? "font-semibold" : ""}`}>{r.tag}</span>
                    <span className="text-[12px] text-ink-3 w-[92px]">{day(r.published_at)}</span>
                    {r.in_use && <span className="px-2 py-[1px] rounded-full bg-done-soft text-done-ink text-[11.5px] font-semibold">in use</span>}
                    {r.signature === "verified" && <span className="ml-auto text-[11.5px] text-done-ink">✓ signed</span>}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}

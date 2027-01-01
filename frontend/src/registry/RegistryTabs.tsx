import { useQuery } from "@tanstack/react-query";
import { NavLink } from "react-router";

import { get } from "../api/client";
import type { components } from "../api/schema";
import { RailSlot, useHasRail, useRailMini } from "../app/rail/RailContext";
import { ForgeOnly } from "../forge/useForgeOn";
import type { CataloguePage } from "./useCatalogue";

type ReleasesPage = components["schemas"]["ReleasesPage"];
type Vocabulary = components["schemas"]["AuthoringVocabulary"];

/** **Registry's pages, in the rail** (board "7 · Registry", #511): Tools, Vocabulary and Measurers
 *  under Registry, and Releases with the forge on, each with its count, the open one filled. Forging is Forge's. */
export function RegistryTabs(_: { registryAt?: string }) {
  const mini = useRailMini();
  const rail = useHasRail();
  const tools = useQuery({
    queryKey: ["catalogue-count"],
    queryFn: () => get<CataloguePage>("/forge/catalogue?limit=1"),
    enabled: rail && !mini,
    staleTime: 60_000,
  });
  const vocabulary = useQuery({
    queryKey: ["authoring-vocabulary"],
    queryFn: () => get<Vocabulary>("/pipeline/authoring/vocabulary"),
    enabled: rail && !mini,
    staleTime: Infinity,
  });
  const readers = useQuery({
    queryKey: ["data-readers"],
    queryFn: () => get<{ id: string }[]>("/data/readers"),
    enabled: rail && !mini,
    staleTime: Infinity,
  });
  if (!rail || mini) return null;
  const all = Object.values(tools.data?.counts?.states ?? {}).reduce((a, b) => a + b, 0);
  const pages = [
    { to: "/registry", label: "Tools", end: true, count: all ? all.toLocaleString("en") : "" },
    { to: "/registry/vocabulary", label: "Vocabulary", end: false,
      count: vocabulary.data?.types ? String(Object.keys(vocabulary.data.types).length) : "" },
    { to: "/registry/measurers", label: "Measurers", end: false,
      count: Array.isArray(readers.data) ? String(readers.data.length) : "" },
    { to: "/registry/versions", label: "Versions", end: false, count: "" },
  ];
  return (
    <RailSlot>
      <ul aria-label="Registry pages" className="list-none m-0 p-0 flex flex-col gap-[1px]">
        {pages.map((page) => <Tab key={page.to} {...page} />)}
        <ForgeOnly><ReleasesTab /></ForgeOnly>
      </ul>
    </RailSlot>
  );
}

function Tab({ to, label, end, count }: { to: string; label: string; end: boolean; count: string }) {
  return (
    <li>
      <NavLink to={to} end={end} aria-label={label}
               className={({ isActive }) =>
                 `flex items-center gap-2 pl-[32px] pr-[10px] py-[5px] rounded-control text-[13px] no-underline
                  ${isActive ? "bg-now-soft text-now-ink font-semibold" : "text-ink-2 hover:text-ink hover:bg-surface-2"}`}>
        {label}
        {count && <span className="ml-auto text-[11.5px] font-medium text-ink-3">{count}</span>}
      </NavLink>
    </li>
  );
}

/** Releases, a maintainer's page: listed only with the forge on, and only then asked for its count. */
function ReleasesTab() {
  const releases = useQuery({ queryKey: ["releases"], queryFn: () => get<ReleasesPage>("/forge/releases") });
  const waiting = releases.data?.merged?.length ?? 0;
  return <Tab to="/registry/releases" label="Releases" end={false} count={waiting ? `${waiting} waiting` : ""} />;
}

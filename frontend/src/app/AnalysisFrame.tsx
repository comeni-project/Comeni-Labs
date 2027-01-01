import { useQuery } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import { Navigate, Outlet, useLocation, useNavigate, useParams, useSearchParams } from "react-router";

import { get, post } from "../api/client";
import type { components } from "../api/schema";
import { LivingBuilder } from "../build/living/LivingBuilder";
import { Failed, Loading } from "../ui/States";
import { get as fromWiener } from "../wiener/api/client";
import { useAnalysisRuns } from "../analysis/run/useRuns";
import { analysisAddress } from "./address";
import { AnalysisSlot, type AnalysisPage } from "./rail/AnalysisSlot";
import { RailSlot } from "./rail/RailContext";
import { hasEnded, useWienerKinds, wordsOf } from "../wiener/kinds";

type DraftOut = components["schemas"]["DraftOut"];
type AnalysisData = components["schemas"]["AnalysisDataView"];
type AuthoringSessionView = components["schemas"]["AuthoringSessionView"];

type Analysis = { draftId: string; name: string };
const AnalysisContext = createContext<Analysis | null>(null);

/** The open analysis, for any page inside `/a/:draft/…`. */
export function useAnalysis(): Analysis {
  const analysis = useContext(AnalysisContext);
  if (!analysis) throw new Error("useAnalysis outside AnalysisFrame");
  return analysis;
}

/** **An analysis is a pipeline draft** (#511, spec "Approaches" 1): its Data, Build and Run live
 *  at `/a/<draft>/…`, and this frame puts it in the rail's slot for every page inside. */
export function AnalysisFrame() {
  const { draft: draftId = "" } = useParams();
  const location = useLocation();
  const draft = useQuery({
    queryKey: ["draft", draftId],
    queryFn: () => get<DraftOut>(`/pipeline/drafts/${encodeURIComponent(draftId)}`),
  });
  // What each page holds, under its name in the rail (the board's status line and counts).
  const data = useQuery({
    queryKey: ["analysis-data", draftId],
    queryFn: () => get<AnalysisData>(`/data/${encodeURIComponent(draftId)}`),
  });
  const kept = (data.data?.samples ?? []).filter((s) => !s.left_out).length;
  // Samples to check, not checks: one odd in two measurements is one (walk 2026-11-16).
  const checks = new Set((data.data?.checks ?? []).map((c) => c.sample)).size;
  const steps = draft.data?.graph.nodes.length ?? 0;
  const runs = useAnalysisRuns(draftId).list;
  const kinds = useWienerKinds().data;
  const after = location.pathname.split("/").slice(3);
  const page: AnalysisPage = after[0] === "build" || after[0] === "run" ? after[0] : "data";
  const run = page === "run" ? after[1] : undefined;
  // **The Run entry goes to the run that matters** (audit finding 7): the live one, else the
  // latest; its line names the run being viewed, else that one. New run is in the runs list.
  const live = runs.find(({ run: r }) => !hasEnded(kinds, r.phase));
  const goTo = live ?? runs[0];
  const named = runs.find(({ run: r }) => r.id === run) ?? goTo;
  const status = {
    data: !data.data?.folders.length ? "No data yet"
      : data.data.scan.state === "scanning" ? "Reading…"
      : `${kept} samples${checks ? ` · ${checks} to check` : ""}`,
    build: steps ? `${steps} ${steps === 1 ? "step" : "steps"}` : "Not built",
    run: named ? `Run ${named.n} · ${wordsOf(kinds, named.run.phase).toLowerCase()}` : "Not run yet",
  };
  const counts = data.data
    ? { folders: data.data.folders.length, samples: data.data.samples.length, references: data.data.references.length, files: data.data.files }
    : {};
  return (
    <AnalysisContext.Provider value={{ draftId, name: draft.data?.name ?? "" }}>
      <RailSlot><AnalysisSlot draftId={draftId} page={page} run={run} runTo={goTo?.run.id} status={status} counts={counts} /></RailSlot>
      {draft.error ? <Failed error={draft.error} /> : <Outlet />}
    </AnalysisContext.Provider>
  );
}

/** The old `/build` addresses, sent to their analysis. `?fake=` stays: it is the static builder
 *  the artboards are compared against, with no server. */
export function LegacyBuild() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [error, setError] = useState<unknown>(null);
  const draft = params.get("draft");
  const session = params.get("session");
  const fake = params.get("fake");
  const sent = useRef(false);
  useEffect(() => {
    if (fake || draft || sent.current) return;
    sent.current = true;
    (async () => {
      const id = session
        ? (await get<AuthoringSessionView>(`/pipeline/authoring/${encodeURIComponent(session)}`)).draft_id
        : (await post<{ id: string }>("/pipeline/drafts", { name: "" })).id;
      navigate(analysisAddress(id, "build"), { replace: true });
    })().catch(setError);
  }, [fake, draft, session, navigate]);
  if (fake) return <LivingBuilder />;
  if (draft) return <Navigate to={analysisAddress(draft, "build")} replace />;
  return error ? <Failed error={error} /> : <Loading what="the pipeline" />;
}

/** `/runs/:id`, moved to the analysis that sent it, as the run itself says (keys and one source).
 *  The run shows at once; the move happens when it has answered, and never if no analysis sent it
 *  (a Forge or registry test, or a hand upload). */
export function LegacyRun({ fallback }: { fallback: React.ReactNode }) {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const run = useQuery({
    queryKey: ["run", id, "sender"],
    queryFn: () => fromWiener<{ analysis?: string | null }>(`/api/runs/${encodeURIComponent(id)}`),
    retry: false,
  });
  const owner = run.data?.analysis;
  useEffect(() => {
    if (owner) navigate(analysisAddress(owner, "run", encodeURIComponent(id)), { replace: true });
  }, [owner, id, navigate]);
  return <>{fallback}</>;
}

/** `/a/:draft` alone opens its Data. */
export function AnalysisIndex() {
  return <Navigate to="data" replace />;
}

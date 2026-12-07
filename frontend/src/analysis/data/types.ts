import type { components } from "../../api/schema";

/** An analysis's data as the Data pages read it (`readAnalysisData`). */
export type AnalysisData = components["schemas"]["AnalysisDataView"];
export type DataFix = components["schemas"]["Fix"];

/** What a sample sheet joined, and what it could not place (`joinSampleSheet`, #515). */
export type SheetReport = components["schemas"]["SheetReport"];

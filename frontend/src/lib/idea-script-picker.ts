// Script run picker for the idea signal form (Workstream 12, I4c). Reads the
// existing read-only Strategy Lab listings; it never starts a run.

import { getJson } from "./api/client";
import type { DeclaredInstrument } from "./idea-signals";

export interface PickerScript {
  script_id: string;
  title: string;
  status: string;
}

export interface PickerRun {
  run_id: string;
  revision_id: string;
  status: string;
  started_at: string;
  completed_at: string | null;
  parameters_sha256: string | null;
  sweep_id: string | null;
  sweep_point_index: number | null;
  runtime_kind: string;
  /** Avisos de la ejecución tal como los guarda Gamma; de aquí sale el motivo de una ejecución incompleta. */
  warnings?: string[];
}

export interface PickerSweep {
  sweep_id: string;
  created_at: string;
  points: Array<{ index: number }>;
  axes: Array<{ name: string; values: unknown[] }>;
}

/** Puntos de un barrido cuya última ejecución puede adjuntarse; el walk-forward necesita todos. */
export interface SweepReadiness {
  completed: number;
  total: number;
  /** null cuando todos los puntos están completos. */
  reason: string | null;
}

const BASE = "/research/strategy-lab";

export async function loadPickerScripts(): Promise<PickerScript[]> {
  const response = await getJson<{ items: PickerScript[] }>(`${BASE}/scripts`);
  return response.items ?? [];
}

export async function loadPickerRuns(scriptId: string): Promise<PickerRun[]> {
  const response = await getJson<{ items: PickerRun[] }>(`${BASE}/scripts/${encodeURIComponent(scriptId)}/runs`);
  return response.items ?? [];
}

export async function loadPickerSweeps(scriptId: string): Promise<PickerSweep[]> {
  return (await getJson<PickerSweep[]>(`${BASE}/scripts/${encodeURIComponent(scriptId)}/sweeps`)) ?? [];
}

/** Lo que el informe de solo lectura `GET …/script-runs/{id}/analytics` dice de cada gamma_analytics.json. */
export interface RunAnalyticsReport {
  artifacts: Array<{
    valid: boolean;
    instruments?: DeclaredInstrument[];
    results?: Array<{ result: { kind?: string; instrument_id?: string } }>;
  }>;
}

/**
 * Instrumentos del libro de pesos de una ejecución (GUA-20261202-20), o null cuando el informe no permite
 * saberlo (ningún fichero válido, o varios: el backend tampoco elegiría). Sin resultados de pesos, se devuelven
 * todos los declarados.
 */
export function weightBookInstruments(report: RunAnalyticsReport): DeclaredInstrument[] | null {
  const valid = report.artifacts.filter((artifact) => artifact.valid);
  if (valid.length !== 1) return null;
  const declared = valid[0].instruments ?? [];
  const weighted = new Set(
    (valid[0].results ?? []).filter((item) => item.result.kind === "weights" && item.result.instrument_id).map((item) => item.result.instrument_id as string),
  );
  return weighted.size ? declared.filter((instrument) => weighted.has(instrument.instrument_id)) : declared;
}

export async function loadRunInstruments(runId: string): Promise<DeclaredInstrument[] | null> {
  return weightBookInstruments(await getJson<RunAnalyticsReport>(`${BASE}/script-runs/${encodeURIComponent(runId)}/analytics`));
}

// Aviso que añade el servicio de Script cuando el runtime no confirma el SHA-256 exacto del código
// ejecutado (GUA-20261124-10). El test de backend `test_an_incomplete_run_is_listed_with_its_reason_and_refused`
// fija este texto.
const EXACT_SOURCE_WARNING = /exact-source association was not established/i;
const PROVIDER_INCOMPLETE_WARNING = /provider reported an incomplete response/i;

/** "timed_out" → "timed out"; "completed" on a safe preview → "safe preview". */
function runStatusText(run: PickerRun): string {
  if (run.status === "completed" && run.runtime_kind === "mock_safe_preview") return "safe preview";
  return run.status.replace(/_/g, " ");
}

/**
 * Why a listed run cannot become a signal, in a few words, or null when it can. Only a completed run whose
 * Python executed qualifies; Gamma's own gate on submit (`POST /ideas/{id}/signal`) stays the authority.
 */
export function runBlockReason(run: PickerRun): string | null {
  const warnings = run.warnings ?? [];
  switch (run.status) {
    case "completed":
      return run.runtime_kind === "mock_safe_preview" ? "not a calculation" : null;
    case "incomplete":
      if (warnings.some((item) => EXACT_SOURCE_WARNING.test(item))) return "outputs withheld, exact source not confirmed";
      if (warnings.some((item) => PROVIDER_INCOMPLETE_WARNING.test(item))) return "the provider stopped before it finished";
      return "outputs withheld";
    case "failed":
      return "the script raised an error";
    case "timed_out":
      return "hit the time limit";
    case "cancelled":
      return "stopped before it finished";
    case "expired":
      return "the provider container expired";
    case "unavailable":
      return "the runtime was unavailable";
    case "queued":
    case "running":
      return "not finished yet";
    default:
      return "not a completed run";
  }
}

/** Only completed runs whose Python executed can become a signal; a safe preview is not a calculation. */
export function runSelectable(run: PickerRun): boolean {
  return runBlockReason(run) === null;
}

/** "2026-11-10 14:02 UTC · sweep point 2 · parameters ae8f1836", plus "· incomplete: <reason>" when it cannot be attached. */
export function runOptionLabel(run: PickerRun): string {
  const when = (run.completed_at ?? run.started_at ?? "").replace("T", " ").slice(0, 16);
  const parts = [when ? `${when} UTC` : run.run_id.slice(0, 8)];
  if (run.sweep_id && run.sweep_point_index != null) parts.push(`sweep point ${run.sweep_point_index}`);
  if (run.parameters_sha256) parts.push(`parameters ${run.parameters_sha256.slice(0, 8)}`);
  const reason = runBlockReason(run);
  if (reason) parts.push(`${runStatusText(run)}: ${reason}`);
  return parts.join(" · ");
}

/** "2 incomplete: outputs withheld, exact source not confirmed; 1 failed: the script raised an error". */
function blockedSummary(runs: PickerRun[]): string {
  const groups = new Map<string, number>();
  for (const run of runs) {
    const reason = runBlockReason(run);
    if (!reason) continue;
    const key = `${runStatusText(run)}: ${reason}`;
    groups.set(key, (groups.get(key) ?? 0) + 1);
  }
  return [...groups].map(([key, count]) => `${count} ${key}`).join("; ");
}

/**
 * Why the form cannot attach the chosen run, judged from the script's listing; "" when it can (or when the
 * listing does not know the id, which Gamma then checks on submit).
 */
export function runPickReason(runs: PickerRun[], runId: string, loading = false): string {
  if (loading) return "Loading the script's runs…";
  if (!runs.length) return "This script has no runs yet; run it in Strategy Lab first";
  const id = runId.trim();
  if (!id) {
    return runs.some(runSelectable) ? "Choose a completed run" : `No run of this script can be attached · ${blockedSummary(runs)}`;
  }
  const run = runs.find((item) => item.run_id === id);
  const reason = run ? runBlockReason(run) : null;
  return run && reason ? `Run ${id.slice(0, 8)} is ${runStatusText(run)} (${reason}); attach a completed run` : "";
}

/** Latest run of each sweep point (the listing's order may vary): the walk-forward reads the last attempt. */
export function sweepReadiness(sweep: PickerSweep, runs: PickerRun[]): SweepReadiness {
  const latest = new Map<number, PickerRun>();
  const ordered = [...runs].sort((a, b) => (b.started_at ?? "").localeCompare(a.started_at ?? ""));
  for (const run of ordered) {
    if (run.sweep_id !== sweep.sweep_id || run.sweep_point_index == null || latest.has(run.sweep_point_index)) continue;
    latest.set(run.sweep_point_index, run);
  }
  const total = sweep.points.length;
  const completed = sweep.points.filter((point) => {
    const run = latest.get(point.index);
    return run ? runSelectable(run) : false;
  }).length;
  const reason = completed < total ? `${completed} of ${total} points completed; walk-forward needs every point` : null;
  return { completed, total, reason };
}

/** "Sweep 86c63d12 · 6 points · lookback × leverage", plus why it cannot validate yet. */
export function sweepOptionLabel(sweep: PickerSweep, readiness?: SweepReadiness): string {
  const axes = sweep.axes.map((axis) => axis.name).join(" × ");
  const base = `Sweep ${sweep.sweep_id.slice(0, 8)} · ${sweep.points.length} points${axes ? ` · ${axes}` : ""}`;
  return readiness?.reason ? `${base} · ${readiness.completed} of ${readiness.total} completed` : base;
}

/** Why the chosen validation sweep cannot run, judged from the listing; "" when it can or is not listed. */
export function sweepPickReason(sweeps: PickerSweep[], runs: PickerRun[], sweepId: string): string {
  const id = sweepId.trim();
  if (!id) return "";
  const sweep = sweeps.find((item) => item.sweep_id === id);
  const reason = sweep ? sweepReadiness(sweep, runs).reason : null;
  return reason ? `Sweep ${id.slice(0, 8)}: ${reason}` : "";
}

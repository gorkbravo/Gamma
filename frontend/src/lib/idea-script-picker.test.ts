import { describe, expect, it } from "vitest";
import {
  runBlockReason,
  runOptionLabel,
  runPickReason,
  runSelectable,
  sweepOptionLabel,
  sweepPickReason,
  sweepReadiness,
  type PickerRun,
  type PickerSweep,
} from "./idea-script-picker";

// GUA-20261124-11: el selector de ejecuciones de la señal muestra desactivadas, con su motivo, las ejecuciones que
// Gamma rechazaría al adjuntar, y no deja enviar una que el listado ya sabe que no sirve.

const EXACT_SOURCE =
  "Exact-source association was not established; this run is incomplete and is not presented as output of the visible revision.";

const RUN: PickerRun = {
  run_id: "abcdef123456",
  revision_id: "rev",
  status: "completed",
  started_at: "2026-11-10T14:00:00",
  completed_at: "2026-11-10T14:02:30",
  parameters_sha256: "ae8f1836bfc5",
  sweep_id: null,
  sweep_point_index: null,
  runtime_kind: "openai_code_interpreter_v1",
  warnings: [],
};

const INCOMPLETE: PickerRun = {
  ...RUN,
  run_id: "dfbc695d0000",
  status: "incomplete",
  started_at: "2026-11-24T19:01:00",
  completed_at: "2026-11-24T19:01:40",
  warnings: ["Input snapshot warning.", "The provider did not return one verbatim execution wrapper; exact-source association was not established.", EXACT_SOURCE],
};

const SWEEP: PickerSweep = {
  sweep_id: "7d3934ee9999",
  created_at: "2026-11-24T19:05:00",
  points: [{ index: 0 }, { index: 1 }, { index: 2 }],
  axes: [{ name: "lookback", values: [10, 20, 40] }],
};

const point = (index: number, status: string, startedAt: string): PickerRun => ({
  ...RUN,
  run_id: `point${index}-${startedAt}`,
  status,
  started_at: startedAt,
  completed_at: startedAt,
  sweep_id: SWEEP.sweep_id,
  sweep_point_index: index,
  warnings: status === "incomplete" ? [EXACT_SOURCE] : [],
});

describe("Script run picker", () => {
  it("says why a run cannot become a signal, and only completed executed runs can", () => {
    expect(runBlockReason(RUN)).toBeNull();
    expect(runSelectable(RUN)).toBe(true);
    expect(runBlockReason(INCOMPLETE)).toBe("outputs withheld, exact source not confirmed");
    expect(runSelectable(INCOMPLETE)).toBe(false);
    expect(runBlockReason({ ...INCOMPLETE, warnings: ["The provider reported an incomplete response."] })).toBe("the provider stopped before it finished");
    expect(runBlockReason({ ...INCOMPLETE, warnings: undefined })).toBe("outputs withheld");
    expect(runBlockReason({ ...RUN, runtime_kind: "mock_safe_preview" })).toBe("not a calculation");
    expect(runBlockReason({ ...RUN, status: "failed" })).toBe("the script raised an error");
    expect(runBlockReason({ ...RUN, status: "running", completed_at: null })).toBe("not finished yet");
  });

  it("puts the status and the reason in the option label of a run it cannot attach", () => {
    expect(runOptionLabel(RUN)).toBe("2026-11-10 14:02 UTC · parameters ae8f1836");
    expect(runOptionLabel(INCOMPLETE)).toBe("2026-11-24 19:01 UTC · parameters ae8f1836 · incomplete: outputs withheld, exact source not confirmed");
    expect(runOptionLabel({ ...RUN, runtime_kind: "mock_safe_preview" })).toBe("2026-11-10 14:02 UTC · parameters ae8f1836 · safe preview: not a calculation");
    expect(runOptionLabel({ ...RUN, status: "timed_out", completed_at: null })).toBe("2026-11-10 14:00 UTC · parameters ae8f1836 · timed out: hit the time limit");
  });

  it("refuses before submit when the listing already knows the run cannot be attached", () => {
    expect(runPickReason([INCOMPLETE, { ...INCOMPLETE, run_id: "7d3934ee0000" }], "")).toBe(
      "No run of this script can be attached · 2 incomplete: outputs withheld, exact source not confirmed",
    );
    expect(runPickReason([INCOMPLETE, RUN], "")).toBe("Choose a completed run");
    expect(runPickReason([INCOMPLETE, RUN], INCOMPLETE.run_id)).toBe(
      "Run dfbc695d is incomplete (outputs withheld, exact source not confirmed); attach a completed run",
    );
    expect(runPickReason([INCOMPLETE, RUN], RUN.run_id)).toBe("");
    // Un id que el listado no conoce lo comprueba Gamma al enviar.
    expect(runPickReason([INCOMPLETE, RUN], "unknown-run")).toBe("");
    expect(runPickReason([], "")).toBe("This script has no runs yet; run it in Strategy Lab first");
    expect(runPickReason([], "", true)).toBe("Loading the script's runs…");
  });

  it("marks a sweep whose latest point runs are not all completed, as the walk-forward needs every point", () => {
    // Punto 0: incompleto y luego repetido con éxito (manda el último intento); punto 1 completo; punto 2 sin ejecutar.
    const runs = [
      point(0, "incomplete", "2026-11-24T19:05:10"),
      point(1, "completed", "2026-11-24T19:06:00"),
      point(0, "completed", "2026-11-24T19:07:00"),
    ];
    const partial = sweepReadiness(SWEEP, runs);
    expect(partial).toEqual({ completed: 2, total: 3, reason: "2 of 3 points completed; walk-forward needs every point" });
    expect(sweepOptionLabel(SWEEP, partial)).toBe("Sweep 7d3934ee · 3 points · lookback · 2 of 3 completed");
    expect(sweepPickReason([SWEEP], runs, SWEEP.sweep_id)).toBe("Sweep 7d3934ee: 2 of 3 points completed; walk-forward needs every point");
    expect(sweepPickReason([SWEEP], runs, "")).toBe("");

    // El último intento del punto 0 es ahora incompleto: ya no cuenta como completado.
    const regressed = [...runs, point(0, "incomplete", "2026-11-24T19:08:00"), point(2, "completed", "2026-11-24T19:09:00")];
    expect(sweepReadiness(SWEEP, regressed).completed).toBe(2);

    const done = [...runs, point(2, "completed", "2026-11-24T19:09:00")];
    const ready = sweepReadiness(SWEEP, done);
    expect(ready.reason).toBeNull();
    expect(sweepOptionLabel(SWEEP, ready)).toBe("Sweep 7d3934ee · 3 points · lookback");
    expect(sweepPickReason([SWEEP], done, SWEEP.sweep_id)).toBe("");
  });
});

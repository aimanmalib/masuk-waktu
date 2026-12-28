"use client";

import { useEffect, useMemo } from "react";
import { cn } from "cn";
import jakim from "@/agent/config/jakim.json";
import { minutesBetween } from "@/lib/config";
import { useRun, type Phase, type RunAction } from "@/lib/run";
import { callText, isPending, spanId, type Pending, type StageCase, type StageRun } from "@/lib/stage";
import { useT } from "@/components/kit/providers";
import { Stamp } from "@/components/kit/stamp";
import { Stepper, type StepperStep } from "@/components/kit/stepper";
import { TraceId } from "@/components/product/happened";

/** A command from the stage controls, numbered so the same command twice in a row still reaches every column. */
export type Command = { type: RunAction["type"]; n: number };

/** One version's column: its recorded spans replayed at their real pace, then its answer against JAKIM's. */
export function StageColumn({ c, run, command, onPhase }: {
  c: StageCase;
  run: StageRun | Pending;
  command: Command;
  onPhase: (version: string, phase: Phase) => void;
}) {
  const { t } = useT();
  return (
    <section data-version={run.version} data-state={isPending(run) ? "pending" : "recorded"} className="min-w-0 border-t-2 border-foreground pt-4">
      <h2 className="text-xl font-semibold">{t(`stage.${run.version}`)}</h2>
      <p className="mt-1 text-sm text-muted-foreground">{t(`stage.${run.version}Lead`)}</p>
      {isPending(run) ? (
        <div className="mt-6 rounded-xl border border-dashed border-input p-4">
          <p className="font-semibold">{t("stage.pending")}</p>
          <p className="mt-1 text-sm text-muted-foreground">{t("stage.pendingLead", { model: run.alias })}</p>
        </div>
      ) : (
        <Recorded c={c} run={run} command={command} onPhase={onPhase} />
      )}
    </section>
  );
}

function Recorded({ c, run, command, onPhase }: { c: StageCase; run: StageRun; command: Command; onPhase: (v: string, p: Phase) => void }) {
  const { t, locale } = useT();
  const n = (v: number) => v.toLocaleString(locale === "ms" ? "ms-MY" : "en-GB");
  // JAKIM's time moves by a minute from one day to the next, so each card names the day its version was asked.
  const askedOn = new Intl.DateTimeFormat(locale === "ms" ? "ms-MY" : "en-GB", { day: "numeric", month: "short", timeZone: jakim.timezone })
    .format(new Date(run.askedAt));
  const spans = useMemo(() => run.steps.map((s, i) => ({ id: `${i}`, op: s.kind, ms: s.paceMs })), [run]);
  const { state, dispatch } = useRun(spans);
  useEffect(() => {
    if (command.n > 0) dispatch({ type: command.type });
  }, [command, dispatch]);
  useEffect(() => onPhase(run.version, state.phase), [onPhase, run.version, state.phase]);

  const steps: StepperStep[] = run.steps.map((s, i) => ({
    id: `${i}`,
    label: s.kind === "tool" ? t(`stage.tool.${s.tool}`) : t(`stage.step.${spanId(run.steps, i)}`),
    detail: s.kind === "tool" ? callText(s) : run.model,
    meta: [
      s.ms === null ? null : t("stage.ms", { ms: n(s.ms) }),
      s.tokensIn === null ? null : t("try.stepTokens", { input: n(s.tokensIn), output: n(s.tokensOut ?? 0) }),
      s.bytes === null ? null : t("try.stepBytes", { bytes: n(s.bytes) }),
      t(s.ok ? "stage.statusOk" : "stage.statusError"),
      s.reply === null ? null : t("stage.reply", { reply: s.reply }),
    ].filter((m): m is string => m !== null),
    ms: s.paceMs,
  }));
  const done = state.phase === "done";
  const truth = run.truth;
  const off = run.answerTime ? minutesBetween(run.answerTime, truth.time) : null;
  // What the stamp says about a wrong answer. A time with no timetable behind it is not "late": it was made up.
  const verdict = () => {
    if (run.madeUp) return t("stage.madeUp");
    if (off === null) return t("stage.noTime");
    if (off > 0) return t("probe.early", { minutes: off });
    return off < 0 ? t("stage.late", { minutes: -off }) : t("stage.wrong");
  };

  return (
    <div className="mt-6" data-phase={state.phase}>
      <Stepper steps={steps} active={state.step} runId={state.runId} layout="list" />
      <div className="rounded-xl border border-foreground p-4" data-outcome={done ? (run.correct ? "right" : "wrong") : "running"}>
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 text-sm">
          <p className="font-semibold">{t("probe.agentSaid")}</p>
          <p className="tabular-nums" data-testid="stage-asked">{t("stage.asked", { date: askedOn })}</p>
        </div>
        {run.answerTime ? (
          <p className={cn("font-mono text-3xl font-bold tabular-nums tracking-display transition-opacity", !done && "opacity-25")}>{run.answerTime}</p>
        ) : (
          <p lang={c.lang} data-testid="stage-words" className={cn("mt-1 text-lg font-semibold transition-opacity", !done && "opacity-25")}>
            “{run.answer}”
          </p>
        )}
        <p className="mt-1 font-mono text-xs">
          {run.zone && (run.zoneName ? t("probe.zone", { zone: run.zone, zoneName: run.zoneName }) : t("stage.noSuchZone", { zone: run.zone }))}
        </p>
        <div className={cn("mt-3 flex flex-wrap items-center justify-between gap-3 border-t border-foreground pt-3", !done && "invisible")} aria-hidden={!done}>
          <div className="min-w-0">
            <p className="text-sm">{t("probe.truth", { place: c.place, zone: truth.zone })}</p>
            <p className="font-mono text-xl font-bold tabular-nums">{truth.time}</p>
          </div>
          {done &&
            (run.correct ? (
              <Stamp tone="ink" className="text-sm">{t("stage.right")}</Stamp>
            ) : (
              <Stamp className="text-sm">
                {verdict()}
              </Stamp>
            ))}
        </div>
        <p className="mt-3 font-mono text-xs tabular-nums" data-testid="stage-total">
          {t("try.total", { ms: n(run.latencyMs), tokens: n(run.tokensIn + run.tokensOut), neurons: n(Math.round(run.neurons * 10) / 10) })}
        </p>
        <div className="mt-3">
          <TraceId id={run.traceId} />
        </div>
      </div>
    </div>
  );
}

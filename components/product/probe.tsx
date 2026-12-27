"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { useReducedMotion } from "motion/react";
import { RotateCcw } from "lucide-react";
import { cn } from "cn";
import { demo, earlyBy } from "@/lib/config";
import { rested, useRun, type RunState } from "@/lib/run";
import { useT } from "@/components/kit/providers";
import { Button } from "@/components/ui/button";
import { Stamp } from "@/components/kit/stamp";
import { Stepper, type StepperStep } from "@/components/kit/stepper";

const probe = demo.probe;

/** What a screen reader hears for the hero frame; the span count comes from the recorded run, never from the copy. */
export const frameLabel = (t: ReturnType<typeof useT>["t"]) =>
  t("hero.frameLabel", { count: probe.spans.length, answer: probe.answer.time, place: probe.place, truth: probe.truth.time });

// `skipped`: the replay did not play because the visitor asked for less motion (set after hydration, so the attribute is real).
type Run = ReturnType<typeof useRun> & { skipped: boolean };
const HeroContext = createContext<Run | null>(null);
export const useHero = () => {
  const value = useContext(HeroContext);
  if (!value) throw new Error("hero parts must sit inside <HeroRun>");
  return value;
};

/** One recorded run shared by the horizon and the rail. The page opens on its end state, then plays it once: the single unprompted motion. */
export function HeroRun({ children }: { children: ReactNode }) {
  const run = useRun(probe.spans, rested());
  const reduce = useReducedMotion();
  const [skipped, setSkipped] = useState(false);
  const { dispatch } = run;
  useEffect(() => {
    if (reduce) {
      setSkipped(true);
      dispatch({ type: "finish" });
      return;
    }
    const timer = setTimeout(() => dispatch({ type: "play" }), demo.hero.startDelayMs);
    return () => clearTimeout(timer);
  }, [dispatch, reduce]);
  return <HeroContext.Provider value={{ ...run, skipped }}>{children}</HeroContext.Provider>;
}

/** The spans of the recorded run, labelled for people; the operation name Sentry shows sits under each label. */
export function useSpanSteps(): StepperStep[] {
  const { t } = useT();
  return probe.spans.map((s) => ({ id: s.id, label: t(`spans.${s.id}`), detail: s.op, ms: s.ms }));
}

/**
 * The answer card: the clock the agent gave, the zone it picked, and (once the run is done) what JAKIM says for the
 * place that was asked about. Rests on the conflict, not on a happy ending.
 */
export function ProbeCard({ run, compact = false }: { run: RunState; compact?: boolean }) {
  const { t } = useT();
  const done = run.phase === "done";
  return (
    <div data-outcome={done ? "wrong" : "running"} className={cn("flex flex-col", compact ? "gap-2" : "gap-3")}>
      <p className="text-sm text-muted-foreground">{t("probe.question")}</p>
      <div>
        <p className="text-sm font-semibold">{t("probe.agentSaid")}</p>
        <p
          className={cn(
            "font-mono font-bold tabular-nums tracking-display transition-opacity",
            compact ? "text-3xl" : "text-7xl",
            run.step < probe.spans.length && !done && "opacity-25",
          )}
        >
          {probe.answer.time}
        </p>
        <p className="mt-1 font-mono text-xs">{t("probe.zone", { zone: probe.answer.zone, zoneName: probe.answer.zoneName })}</p>
      </div>
      <div className={cn("flex flex-wrap items-center justify-between gap-3 border-t border-foreground pt-3", !done && "invisible")} aria-hidden={!done}>
        <div className="min-w-0">
          <p className="text-sm">{t("probe.truth", { place: probe.place, zone: probe.truth.zone })}</p>
          <p className={cn("font-mono font-bold tabular-nums", compact ? "text-xl" : "text-3xl")}>{probe.truth.time}</p>
        </div>
        {done && <Stamp className={compact ? "text-sm" : undefined}>{t("probe.early", { minutes: earlyBy })}</Stamp>}
      </div>
    </div>
  );
}

/** The span rail under the hero: every step finishes, which is the point. */
export function HeroRail() {
  const { state, dispatch } = useHero();
  const { t } = useT();
  const steps = useSpanSteps();
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-x-6 gap-y-1">
        <h2 className="text-xl font-semibold">{t("probe.spansTitle")}</h2>
        <div className={cn("flex flex-wrap items-center gap-x-4", state.phase !== "done" && "invisible")}>
          <p className="text-sm text-muted-foreground">{t("probe.allOk")}</p>
          <Button variant="outline" onClick={() => dispatch({ type: "play" })}>
            <RotateCcw aria-hidden="true" />
            {t("hero.replay")}
          </Button>
        </div>
      </div>
      <Stepper steps={steps} active={state.step} runId={state.runId} />
      <p className="mt-4 text-xs text-muted-foreground">{t("probe.measured", { date: probe.measuredOn })}</p>
    </div>
  );
}

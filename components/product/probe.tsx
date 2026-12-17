"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { useReducedMotion } from "motion/react";
import { cn } from "cn";
import { demo, earlyBy } from "@/lib/config";
import { useRun, type RunState } from "@/lib/run";
import { useT } from "@/components/kit/providers";
import { PhoneFrame } from "@/components/kit/device";
import { Stamp } from "@/components/kit/stamp";
import { Stepper, type StepperStep } from "@/components/kit/stepper";

const probe = demo.probe;

/** What a screen reader hears for the hero frame; the span count comes from the recorded run, never from the copy. */
const frameLabel = (t: ReturnType<typeof useT>["t"]) =>
  t("hero.frameLabel", { count: probe.spans.length, answer: probe.answer.time, place: probe.place, truth: probe.truth.time });

// `skipped`: the replay did not play because the visitor asked for less motion (set after hydration, so the attribute is real).
type Run = ReturnType<typeof useRun> & { skipped: boolean };
const HeroContext = createContext<Run | null>(null);
const useHero = () => {
  const value = useContext(HeroContext);
  if (!value) throw new Error("hero parts must sit inside <HeroRun>");
  return value;
};

const AUTOPLAY_DELAY_MS = 700;

/** One recorded run shared by the phone and the rail. It plays once on load: the single unprompted motion on the page. */
export function HeroRun({ children }: { children: ReactNode }) {
  const run = useRun();
  const reduce = useReducedMotion();
  const [skipped, setSkipped] = useState(false);
  const { dispatch } = run;
  useEffect(() => {
    if (reduce) {
      setSkipped(true);
      dispatch({ type: "finish" });
      return;
    }
    const timer = setTimeout(() => dispatch({ type: "play" }), AUTOPLAY_DELAY_MS);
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

/** Laptop and up: the answer card inside a drawn phone, the spans listed under it as Sentry would list them. */
export function HeroPhone() {
  const { state, skipped } = useHero();
  const { t } = useT();
  return (
    <div className="flex flex-col items-center max-lg:hidden" data-autoplay={skipped ? "off" : "on"}>
      <PhoneFrame className="w-70">
        <div
          role="img"
          aria-label={frameLabel(t)}
          className="h-full"
        >
          <div aria-hidden="true" className="h-full">
            <ProbeCard run={state} compact />
          </div>
        </div>
      </PhoneFrame>
    </div>
  );
}

/** Phone: the same card with no frame around it, above the button. */
export function HeroCard() {
  const { state, skipped } = useHero();
  const { t } = useT();
  return (
    <div className="rounded-xl border border-foreground p-3 lg:hidden" data-autoplay={skipped ? "off" : "on"}>
      <div role="img" aria-label={frameLabel(t)}>
        <div aria-hidden="true">
          <ProbeCard run={state} compact />
        </div>
      </div>
    </div>
  );
}

/** The span rail under the hero: every step finishes, which is the point. */
export function HeroRail() {
  const { state } = useHero();
  const { t } = useT();
  const steps = useSpanSteps();
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h2 className="text-xl font-semibold">{t("probe.spansTitle")}</h2>
        <p className={cn("text-sm text-muted-foreground", state.phase !== "done" && "invisible")}>{t("probe.allOk")}</p>
      </div>
      <Stepper steps={steps} active={state.step} runId={state.runId} />
      <p className="mt-4 text-xs text-muted-foreground">{t("probe.measured", { date: probe.measuredOn })}</p>
    </div>
  );
}

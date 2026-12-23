"use client";

import { useEffect, useState } from "react";
import { animate, motion, useMotionValue, useTransform, type MotionValue } from "motion/react";
import { cn } from "cn";
import { demo, earlyBy, toClock, toMinutes } from "@/lib/config";
import { useT } from "@/components/kit/providers";
import { Stamp } from "@/components/kit/stamp";
import { frameLabel, useHero } from "@/components/product/probe";

const { probe, hero } = demo;
const said = toMinutes(probe.answer.time);
const truth = toMinutes(probe.truth.time);
const replayMs = probe.spans.reduce((sum, s) => sum + s.ms, 0);
const DISC = "mx-auto size-18 lg:size-36";

/** The sun with the clock on it. One is drawn above the line and one below, both clipped at the line, so it changes as it crosses. */
function Sun({ minute, below = false }: { minute: MotionValue<number>; below?: boolean }) {
  // At the agent's time the sun rests on the line; at JAKIM's time it has gone under it. One diameter = the minutes between.
  const y = useTransform(minute, (m) => `${((m - said) / Math.abs(truth - said || 1)) * 100 - (below ? 100 : 0)}%`);
  const clock = useTransform(minute, toClock);
  return (
    <motion.div
      style={{ y }}
      className={cn(
        DISC,
        "grid place-items-center rounded-full font-mono text-sm font-semibold tabular-nums lg:text-xl",
        below ? "border-2 border-primary bg-accent text-accent-foreground" : "bg-primary text-primary-foreground",
      )}
    >
      <motion.span>{clock}</motion.span>
    </motion.div>
  );
}

/**
 * The recorded wrong answer, played against the sky: while the spans run the sun comes down, the agent answers with the
 * sun still on the line, and the clock goes on to the time JAKIM gives for the place that was asked. It rests on the conflict.
 * Every value comes from data/stage.json; the drawing shows the order and the minutes between, not an astronomical height.
 */
export function Horizon() {
  const { t } = useT();
  const { state, skipped } = useHero();
  const [landed, setLanded] = useState(false);
  const minute = useMotionValue(said - hero.leadMinutes);
  const answered = state.phase === "done";

  useEffect(() => {
    if (state.phase === "idle") return;
    if (skipped) {
      minute.set(truth);
      setLanded(true);
      return;
    }
    setLanded(false);
    if (state.phase === "running") minute.set(said - hero.leadMinutes);
    const run =
      state.phase === "running"
        ? animate(minute, said, { duration: replayMs / 1000, ease: "linear" })
        : animate(minute, truth, { duration: hero.settleMs / 1000, ease: "linear", onComplete: () => setLanded(true) });
    return () => run.stop();
  }, [state.phase, state.runId, skipped, minute]);

  const span = probe.spans[state.step];
  return (
    <div role="img" aria-label={frameLabel(t)} data-autoplay={skipped ? "off" : "on"} data-testid="horizon">
      <div aria-hidden="true" data-outcome={landed ? "wrong" : "running"}>
        <div className="border-b-2 border-foreground bg-accent text-accent-foreground">
          <div className="mx-auto max-w-content px-5 sm:px-8">
            <div className="@container grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-end gap-x-2 lg:gap-x-10">
              <div className="relative pt-2">
                <p className={cn("absolute bottom-2 text-sm font-semibold", (answered || !span) && "invisible")}>{span && t(`spans.${span.id}`)}</p>
                <div className={cn("transition-opacity", !answered && "opacity-0")}>
                  <p className="text-sm font-semibold">{t("probe.agentSaid")}</p>
                  <p className="text-xs">{t("probe.zone", { zone: probe.answer.zone, zoneName: probe.answer.zoneName })}</p>
                  <p className="mt-1 font-mono text-clock font-bold tabular-nums tracking-display">{probe.answer.time}</p>
                </div>
              </div>
              <div className="relative self-stretch">
                {/* taller than its row, so the sun can come from behind the headline; clipped only at the line */}
                <div className="absolute inset-x-0 bottom-0 flex h-[200%] flex-col justify-end overflow-hidden">
                  <Sun minute={minute} />
                </div>
                <div className={cn(DISC, "mt-2 opacity-0")} />
                {answered && <div className={cn(DISC, "absolute inset-x-0 bottom-0 rounded-full border-2 border-dashed border-foreground")} />}
              </div>
              <p className="justify-self-end pb-3 text-right text-sm text-balance lg:max-w-60 lg:text-lg">{t("probe.question")}</p>
            </div>
          </div>
        </div>
        <div className="mx-auto max-w-content px-5 sm:px-8">
          <div className="@container grid grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-start gap-x-2 lg:gap-x-10">
            <div className="pt-4 lg:pt-8">{landed && <Stamp className="text-xs lg:text-xl">{t("probe.early", { minutes: earlyBy })}</Stamp>}</div>
            <div className="overflow-hidden">
              <Sun minute={minute} below />
            </div>
            <div className={cn("justify-self-end pt-1 text-right transition-opacity", !landed && "opacity-0")}>
              <p className="font-mono text-clock font-bold tabular-nums tracking-display">{probe.truth.time}</p>
              <p className="mt-1 text-sm font-semibold text-balance">{t("probe.truth", { place: probe.place, zone: probe.truth.zone })}</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

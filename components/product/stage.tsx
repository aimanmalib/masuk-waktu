"use client";

import { useEffect, useRef } from "react";
import { cn } from "cn";
import { demo } from "@/lib/config";
import { useRun } from "@/lib/run";
import { useT } from "@/components/kit/providers";
import { Stepper } from "@/components/kit/stepper";
import { Button } from "@/components/ui/button";
import { ProbeCard, useSpanSteps } from "@/components/product/probe";

/**
 * One question, three agents. Each column is one version; a column plays a RECORDED run span by span.
 * Until a version has been measured on the golden set its column says so instead of showing anything made up.
 */
export function Stage() {
  const { t } = useT();
  const { state, dispatch } = useRun();
  const steps = useSpanSteps();
  const total = demo.probe.spans.length;
  const caption =
    state.phase === "idle"
      ? t("stage.captionIdle")
      : state.phase === "done"
        ? t("stage.captionDone")
        : t("stage.captionRunning", { step: state.step + 1, total });

  // Focus follows the replay for keyboard users: the caption is the live region, the buttons keep focus.
  const captionRef = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (state.phase === "done") captionRef.current?.focus();
  }, [state.phase]);

  return (
    <div>
      <div className="flex flex-wrap items-center gap-3">
        <Button onClick={() => dispatch({ type: "play" })} disabled={state.phase === "running" && state.auto}>
          {t("stage.play")}
        </Button>
        <Button variant="outline" onClick={() => dispatch({ type: "next" })}>
          {t("stage.next")}
        </Button>
        {state.phase !== "idle" && (
          <Button variant="ghost" onClick={() => dispatch({ type: "reset" })}>
            {t("stage.again")}
          </Button>
        )}
      </div>
      <p ref={captionRef} tabIndex={-1} aria-live="polite" data-testid="caption" className="mt-4 min-h-touch text-lg font-semibold outline-none">
        {caption}
      </p>

      <div className="mt-6 grid gap-x-8 gap-y-10 lg:grid-cols-3">
        {demo.versions.map((v) => (
          <section key={v.id} data-version={v.id} className="min-w-0 border-t-2 border-foreground pt-4">
            <h2 className="text-xl font-semibold">{t(`stage.${v.id}`)}</h2>
            <p className="mt-1 text-sm text-muted-foreground">{t(`stage.${v.id}Lead`)}</p>
            {v.state === "recorded" ? (
              <div className="mt-6" data-phase={state.phase}>
                <Stepper steps={steps} active={state.step} runId={state.runId} layout="list" />
                <div className={cn("mt-2 rounded-xl border border-foreground p-4", state.phase === "idle" && "opacity-60")}>
                  <ProbeCard run={state} compact />
                </div>
              </div>
            ) : (
              <div className="mt-6 rounded-xl border border-dashed border-input p-4">
                <p className="font-semibold">{t("stage.pending")}</p>
                <p className="mt-1 text-sm text-muted-foreground">{t("stage.pendingLead")}</p>
              </div>
            )}
          </section>
        ))}
      </div>
    </div>
  );
}

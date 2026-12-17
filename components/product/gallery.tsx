"use client";

import type { ReactNode } from "react";
import { toast } from "sonner";
import { idle, type RunState } from "@/lib/run";
import { demo, earlyBy } from "@/lib/config";
import { useT } from "@/components/kit/providers";
import { BrowserFrame, PhoneFrame } from "@/components/kit/device";
import { Stamp } from "@/components/kit/stamp";
import { Stepper } from "@/components/kit/stepper";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ProbeCard, useSpanSteps } from "@/components/product/probe";

const SWATCHES = ["bg-background", "bg-foreground", "bg-primary", "bg-accent", "bg-secondary", "bg-border"];
const SIZES = ["text-7xl", "text-3xl", "text-xl", "text-lg", "text-base", "text-sm", "text-xs"];

/** /dev: every component in every state, on one page. Look here before building a new screen. */
export function Gallery() {
  const { t } = useT();
  const steps = useSpanSteps();
  const mid: RunState = { phase: "running", step: 2, auto: false, runId: 1 };
  const done: RunState = { phase: "done", step: demo.probe.spans.length, auto: false, runId: 1 };

  return (
    <div className="mt-10 flex flex-col gap-section">
      <Block title={t("dev.tokens")}>
        <div className="flex flex-wrap gap-3">
          {SWATCHES.map((name) => (
            <div key={name} className="text-xs">
              <div className={`size-16 rounded-lg border border-input ${name}`} />
              <code className="mt-1 block font-mono">{name.slice(3)}</code>
            </div>
          ))}
        </div>
        <div className="mt-6 flex flex-col gap-2">
          {SIZES.map((name) => (
            <p key={name} className={`${name} truncate font-semibold`}>
              {name} {demo.probe.answer.time}
            </p>
          ))}
        </div>
      </Block>

      <Block title={t("dev.buttons")}>
        <div className="flex flex-wrap items-center gap-3">
          <Button size="lg">{t("hero.primary")}</Button>
          <Button>{t("stage.play")}</Button>
          <Button variant="outline">{t("stage.next")}</Button>
          <Button variant="ghost">{t("stage.again")}</Button>
          <Button disabled>{t("stage.play")}</Button>
          <Badge>{t("stage.statusOk")}</Badge>
          <Badge variant="secondary">{t("stage.table.pending")}</Badge>
          <Badge variant="outline">{t("stage.pending")}</Badge>
        </div>
      </Block>

      <Block title={t("dev.stepper")}>
        <div className="flex flex-col gap-8">
          <Stepper steps={steps} active={-1} />
          <Stepper steps={steps} active={2} />
          <Stepper steps={steps} active={2} failed />
          <Stepper steps={steps} active={steps.length} />
          <Stepper steps={steps} active={1} layout="list" className="max-w-form" />
        </div>
      </Block>

      <Block title={t("dev.card")}>
        <div className="flex flex-wrap items-center gap-8">
          <Stamp>{t("probe.early", { minutes: earlyBy })}</Stamp>
          <Stamp tone="ink">{t("probe.early", { minutes: earlyBy })}</Stamp>
        </div>
        <div className="mt-8 grid max-w-form gap-8">
          {[idle, mid, done].map((run) => (
            <div key={run.phase} className="rounded-xl border border-foreground p-4">
              <ProbeCard run={run} />
            </div>
          ))}
        </div>
      </Block>

      <Block title={t("dev.frames")}>
        <div className="grid gap-x-4 gap-y-10 sm:grid-cols-2 lg:grid-cols-4">
          {[idle, mid, done].map((run) => (
            <PhoneFrame key={run.phase} label={run.phase}>
              <ProbeCard run={run} compact />
            </PhoneFrame>
          ))}
        </div>
        <BrowserFrame label="answer" address="masuk-waktu/try" className="mt-10">
          <ProbeCard run={done} />
        </BrowserFrame>
      </Block>

      <Block title={t("dev.toasts")}>
        <div className="flex flex-wrap gap-3">
          <Button variant="outline" onClick={() => toast.success(t("dev.toastOkText"))}>
            {t("dev.toastOk")}
          </Button>
          <Button variant="outline" onClick={() => toast.error(t("dev.toastFailText"))}>
            {t("dev.toastFail")}
          </Button>
        </div>
      </Block>
    </div>
  );
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-t border-foreground pt-6">
      <h2 className="mb-6 text-xl font-semibold">{title}</h2>
      {children}
    </section>
  );
}

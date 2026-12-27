"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { Phase, RunAction } from "@/lib/run";
import { caseFor, places, stage } from "@/lib/stage";
import { useT } from "@/components/kit/providers";
import { Segmented } from "@/components/kit/segmented";
import { Button } from "@/components/ui/button";
import { StageColumn, type Command } from "@/components/product/stage-column";
import { StageTable } from "@/components/product/stage-table";

/**
 * One question at a time, three agents. Each column replays a RECORDED run of one version, span by span, at the pace Sentry
 * measured. The Play button starts all three at once, so the fastest finished answer is not always the right one.
 * A version with no run yet says so instead of showing anything made up.
 */
export function Stage() {
  const { t, locale } = useT();
  const [caseId, setCaseId] = useState(() => caseFor(places[0], locale).id);
  const c = stage.cases.find((x) => x.id === caseId) ?? stage.cases[0];
  const [command, setCommand] = useState<Command>({ type: "reset", n: 0 });
  const [phases, setPhases] = useState<Record<string, Phase>>({});
  // auto: Play was pressed and not interrupted by Next or Start over; Play stays usable during a walk by hand.
  const [auto, setAuto] = useState(false);
  const send = (type: RunAction["type"]) => {
    setAuto(type === "play");
    setCommand((prev) => ({ type, n: prev.n + 1 }));
  };
  const choose = (place: string, lang: string) => {
    setCaseId(caseFor(place, lang).id);
    send("reset");
  };
  const onPhase = useCallback((version: string, phase: Phase) => setPhases((p) => (p[version] === phase ? p : { ...p, [version]: phase })), []);

  const recorded = c.runs.filter((r) => !r.pending).map((r) => r.version);
  const states = recorded.map((v) => phases[v] ?? "idle");
  const phase: Phase = states.every((s) => s === "done") ? "done" : states.some((s) => s !== "idle") ? "running" : "idle";
  const wrong = c.runs.filter((r) => !r.pending && !r.correct).length;
  const refused = c.runs.some((r) => !r.pending && !r.correct && r.steps.some((s) => s.reply));
  const caption =
    phase === "idle"
      ? t("stage.captionIdle")
      : phase === "done"
        ? t(refused ? "stage.captionDoneEmpty" : "stage.captionDone", { wrong, right: recorded.length - wrong, count: recorded.length })
        : t("stage.captionRunning");

  // Focus follows the replay for keyboard users: the caption is the live region, the buttons keep focus.
  const captionRef = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (phase === "done") captionRef.current?.focus();
  }, [phase]);

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
        <div className="flex flex-wrap gap-x-6 gap-y-4">
          <Segmented
            legend={t("stage.question")}
            name="stage-place"
            value={c.place}
            options={places.map((place) => ({ value: place, label: place }))}
            onChange={(place) => choose(place, c.lang)}
          />
          <Segmented
            legend={t("stage.language")}
            name="stage-lang"
            value={c.lang}
            options={stage.cases.filter((x) => x.place === c.place).map((x) => ({ value: x.lang, label: t(`stage.lang.${x.lang}`) }))}
            onChange={(lang) => choose(c.place, lang)}
          />
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={() => send("play")} disabled={phase === "running" && auto}>
            {t("stage.play")}
          </Button>
          <Button variant="outline" onClick={() => send("next")}>
            {t("stage.next")}
          </Button>
          {phase !== "idle" && (
            <Button variant="ghost" onClick={() => send("reset")}>
              {t("stage.again")}
            </Button>
          )}
        </div>
      </div>
      <blockquote className="mt-8 max-w-prose text-xl font-semibold tracking-display sm:text-3xl" lang={c.lang} data-testid="stage-question">
        “{c.question}”
      </blockquote>
      <p ref={captionRef} tabIndex={-1} aria-live="polite" data-testid="caption" className="mt-3 min-h-touch text-lg outline-none">
        {caption}
      </p>

      <div className="mt-6 grid gap-x-8 gap-y-10 lg:grid-cols-3">
        {c.runs.map((run) => (
          <StageColumn key={`${c.id}-${run.version}`} c={c} run={run} command={command} onPhase={onPhase} />
        ))}
      </div>

      <StageTable />
    </div>
  );
}

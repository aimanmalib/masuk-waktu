"use client";

import { useState } from "react";
import { cn } from "cn";
import { ChevronRight, Copy } from "lucide-react";
import { callText, type Happened as Record } from "@/lib/answer";
import { useT } from "@/components/kit/providers";
import { Button } from "@/components/ui/button";

/** The trace ID with a copy button: the way from this card to the same run in Sentry. */
export function TraceId({ id, label }: { id: string; label?: string }) {
  const { t } = useT();
  const [note, setNote] = useState("");
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(id);
      setNote(t("try.copied"));
    } catch {
      setNote(t("try.copyFailed"));
    }
  };
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <span className="text-sm font-semibold">{label ?? t("try.trace")}</span>
      <code className="min-w-0 font-mono text-xs break-all select-all" data-testid="trace-id">
        {id}
      </code>
      <Button variant="outline" size="sm" onClick={copy} aria-label={label ? `${t("try.copy")}: ${label}` : t("try.copy")} className="min-w-touch">
        <Copy aria-hidden="true" />
        <span className="max-sm:sr-only">{t("try.copy")}</span>
      </Button>
      <span role="status" className="text-sm text-muted-foreground">
        {note}
      </span>
    </div>
  );
}

/** The steps of one run in order, each with a bar for its own duration. A step with no duration on record has no bar. */
export function Steps({ steps }: { steps: Record["steps"] }) {
  const { t } = useT();
  const longest = Math.max(1, ...steps.map((step) => step.ms ?? 0));
  return (
    <ol className="mt-3 flex flex-col gap-3">
      {steps.map((step, i) => {
        const failed = step.kind === "tool" && !!step.error;
        return (
          <li key={i} data-step={step.kind} data-failed={failed || undefined} className="min-w-0">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4">
              <span className={cn("min-w-0 font-mono text-sm break-words", step.kind === "model" && "font-sans font-semibold")}>
                {step.kind === "model" ? t("try.stepModel") : callText(step)}
              </span>
              <span className="font-mono text-xs tabular-nums text-muted-foreground">
                {step.ms === null ? "" : t("try.stepMs", { ms: step.ms })}
              </span>
            </div>
            {step.ms !== null && (
              <div className="mt-1 h-2 rounded-sm bg-muted" aria-hidden="true">
                <div
                  className={cn("h-full rounded-sm", failed ? "bg-primary" : "bg-foreground")}
                  style={{ width: `${Math.max(2, ((step.ms ?? 0) / longest) * 100)}%` }}
                />
              </div>
            )}
            <p className="mt-1 font-mono text-xs tabular-nums">
              {step.kind === "model"
                ? t("try.stepTokens", { input: step.input_tokens, output: step.output_tokens })
                : [step.status, step.payload_bytes === null ? null : t("try.stepBytes", { bytes: step.payload_bytes })]
                    .filter(Boolean)
                    .join(", ")}
            </p>
            {failed && (
              <p className="mt-1 inline-block rounded-sm bg-primary px-2 text-sm font-semibold text-primary-foreground">
                {t("try.stepFailed", { error: step.error! })}
              </p>
            )}
          </li>
        );
      })}
    </ol>
  );
}

/**
 * "What happened": the run's model and tool calls in order, each with its own time and tokens, drawn as a waterfall
 * of durations the way a trace view draws spans. A step that raised is marked and named.
 */
export function Happened({ record, open = false }: { record: Record; open?: boolean }) {
  const { t } = useT();
  return (
    <details open={open} className="group border-t border-foreground pt-1" data-testid="happened">
      <summary className="flex min-h-touch cursor-pointer items-center gap-2 font-semibold">
        <ChevronRight aria-hidden="true" className="size-4 transition-transform group-open:rotate-90" />
        {t("try.happened")}
      </summary>
      <p className="text-sm text-muted-foreground">{t("try.happenedLead")}</p>
      <Steps steps={record.steps} />
      <p className="mt-4 font-mono text-xs tabular-nums" data-testid="total">
        {t("try.total", {
          ms: record.latency_ms,
          tokens: record.input_tokens + record.output_tokens,
          neurons: record.neurons,
        })}
      </p>
    </details>
  );
}

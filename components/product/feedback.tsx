"use client";

import { useId, useState, type FormEvent } from "react";
import { cn } from "cn";
import settings from "@/agent/config/feedback.json";
import type { FeedbackReply, Verdict } from "@/lib/feedback";
import { useT } from "@/components/kit/providers";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";

type State = "idle" | "sending" | "sent" | "failed";

function Mark({ verdict }: { verdict: Verdict }) {
  return (
    <svg viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {verdict === "right" ? <path d="M3 8.5 6.5 12 13 4.5" /> : <path d="M4 4l8 8M12 4l-8 8" />}
    </svg>
  );
}

/**
 * "Is this time right?" under one answer: a verdict, an optional note, and one send. It goes to Sentry as User Feedback
 * on this answer's trace, through /api/feedback; the browser never holds the DSN. Settings: agent/config/feedback.json.
 */
export function Feedback({ traceId }: { traceId: string }) {
  const { t } = useT();
  const ids = useId();
  const [verdict, setVerdict] = useState<Verdict | null>(null);
  const [note, setNote] = useState("");
  const [state, setState] = useState<State>("idle");
  const [error, setError] = useState<FeedbackReply>({});
  const max = settings.max_message_chars;

  if (!settings.enabled) return null;

  const send = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!verdict || state === "sending") return;
    setState("sending");
    let reply: FeedbackReply;
    try {
      const response = await fetch("/api/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ trace_id: traceId, verdict, ...(note.trim() ? { message: note.trim() } : {}) }),
      });
      reply = (await response.json()) as FeedbackReply;
    } catch {
      reply = { error: "unavailable" };
    }
    setError(reply);
    setState(reply.ok ? "sent" : "failed");
  };

  if (state === "sent") {
    return (
      <p role="status" className="mt-5 border-t border-border pt-4 text-sm" data-testid="feedback" data-state="sent">
        {t("try.feedback.sent")}
      </p>
    );
  }

  const code = error.error ?? "unavailable";
  const wait = Math.max(1, Math.ceil((error.retry_after ?? 60) / 60));
  const finished = code === "unknown" || code === "off";

  return (
    <form onSubmit={send} className="mt-5 flex flex-col gap-3 border-t border-border pt-4" data-testid="feedback" data-state={state}>
      <fieldset className="flex flex-col gap-2" disabled={state === "sending"}>
        <legend className="mb-2 text-sm font-semibold">{t("try.feedback.question")}</legend>
        <div className="flex flex-wrap gap-2">
          {(["right", "wrong"] as const).map((option) => (
            <Button
              key={option}
              type="button"
              variant="outline"
              aria-pressed={verdict === option}
              data-verdict={option}
              onClick={() => setVerdict(option)}
              className={cn("max-sm:flex-1", verdict === option && "bg-foreground text-background hover:bg-foreground")}
            >
              <Mark verdict={option} />
              {t(`try.feedback.${option}`)}
            </Button>
          ))}
        </div>
      </fieldset>

      {verdict && (
        <div className="flex flex-col gap-2">
          <Label htmlFor={`${ids}-note`} className="text-sm">
            {t("try.feedback.note")}
          </Label>
          <textarea
            id={`${ids}-note`}
            value={note}
            maxLength={max}
            rows={2}
            onChange={(event) => setNote(event.target.value)}
            placeholder={t("try.feedback.notePlaceholder")}
            aria-describedby={`${ids}-count ${ids}-privacy`}
            disabled={state === "sending"}
            className="w-full min-w-0 resize-y rounded-lg border border-input bg-background px-4 py-3 text-base outline-none placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/50 disabled:opacity-50"
          />
          <div className="flex flex-wrap justify-between gap-x-4 gap-y-1 text-xs text-muted-foreground">
            <span id={`${ids}-privacy`}>{t("try.feedback.privacy")}</span>
            <span id={`${ids}-count`} className="font-mono tabular-nums">
              {t("try.feedback.count", { used: note.length, max })}
            </span>
          </div>
          <Button type="submit" disabled={state === "sending" || (state === "failed" && finished)} className="self-start max-sm:w-full">
            {state === "sending" ? t("try.feedback.sending") : t("try.feedback.send")}
          </Button>
        </div>
      )}

      <p role="status" className={cn("text-sm", state !== "failed" && "sr-only")} data-testid="feedback-error" data-error={state === "failed" ? code : undefined}>
        {state === "failed" ? t(`try.feedback.errors.${code}`, { wait, max }) : state === "sending" ? t("try.feedback.sending") : ""}
      </p>
    </form>
  );
}

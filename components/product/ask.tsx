"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import Link from "next/link";
import limits from "@/agent/config/limits.json";
import { demo } from "@/lib/config";
import type { Reply } from "@/lib/answer";
import { useT } from "@/components/kit/providers";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { AnswerCard } from "@/components/product/answer-card";
import { Happened, TraceId } from "@/components/product/happened";
import { Recorded } from "@/components/product/recorded";

type Turn = { id: number; question: string; reply?: Reply };

/** One turn: the question, then the agent's words, the card from JAKIM's row, and how the run went. */
function TurnView({ turn, latest }: { turn: Turn; latest: boolean }) {
  const { t } = useT();
  const reply = turn.reply;
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (latest && reply) heading.current?.focus();
  }, [latest, reply]);
  const { requests, window_minutes } = limits.rate_limit;
  const wait = Math.max(1, Math.ceil((reply?.retry_after ?? 60) / 60));
  const asksBack = !!reply && !reply.error && !reply.card && !!reply.answer;

  return (
    <li className="flex flex-col gap-4" data-testid="turn" data-state={reply ? (reply.error ? "error" : asksBack ? "clarify" : "answer") : "pending"}>
      <div className="max-w-prose self-end rounded-xl bg-secondary px-4 py-3">
        <p className="sr-only">{t("try.you")}</p>
        <p className="text-lg">{turn.question}</p>
      </div>

      {!reply && (
        <div role="status" className="flex flex-col gap-2">
          <p className="text-sm text-muted-foreground">{t("try.asking")}</p>
          <div className="h-1 w-24 animate-pulse rounded-sm bg-foreground" aria-hidden="true" />
        </div>
      )}

      {reply && (
        <div className="flex flex-col gap-4">
          <h2 ref={heading} tabIndex={-1} className="sr-only">
            {t("try.agent")}
          </h2>
          {reply.answer && (
            <p className="max-w-prose text-lg" data-testid="answer">
              {reply.answer}
            </p>
          )}
          {asksBack && <p className="max-w-prose text-sm text-muted-foreground">{t("try.clarify")}</p>}
          {reply.error && (
            <p className="max-w-prose rounded-lg border border-foreground px-4 py-3" data-testid="error" data-error={reply.error}>
              {t(`try.errors.${reply.error}`, { max: reply.error === "rate" ? requests : limits.max_question_chars, minutes: window_minutes, wait })}
              {(reply.error === "budget" || reply.error === "unavailable") && (
                <>
                  {" "}
                  <Link href="/stage" prefetch={false} className="font-semibold underline underline-offset-4">
                    {t("try.stage")}
                  </Link>
                </>
              )}
            </p>
          )}
          {reply.card && <AnswerCard card={reply.card} answer={reply.answer} traceId={reply.trace_id} />}
          {reply.trace_id && <TraceId id={reply.trace_id} />}
          {reply.happened && <Happened record={reply.happened} open={latest} />}
          {reply.recorded && <Recorded record={reply.recorded} />}
        </div>
      )}
    </li>
  );
}

/** The live agent: a conversation kept by id, so a follow-up such as "and tomorrow?" uses the zone already found. */
export function Ask() {
  const { t, locale } = useT();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [ready, setReady] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const conversation = useRef<string | undefined>(undefined);
  const busy = turns.some((turn) => !turn.reply);

  const ask = async (question: string) => {
    const trimmed = question.trim();
    if (!trimmed || busy) return;
    const id = Date.now();
    setTurns((all) => [...all, { id, question: trimmed }]);
    if (input.current) input.current.value = "";
    let reply: Reply;
    try {
      const response = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: trimmed, conversation_id: conversation.current, lang: locale }),
      });
      reply = (await response.json()) as Reply;
    } catch {
      reply = { error: "unavailable" };
    }
    if (reply.conversation_id && !reply.error) conversation.current = reply.conversation_id;
    setTurns((all) => all.map((turn) => (turn.id === id ? { ...turn, reply } : turn)));
  };

  // Before the script loads, the form is a plain GET to /try?question=…; once loaded, that question is asked here.
  useEffect(() => {
    const asked = new URLSearchParams(window.location.search).get("question");
    if (asked) {
      window.history.replaceState(null, "", window.location.pathname);
      void ask(asked);
    }
    setReady(true);
  }, []);

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void ask(String(new FormData(event.currentTarget).get("question") ?? ""));
  };
  const restart = () => {
    conversation.current = undefined;
    setTurns([]);
  };

  return (
    <div className="flex max-w-thread flex-col gap-8">
      {turns.length > 0 && (
        <ol className="flex flex-col gap-10" aria-live="polite">
          {turns.map((turn, i) => (
            <TurnView key={turn.id} turn={turn} latest={i === turns.length - 1} />
          ))}
        </ol>
      )}

      <form method="get" action="/try" onSubmit={submit} className="flex flex-col gap-2" data-testid="ask-form" data-ready={ready || undefined}>
        <Label htmlFor="question" className="text-base font-semibold">
          {t("try.label")}
        </Label>
        <div className="flex gap-2 max-sm:flex-col">
          <Input
            id="question"
            name="question"
            ref={input}
            maxLength={limits.max_question_chars}
            placeholder={t("try.placeholder")}
            autoComplete="off"
            enterKeyHint="send"
            className="h-13 text-lg"
          />
          <Button type="submit" size="lg" disabled={busy} className="max-sm:w-full">
            {t("try.ask")}
          </Button>
        </div>
      </form>

      {turns.length === 0 ? (
        <section>
          <h2 className="text-base font-semibold">{t("try.examples")}</h2>
          <ul className="mt-3 flex flex-wrap gap-2">
            {demo.examples.map((example) => (
              <li key={example.id} lang={example.lang} className="max-w-full">
                <Button
                  variant="outline"
                  className="h-auto min-h-touch max-w-full rounded-full py-2 text-left whitespace-normal"
                  onClick={() => void ask(t(`examples.${example.id}`))}
                >
                  {t(`examples.${example.id}`)}
                </Button>
              </li>
            ))}
          </ul>
        </section>
      ) : (
        <Button variant="outline" className="self-start" onClick={restart} disabled={busy}>
          {t("try.newConversation")}
        </Button>
      )}
    </div>
  );
}

"use client";

import { cn } from "cn";
import jakim from "@/agent/config/jakim.json";
import web from "@/data/try.json";
import { focusPrayer, type Card } from "@/lib/answer";
import { useT } from "@/components/kit/providers";
import { Feedback } from "@/components/product/feedback";

const prayers = jakim.prayers as Record<string, { ms: string; en: string }>;

/**
 * One answer, as JAKIM's row for the zone the agent used: the asked time as a big clock, the zone, both calendars and
 * the whole day as a strip. The model's words sit above it; the numbers here never come from the model.
 */
export function AnswerCard({ card, answer, traceId }: { card: Card; answer?: string | null; traceId?: string }) {
  const { t, locale } = useT();
  const focus = focusPrayer(answer, card.times);
  const name = (key: string) => prayers[key]?.[locale] ?? key;
  const date = new Intl.DateTimeFormat(locale === "ms" ? "ms-MY" : "en-MY", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(`${card.date}T00:00:00Z`));

  return (
    <article className="rounded-xl border border-foreground p-4 sm:p-6" data-testid="answer-card" data-zone={card.zone}>
      {focus && (
        <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-1">
          <p className="text-xl font-semibold">{name(focus)}</p>
          <p className="font-mono text-7xl leading-none font-bold tabular-nums tracking-display" data-testid="clock">
            {card.times[focus]}
          </p>
        </div>
      )}
      <p className={cn("font-mono text-sm", focus && "mt-4")} data-testid="zone">
        {t("try.zone", { zone: card.zone, zoneName: card.zone_name })}
      </p>
      <p className="mt-1 text-sm text-muted-foreground">{t("try.dates", { date, hijri: card.hijri })}</p>

      <h3 className="sr-only">{t("try.allTimes")}</h3>
      <dl className="mt-4 grid grid-cols-4 gap-px overflow-hidden rounded-lg border border-border bg-border sm:grid-cols-7">
        {Object.entries(card.times).map(([key, time]) => (
          <div
            key={key}
            data-prayer={key}
            data-focus={key === focus || undefined}
            className={cn("flex min-w-0 flex-col px-2 py-2 max-sm:last:col-span-2", key === focus ? "bg-foreground text-background" : "bg-background")}
          >
            <dt className="truncate text-xs">{name(key)}</dt>
            <dd className="font-mono text-base font-semibold tabular-nums">{time}</dd>
          </div>
        ))}
      </dl>

      <a
        href={web.sourceUrl}
        target="_blank"
        rel="noreferrer"
        className="mt-3 inline-flex min-h-touch items-center text-sm underline underline-offset-4"
      >
        {t("try.source")}
      </a>
      {traceId && <Feedback traceId={traceId} />}
    </article>
  );
}

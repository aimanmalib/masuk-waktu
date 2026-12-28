"use client";

import jakim from "@/agent/config/jakim.json";
import type { Recorded as Recording } from "@/lib/recorded";
import { useT } from "@/components/kit/providers";
import { Steps, TraceId } from "@/components/product/happened";

const prayers = jakim.prayers as Record<string, { ms: string; en: string }>;

/**
 * An earlier answer of the live agent, shown when its free allowance is used up. It opens with the day it was recorded and
 * the question it belongs to, and its dashed frame and smaller clock keep it apart from a live answer card.
 */
export function Recorded({ record }: { record: Recording }) {
  const { t, locale } = useT();
  const day = (iso: string, timeZone: string) =>
    new Intl.DateTimeFormat(locale === "ms" ? "ms-MY" : "en-MY", { day: "numeric", month: "long", year: "numeric", timeZone }).format(
      new Date(iso),
    );

  return (
    <article className="flex flex-col gap-4 rounded-xl border border-dashed border-foreground p-4 sm:p-6" data-testid="recorded" data-case={record.case}>
      <h3 className="max-w-prose font-semibold" data-testid="recorded-label">
        {t("try.recorded.label", { date: day(record.askedAt, jakim.timezone), version: record.version.replace(/^v/, "") })}
      </h3>
      <div lang={record.lang} className="flex max-w-prose flex-col gap-1">
        <p className="text-sm text-muted-foreground" data-testid="recorded-question">
          <span lang={locale}>{t("try.recorded.question")}</span> {record.question}
        </p>
        <p className="text-lg" data-testid="recorded-answer">
          {record.answer}
        </p>
      </div>
      <div>
        <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
          <p className="font-semibold">{t("try.recorded.jakim", { prayer: prayers[record.prayer]?.[locale] ?? record.prayer, date: day(record.date, "UTC") })}</p>
          <p className="font-mono text-3xl leading-none font-bold tabular-nums" data-testid="recorded-time">
            {record.time}
          </p>
        </div>
        <p className="mt-2 font-mono text-sm">{t("try.zone", { zone: record.zone, zoneName: record.zoneName })}</p>
      </div>
      <div className="border-t border-border pt-4">
        <h4 className="text-sm font-semibold">{t("try.recorded.steps")}</h4>
        <Steps steps={record.steps.map(({ bytes, ...step }) => ({ kind: "tool", ...step, payload_bytes: bytes, error: null }))} />
      </div>
      <TraceId id={record.traceId} label={t("try.recorded.trace")} />
    </article>
  );
}

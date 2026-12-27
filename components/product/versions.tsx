import Link from "next/link";
import { isPending, stage } from "@/lib/stage";
import { getT } from "@/lib/i18n-server";

// Home: what each version did on the whole golden set, drawn like a span on the rail (one track per version, the
// right answers in ink, the wrong ones in the accent), from the same pooled rows /stage and MEASUREMENTS print.
export async function HomeVersions({ className }: { className: string }) {
  const { t, locale } = await getT();
  const n = (v: number, digits = 0) =>
    v.toLocaleString(locale === "ms" ? "ms-MY" : "en-GB", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  const rows = stage.table.filter((row) => !isPending(row));
  if (rows.length === 0) return null;
  const { v2, v3 } = stage.noAnswer;
  return (
    <section className={className} aria-labelledby="versions-title" data-testid="home-versions">
      <h2 id="versions-title" className="text-3xl font-bold tracking-display">{t("home.versions")}</h2>
      <p className="mt-3 max-w-prose text-lg text-muted-foreground">{t("home.versionsLead")}</p>
      <ol className="mt-8 grid gap-8">
        {rows.map((row) => (
          <li key={row.version} className="grid gap-x-10 gap-y-3 border-t border-foreground pt-5 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.6fr)]">
            <div className="min-w-0">
              <h3 className="text-xl font-semibold">{t(`stage.${row.version}`)}</h3>
              <p className="mt-1 text-sm text-muted-foreground">{t(`stage.${row.version}Lead`)}</p>
            </div>
            <div className="min-w-0">
              <p className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
                <span className="font-mono text-3xl font-semibold tabular-nums">{n(row.accuracy, 1)} %</span>
                <span className="text-sm">{t("home.versionsRight", { right: n(row.right), answers: n(row.answers) })}</span>
              </p>
              <div className="mt-3 flex h-3 w-full overflow-hidden bg-primary" role="presentation">
                <div className="h-full bg-foreground" style={{ width: `${row.accuracy}%` }} />
              </div>
              <p className="mt-2 font-mono text-sm text-muted-foreground tabular-nums">
                {t("home.versionsCost", { neurons: n(row.neurons_per_answer, 1), p95: n(row.p95_s, 1) })}
              </p>
            </div>
          </li>
        ))}
      </ol>
      {v2?.asked > 0 && v3?.asked === v2.asked && (
        <p className="mt-8 max-w-prose" data-testid="no-answer">
          {t("home.versionsNoAnswer", { asked: n(v2.asked), v2: n(v2.gaveTime), v3: n(v3.gaveTime), errors: n(v3.errors) })}
        </p>
      )}
      <p className="mt-8">
        <Link href="/stage" prefetch={false} className="inline-flex min-h-touch items-center font-semibold underline underline-offset-4">
          {t("home.versionsStage")}
        </Link>
      </p>
    </section>
  );
}

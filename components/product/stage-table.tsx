"use client";

import { isPending, stage } from "@/lib/stage";
import { useT } from "@/components/kit/providers";

/** Every version on the whole golden set, from the same numbers docs/MEASUREMENTS.md prints. */
export function StageTable() {
  const { t, locale } = useT();
  const n = (v: number, digits = 0) =>
    v.toLocaleString(locale === "ms" ? "ms-MY" : "en-GB", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  const cols = ["version", "model", "right", "tokens", "neurons", "usd", "p95"] as const;
  return (
    <section className="mt-section" aria-labelledby="stage-table-title">
      <h2 id="stage-table-title" className="text-3xl font-bold tracking-display">{t("stage.table.title")}</h2>
      <p className="mt-2 max-w-prose text-muted-foreground">{t("stage.table.lead")}</p>
      <div className="mt-6 overflow-x-auto">
        <table className="w-full min-w-0 text-left text-sm" data-testid="stage-table">
          <thead>
            <tr className="border-b border-foreground">
              {cols.map((col) => (
                <th key={col} scope="col" className="py-3 pr-4 align-bottom font-semibold">{t(`stage.table.${col}`)}</th>
              ))}
            </tr>
          </thead>
          <tbody className="font-mono tabular-nums">
            {stage.table.map((row) => (
              <tr key={row.version} data-version={row.version} className="border-b border-border">
                <th scope="row" className="py-3 pr-4 font-sans font-semibold">{t(`stage.${row.version}`)}</th>
                <td className="py-3 pr-4">{row.alias}</td>
                {isPending(row) ? (
                  <td colSpan={5} className="py-3 pr-4 font-sans text-muted-foreground">{t("stage.table.pending")}</td>
                ) : (
                  <>
                    <td className="py-3 pr-4">{t("stage.table.rightValue", { right: row.right, answers: row.answers, pct: n(row.accuracy, 1) })}</td>
                    <td className="py-3 pr-4">{n(row.median_tokens)}</td>
                    <td className="py-3 pr-4">{n(row.neurons_per_answer, 1)}</td>
                    <td className="py-3 pr-4">${n(row.usd_per_1000, 2)}</td>
                    <td className="py-3 pr-4">{n(row.p95_s, 1)}</td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

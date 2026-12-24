import type { Metadata } from "next";
import { getT } from "@/lib/i18n-server";
import { Logo, Mark } from "@/components/kit/logo";
import { Stamp } from "@/components/kit/stamp";
import { demo, earlyBy } from "@/lib/config";

export const metadata: Metadata = { robots: { index: false } };

// Source of the share card, the write-up cover and the home-screen icon. `npm run og` screenshots the boxes into
// public/og.png (1200×630), public/post/cover.png (1000×420) and app/apple-icon.png (180×180), so all follow the tokens and the copy.
export default async function ShareCardPage() {
  const { t } = await getT();
  const { answer, truth, place } = demo.probe;
  const headline = <p className="max-w-240 text-7xl font-bold tracking-display">{t("hero.title")}</p>;
  // The proof under the headline: the two times of the recorded run, with the minutes between them stamped in the middle.
  const times = (
    <div className="flex items-end justify-between">
      <div>
        <p className="text-xl font-semibold">{t("probe.agentSaid")}</p>
        <p className="font-mono text-3xl font-bold tabular-nums">{answer.time}</p>
      </div>
      <Stamp className="mb-2 text-3xl">{t("probe.early", { minutes: earlyBy })}</Stamp>
      <div className="text-right">
        <p className="text-xl font-semibold">{t("probe.truth", { place, zone: truth.zone })}</p>
        <p className="font-mono text-3xl font-bold tabular-nums">{truth.time}</p>
      </div>
    </div>
  );
  return (
    <main className="flex flex-col items-start gap-8 p-8">
      <div data-og="card" className="flex aspect-[1200/630] w-300 flex-col justify-between border-b-8 border-primary bg-background p-16">
        <Logo className="text-3xl" />
        {headline}
        {times}
      </div>
      <div data-og="cover" className="flex h-105 w-250 flex-col justify-between border-b-8 border-primary bg-background px-10 py-7">
        <Logo className="text-3xl" />
        {headline}
        {times}
      </div>
      <div data-og="icon" className="grid size-45 place-items-center bg-background">
        <Mark className="size-32" />
      </div>
    </main>
  );
}

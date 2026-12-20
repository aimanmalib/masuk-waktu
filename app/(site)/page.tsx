import Link from "next/link";
import { config, demo, earlyBy } from "@/lib/config";
import { stage } from "@/lib/stage";
import { getT } from "@/lib/i18n-server";
import { Button } from "@/components/ui/button";
import { HeroCard, HeroPhone, HeroRail, HeroRun } from "@/components/product/probe";
import { HomeVersions } from "@/components/product/versions";

const section = "mx-auto max-w-content px-5 sm:px-8";
// A long translation wraps inside the button instead of pushing the page wider than a small phone.
const cta = "h-auto min-h-13 max-w-full py-2 text-center whitespace-normal max-sm:w-full";
// The four steps of the fixed agent, in the order they run. A real sequence, so an ordered list.
const HOW = ["find", "fetch", "answer", "check"] as const;

// First screen, in the order a stranger reads it: the problem in one sentence, what this is, the recorded run itself
// (in a drawn phone on a laptop, as its card on a phone), the one thing to click, then how it works in one sentence.
export default async function Home() {
  const { t } = await getT();
  // "partial" is only true while a version on the stage still has no measurements.
  const partial = stage.table.some((row) => row.pending);
  const limits = demo.limits.filter((id) => id !== "partial" || partial);

  return (
    <>
      <HeroRun>
        <section className={`${section} pt-4 lg:pt-6`}>
          <div className="grid items-center gap-12 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,0.7fr)]">
            <div className="min-w-0">
              <h1 className="text-7xl font-bold tracking-display">{t("hero.title")}</h1>
              <p className="mt-6 max-w-prose text-lg text-muted-foreground max-lg:hidden">{t("hero.lead", { minutes: earlyBy })}</p>
              <div className="mt-5 lg:hidden">
                <HeroCard />
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2.5 lg:mt-8">
                <Button asChild size="lg" className={cta}>
                  <Link href="/try" prefetch={false}>{t("hero.primary")}</Link>
                </Button>
                <Button asChild size="lg" variant="outline" className={cta}>
                  <Link href="/stage" prefetch={false}>{t("hero.secondary")}</Link>
                </Button>
              </div>
              <div className="mt-8 max-w-prose border-l-2 border-primary pl-4">
                <p>{t("hero.how")}</p>
                <p className="mt-2 text-sm text-muted-foreground">{t("hero.proofTry")}</p>
              </div>
            </div>
            <HeroPhone />
          </div>
          <div className="mt-10 border-t border-foreground pt-6 lg:mt-6">
            <HeroRail />
          </div>
        </section>
      </HeroRun>

      <section className={`${section} mt-section`} aria-labelledby="examples-title">
        <h2 id="examples-title" className="text-3xl font-bold tracking-display">{t("home.examples")}</h2>
        <p className="mt-3 text-lg text-muted-foreground">{t("home.examplesLead")}</p>
        <ul className="mt-6 flex flex-wrap gap-2" data-testid="home-examples">
          {demo.examples.map((example) => (
            <li key={example.id} lang={example.lang} className="max-w-full">
              <Button asChild variant="outline" className="h-auto min-h-touch max-w-full rounded-full py-2 text-left whitespace-normal">
                <Link href={`/try?question=${encodeURIComponent(t(`examples.${example.id}`))}`} prefetch={false}>
                  {t(`examples.${example.id}`)}
                </Link>
              </Button>
            </li>
          ))}
        </ul>
      </section>

      <HomeVersions className={`${section} mt-section`} />

      <section id="about" className={`${section} mt-section pt-section`} aria-labelledby="about-title">
        <h2 id="about-title" className="text-3xl font-bold tracking-display">{t("about.title")}</h2>
        <h3 className="mt-10 text-xl font-semibold">{t("how.title")}</h3>
        <p className="mt-2 text-lg text-muted-foreground">{t("how.lead")}</p>
        <ol className="mt-6 grid gap-x-10 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
          {HOW.map((id) => (
            <li key={id} className="border-t border-foreground pt-4">
              <h4 className="font-semibold">{t(`how.${id}`)}</h4>
              <p className="mt-1 text-sm text-muted-foreground">{t(`how.${id}Body`)}</p>
            </li>
          ))}
        </ol>
        <div className="mt-section grid gap-x-16 gap-y-10 lg:grid-cols-2">
          <div>
            <h3 className="text-xl font-semibold">{t("about.limitsTitle")}</h3>
            <ul className="mt-4 grid max-w-prose list-disc gap-3 pl-5" data-testid="limits">
              {limits.map((id) => (
                <li key={id}>{t(`about.limits.${id}`)}</li>
              ))}
            </ul>
          </div>
          <div className="grid max-w-prose content-start gap-4">
            <p data-testid="llama">{t("about.llama")}</p>
            <p>{t("about.privacy")}</p>
            <p>{t("about.disclaimer")}</p>
            <p className="text-muted-foreground">{t("about.data")}</p>
            <p>
              <a href={config.repo} className="inline-flex min-h-touch items-center font-semibold underline underline-offset-4">
                {t("home.source")}
              </a>
            </p>
          </div>
        </div>
      </section>
    </>
  );
}

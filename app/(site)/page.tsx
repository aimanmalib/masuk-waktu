import Link from "next/link";
import { earlyBy } from "@/lib/config";
import { getT } from "@/lib/i18n-server";
import { BuildStatus } from "@/components/kit/build-status";
import { Button } from "@/components/ui/button";
import { HeroCard, HeroPhone, HeroRail, HeroRun } from "@/components/product/probe";

const section = "mx-auto max-w-content px-5 sm:px-8";
// A long translation wraps inside the button instead of pushing the page wider than a small phone.
const cta = "h-auto min-h-13 max-w-full py-2 text-center whitespace-normal max-sm:w-full";
// The four steps of the fixed agent, in the order they run. A real sequence, so an ordered list.
const HOW = ["find", "fetch", "answer", "check"] as const;

// First screen, in the order a stranger reads it: the problem in one sentence, what this is, the recorded run itself
// (in a drawn phone on a laptop, as its card on a phone), the one thing to click, then how it works in one sentence.
export default async function Home() {
  const { t } = await getT();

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

      <section className={`${section} mt-section pt-section`}>
        <h2 className="text-3xl font-bold tracking-display">{t("how.title")}</h2>
        <p className="mt-3 text-lg text-muted-foreground">{t("how.lead")}</p>
        <ol className="mt-10 grid gap-x-10 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
          {HOW.map((id) => (
            <li key={id} className="border-t border-foreground pt-4">
              <h3 className="font-semibold">{t(`how.${id}`)}</h3>
              <p className="mt-1 text-sm text-muted-foreground">{t(`how.${id}Body`)}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className={`${section} mt-section pt-section`}>
        <h2 className="text-3xl font-bold tracking-display">{t("about.title")}</h2>
        <div className="mt-6 grid max-w-prose gap-4 text-lg">
          <p>{t("about.privacy")}</p>
          <p>{t("about.disclaimer")}</p>
          <p className="text-muted-foreground">{t("about.data")}</p>
        </div>
      </section>

      <section className={`${section} mt-section pt-section`}>
        <h2 className="text-3xl font-bold tracking-display">{t("build.title")}</h2>
        <p className="mt-3 mb-8 text-lg text-muted-foreground">{t("build.lead")}</p>
        <BuildStatus />
      </section>
    </>
  );
}

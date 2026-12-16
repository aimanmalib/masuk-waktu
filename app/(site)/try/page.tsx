import Link from "next/link";
import { demo } from "@/lib/config";
import { getT } from "@/lib/i18n-server";
import { Button } from "@/components/ui/button";

// The live agent arrives here with the agent itself. Until then the page says so plainly and lists the questions it will take.
export default async function TryPage() {
  const { t } = await getT();
  return (
    <div className="mx-auto max-w-content px-5 pt-8 sm:px-8 lg:pt-14">
      <h1 className="text-3xl font-bold tracking-display">{t("try.title")}</h1>
      <p className="mt-3 max-w-prose text-lg text-muted-foreground">{t("try.lead")}</p>

      <section className="mt-10 max-w-form border-t-2 border-foreground pt-4" data-testid="try-closed">
        <h2 className="text-xl font-semibold">{t("try.closed")}</h2>
        <p className="mt-1 text-muted-foreground">{t("try.closedLead")}</p>
        <Button asChild size="lg" className="mt-6 h-auto min-h-13 max-w-full py-2 whitespace-normal max-sm:w-full">
          <Link href="/stage" prefetch={false}>{t("try.stage")}</Link>
        </Button>
      </section>

      <section className="mt-section max-w-form">
        <h2 className="text-xl font-semibold">{t("examples.title")}</h2>
        <ul className="mt-4 flex flex-col">
          {demo.examples.map((q) => (
            <li key={q.id} lang={q.lang} className="border-b py-3 text-lg">
              {t(`examples.${q.id}`)}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

import Link from "next/link";
import { getT } from "@/lib/i18n-server";
import { Ask } from "@/components/product/ask";

// The live agent (version 3). The browser calls /api/ask, which forwards to the agent inside the Docker network.
export default async function TryPage() {
  const { t } = await getT();
  return (
    <div className="mx-auto max-w-content px-5 pt-8 sm:px-8 lg:pt-14">
      <h1 className="text-3xl font-bold tracking-display">{t("try.title")}</h1>
      <p className="mt-3 max-w-prose text-lg text-muted-foreground">{t("try.lead")}</p>
      <div className="mt-10">
        <Ask />
      </div>
      <p className="mt-section">
        <Link
          href="/stage"
          prefetch={false}
          data-testid="try-stage"
          className="inline-flex min-h-touch items-center font-semibold underline underline-offset-4"
        >
          {t("try.stage")}
        </Link>
      </p>
    </div>
  );
}

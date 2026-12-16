import { getT } from "@/lib/i18n-server";
import { Stage } from "@/components/product/stage";

export default async function StagePage() {
  const { t } = await getT();
  return (
    <div className="mx-auto max-w-content px-5 pt-8 sm:px-8 lg:pt-10">
      <h1 className="text-3xl font-bold tracking-display">{t("stage.title")}</h1>
      <p className="mt-3 max-w-prose text-lg text-muted-foreground">{t("stage.lead")}</p>
      <p className="mt-4 max-w-prose border-l-2 border-primary pl-4 font-semibold" data-testid="stage-label">
        {t("stage.label")}
      </p>
      <div className="mt-8">
        <Stage />
      </div>
    </div>
  );
}

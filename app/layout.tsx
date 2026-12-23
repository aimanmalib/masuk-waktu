import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import { config, siteUrl } from "@/lib/config";
import { getT } from "@/lib/i18n-server";
import { getTheme } from "@/lib/theme-server";
import { Providers } from "@/components/kit/providers";
import { Toaster } from "@/components/ui/sonner";

export async function generateMetadata(): Promise<Metadata> {
  const { t } = await getT();
  return {
    metadataBase: new URL(siteUrl),
    title: t("meta.title"),
    description: t("meta.description"),
    applicationName: config.name,
    alternates: { canonical: "/" },
    openGraph: {
      type: "website",
      siteName: config.name,
      title: t("meta.title"),
      description: t("meta.description"),
      url: "/",
      images: [{ url: "/og.png", width: 1200, height: 630, alt: t("hero.title") }],
    },
    twitter: { card: "summary_large_image", title: t("meta.title"), description: t("meta.description"), images: ["/og.png"] },
  };
}

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default async function RootLayout({ children }: { children: ReactNode }) {
  const { locale, messages } = await getT();
  // The choice is read here, so the first paint is already in the right theme and no inline script is needed.
  return (
    <html lang={locale} data-theme={await getTheme()}>
      <head>
        <link rel="preload" href="/fonts/figtree-latin.woff2" as="font" type="font/woff2" crossOrigin="" />
      </head>
      <body>
        <Providers locale={locale} messages={messages}>
          {children}
          <Toaster />
        </Providers>
      </body>
    </html>
  );
}

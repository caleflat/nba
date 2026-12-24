import type { Metadata, Viewport } from "next";
import "./globals.css";
import { AppProvider } from "@/components/AppProvider";
import { AppShell } from "@/components/AppShell";

// Ensure Amplify Gen 3 routes RSC requests (`RSC: 1`) through the Next.js server
// instead of serving static .html files with text/html (which forces full page reloads).
export const dynamic = "force-dynamic";

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#111317" },
    { media: "(prefers-color-scheme: dark)", color: "#08090c" },
  ],
};

export const metadata: Metadata = {
  title: "FiveOnFive — NBA Live Scores, Standings, Stats & Shot Charts",
  description:
    "Live NBA scoreboard, official conference standings, full box scores, player profiles, interactive shot charts, and 5-man lineups.",
  applicationName: "FiveOnFive",
  appleWebApp: {
    capable: true,
    statusBarStyle: "black-translucent",
    title: "FiveOnFive",
  },
  icons: {
    icon: [
      { url: "/icons/icon.svg", type: "image/svg+xml" },
      { url: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { url: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
    ],
    apple: [{ url: "/icons/apple-touch-icon.png", sizes: "180x180", type: "image/png" }],
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body>
        <AppProvider>
          <AppShell>{children}</AppShell>
        </AppProvider>
      </body>
    </html>
  );
}

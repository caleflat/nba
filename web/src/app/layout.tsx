import type { Metadata } from "next";
import "./globals.css";
import { AppProvider } from "@/components/AppProvider";
import { AppShell } from "@/components/AppShell";

// Ensure Amplify Gen 3 routes RSC requests (`RSC: 1`) through the Next.js server
// instead of serving static .html files with text/html (which forces full page reloads).
export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "FiveOnFive — NBA Live Scores, Standings, Stats & Shot Charts",
  description:
    "Live NBA scoreboard, official conference standings, full box scores, player profiles, interactive shot charts, and 5-man lineups.",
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

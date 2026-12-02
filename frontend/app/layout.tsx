import type { Metadata } from "next";
import type { ReactNode } from "react";

import TickerTape from "@/components/TickerTape";
import "./globals.css";

export const metadata: Metadata = {
  title: "Financial Market Terminal",
  description: "Institutional-style equity research dashboard",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        {/* Self-contained (fetches its own data, owns its own localStorage-backed symbol list),
            so it doesn't need any props threaded down from page.tsx - placed here in the root
            layout so it's a persistent bar across the whole terminal, not just this one page. */}
        <TickerTape />
        {children}
      </body>
    </html>
  );
}

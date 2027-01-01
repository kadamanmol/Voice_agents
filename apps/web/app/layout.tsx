import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = { title: "Voice agents", description: "Find what makes a voice agent sound robotic" };

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="top">
          <nav>
            <Link href="/">Recordings</Link>
            <Link href="/agents">Agents</Link>
          </nav>
        </header>
        <main>{children}</main>
      </body>
    </html>
  );
}

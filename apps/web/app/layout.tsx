import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = { title: "Call report", description: "Find what makes a voice agent sound robotic" };

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="top"><Link href="/">Call report</Link></header>
        <main>{children}</main>
      </body>
    </html>
  );
}

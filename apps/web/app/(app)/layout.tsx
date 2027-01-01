"use client";
import Link from "next/link";
import type { ReactNode } from "react";
import { MeProvider, type Me } from "@/lib/me";
import { usePolled } from "@/lib/use-polled";
import { Start } from "./start";

const never = () => false;

/** Every page inside needs a signed-in person who has picked a business. */
export default function AppLayout({ children }: { children: ReactNode }) {
  const { data: me, error, reload } = usePolled<Me>("/api/me", never);
  if (!me) return <main><p className={error ? "error" : "note"}>{error ?? "Loading…"}</p></main>;
  const business = me.businesses.find((b) => b.id === me.business);
  return (
    <MeProvider value={{ me, reload }}>
      <header className="top">
        <nav>
          {me.business && <><Link href="/">Recordings</Link><Link href="/agents">Agents</Link><Link href="/requests">Requests</Link></>}
          {me.business && !me.local && <Link href="/account">{business?.name ?? "Account"}</Link>}
        </nav>
      </header>
      {/* A new key clears every page when the person changes business. */}
      <main key={me.business}>{me.business ? children : <Start />}</main>
    </MeProvider>
  );
}

"use client";
import { createContext, useContext } from "react";

export type Role = "owner" | "member";
export type Me = {
  name: string;
  email: string;
  local: boolean;
  business: string | null;
  owner: boolean;
  businesses: { id: string; name: string; role: Role }[];
  invitations: { id: string; business: string; role: Role }[];
  connected: boolean;
};

const Current = createContext<{ me: Me; reload: () => Promise<void> } | null>(null);
export const MeProvider = Current.Provider;

export function useMe() {
  const found = useContext(Current);
  if (!found) throw new Error("useMe needs a signed-in page");
  return found;
}

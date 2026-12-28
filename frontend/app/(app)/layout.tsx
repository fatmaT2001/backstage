import type { ReactNode } from "react";
import { AppShell } from "../app-shell";
import { QueryProvider } from "../query-provider";

export default function SignedInLayout({ children }: { children: ReactNode }) {
  return <QueryProvider><AppShell>{children}</AppShell></QueryProvider>;
}

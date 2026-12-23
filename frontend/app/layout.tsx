import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import { ToastProvider } from "./toast";

export const metadata: Metadata = {
  title: "Backstage: practice the conversations that matter",
  description: "Practice interviews, negotiations and difficult conversations out loud with AI.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body><ToastProvider>{children}</ToastProvider></body>
    </html>
  );
}

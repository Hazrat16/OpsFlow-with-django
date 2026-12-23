import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: { default: "OpsFlow", template: "%s · OpsFlow" },
  description: "Incident management and on-call",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

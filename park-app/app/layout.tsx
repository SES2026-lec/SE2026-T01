import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "公園の危険情報",
  description: "八王子市周辺の公園で見つけた危険を地図上で共有します",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="ja"
      className="h-full antialiased"
    >
      <body className="h-full overflow-hidden">{children}</body>
    </html>
  );
}

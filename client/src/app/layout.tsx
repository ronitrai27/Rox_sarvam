/** The frame around every page: font, page title and the logo splash shown on first load. */
import type { Metadata, Viewport } from "next";
import { Figtree } from "next/font/google";
import { Loader } from "@/modules/brand/Loader";
import "./globals.css";

const figtree = Figtree({ variable: "--font-figtree", subsets: ["latin"] });

export const metadata: Metadata = {
  metadataBase: new URL(process.env.BETTER_AUTH_URL ?? "http://localhost:3000"),
  title: "ROX",
  description:
    "An always-on personal agent that does your work for you, so you stop procrastinating.",
};

export const viewport: Viewport = {
  themeColor: "#fcfbfa",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${figtree.variable} antialiased`}>
      <body className="min-h-dvh font-sans">
        {children}
        <Loader className="splash" />
      </body>
    </html>
  );
}

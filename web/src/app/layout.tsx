import type { Metadata, Viewport } from "next";
import { IBM_Plex_Sans, JetBrains_Mono, Newsreader } from "next/font/google";
import { Suspense } from "react";
import { AuthProvider } from "@/components/auth";
import { BottomTabs, TopNav } from "@/components/shell";
import "./globals.css";

const newsreader = Newsreader({ variable: "--font-newsreader", subsets: ["latin"] });
const plex = IBM_Plex_Sans({
  variable: "--font-plex",
  subsets: ["latin"],
  weight: ["400", "500", "600"],
});
const jetbrains = JetBrains_Mono({ variable: "--font-jetbrains", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Recall — know what's likely to come",
  description:
    "Past exam papers, grouped into topics, with an honest, tested ranking of what is likely to come next. Likely, not guaranteed.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#F6F3EC" },
    { media: "(prefers-color-scheme: dark)", color: "#15130F" },
  ],
};

// Applies a saved manual theme before first paint (no flash). Without one, CSS follows the system.
const themeScript = `try{var t=localStorage.getItem("theme");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${newsreader.variable} ${plex.variable} ${jetbrains.variable} h-full antialiased`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className="flex min-h-full flex-col">
        <AuthProvider>
          <Suspense fallback={<div className="h-16 border-b border-line" />}>
            <TopNav />
          </Suspense>
          {children}
          <Suspense fallback={null}>
            <BottomTabs />
          </Suspense>
        </AuthProvider>
      </body>
    </html>
  );
}

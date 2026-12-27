import type { Metadata } from "next";
import { Atkinson_Hyperlegible, Zilla_Slab } from "next/font/google";

import { BandeauDemo } from "@/composants/bandeau-demo";
import { enDemo } from "@/lib/demo";

import "./globals.css";

// Polices téléchargées à la construction puis servies par l'application.
const texte = Atkinson_Hyperlegible({
  subsets: ["latin"],
  weight: ["400", "700"],
  variable: "--police-texte",
});
const titre = Zilla_Slab({
  subsets: ["latin"],
  weight: ["500", "700"],
  variable: "--police-titre",
});

export const metadata: Metadata = {
  title: "Open Survey Monitor",
  description: "Suivi d'enquêtes de terrain",
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr" className={`${texte.variable} ${titre.variable}`}>
      <body className="min-h-screen">
        {(await enDemo()) ? <BandeauDemo /> : null}
        {children}
      </body>
    </html>
  );
}

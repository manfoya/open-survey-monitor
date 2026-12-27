"use client";

import { Bouton } from "@/composants/ui";

export default function Erreur({ reset }: { reset: () => void }) {
  return (
    <main className="p-4 tab:p-6">
      <h1 className="mb-3 text-3xl">Cette page ne s&apos;affiche pas</h1>
      <p className="mb-4">Le serveur n&apos;a pas répondu comme prévu. Réessayez dans un instant.</p>
      <Bouton onClick={reset}>Réessayer</Bouton>
    </main>
  );
}

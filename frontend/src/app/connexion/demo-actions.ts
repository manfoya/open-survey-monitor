"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { messageDErreur, SERVEUR_MUET } from "@/lib/api";
import { API_URL, COOKIE_JETON, DUREE_JETON_SECONDES, OPTIONS_COOKIE } from "@/lib/session";

export type EtatDemo = { erreur?: string };

/** Entre dans la démonstration. L'API seule décide des rôles permis. */
export async function entrerEnDemo(_: EtatDemo, formulaire: FormData): Promise<EtatDemo> {
  let jeton: string;
  try {
    const reponse = await fetch(`${API_URL}/auth/demo`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ role: String(formulaire.get("role") ?? "") }),
      cache: "no-store",
    });
    const contenu = await reponse.json();
    if (!reponse.ok) return { erreur: messageDErreur(contenu.detail) };
    jeton = contenu.access_token;
  } catch {
    return { erreur: SERVEUR_MUET };
  }

  (await cookies()).set(COOKIE_JETON, jeton, { ...OPTIONS_COOKIE, maxAge: DUREE_JETON_SECONDES });
  // Pas de retour à l'adresse demandée : elle peut être interdite à ce rôle.
  redirect("/");
}

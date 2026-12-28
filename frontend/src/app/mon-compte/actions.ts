"use server";

import { cookies } from "next/headers";

import { api, ErreurApi } from "@/lib/api";
import {
  COOKIE_APPAREIL,
  COOKIE_JETON,
  DUREE_JETON_SECONDES,
  OPTIONS_COOKIE,
} from "@/lib/session";

export type Etat = { erreur?: string; reussite?: boolean };

export async function changerMotDePasse(_: Etat, formulaire: FormData): Promise<Etat> {
  const actuel = String(formulaire.get("actuel") ?? "");
  const nouveau = String(formulaire.get("nouveau") ?? "");
  if (nouveau !== String(formulaire.get("confirmation") ?? "")) {
    return { erreur: "Les deux saisies du nouveau mot de passe sont différentes." };
  }
  const boite = await cookies();
  let jeton: string;
  try {
    ({ access_token: jeton } = await api<{ access_token: string }>("/auth/mot-de-passe", {
      method: "POST",
      corps: { actuel, nouveau, appareil: boite.get(COOKIE_APPAREIL)?.value ?? "" },
    }));
  } catch (erreur) {
    // Une redirection (session finie) doit continuer son chemin.
    if (erreur instanceof ErreurApi) return { erreur: erreur.message };
    throw erreur;
  }
  // L'ancien jeton ne vaut plus : sans celui-ci, la session en cours serait fermée aussi.
  boite.set(COOKIE_JETON, jeton, { ...OPTIONS_COOKIE, maxAge: DUREE_JETON_SECONDES });
  return { reussite: true };
}

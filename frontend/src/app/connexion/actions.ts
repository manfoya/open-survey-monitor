"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { SERVEUR_MUET } from "@/lib/api";
import { destination } from "@/lib/retour";
import {
  API_URL,
  COOKIE_APPAREIL,
  COOKIE_JETON,
  DUREE_APPAREIL_SECONDES,
  DUREE_JETON_SECONDES,
  OPTIONS_COOKIE,
} from "@/lib/session";
import type { Compte } from "@/lib/types";

export type Etat = { erreur?: string; identifiant?: string };

export async function seConnecter(_: Etat, formulaire: FormData): Promise<Etat> {
  const identifiant = String(formulaire.get("username") ?? "").trim();
  const motDePasse = String(formulaire.get("password") ?? "");
  const echec = (erreur: string) => ({ erreur, identifiant });
  if (!identifiant || !motDePasse) return echec("Saisissez l'identifiant et le mot de passe.");

  let compte: Compte;
  let jeton: string;
  let appareil: string;
  const boite = await cookies();
  try {
    const connexion = await fetch(`${API_URL}/auth/login`, {
      method: "POST",
      body: new URLSearchParams({
        username: identifiant,
        password: motDePasse,
        appareil: boite.get(COOKIE_APPAREIL)?.value ?? "",
      }),
      cache: "no-store",
    });
    if (connexion.status === 401 || connexion.status === 422) {
      return echec("Identifiant ou mot de passe incorrect.");
    }
    // Trop d'essais : le serveur dit combien de temps attendre.
    if (connexion.status === 429) return echec((await connexion.json()).detail);
    if (!connexion.ok) return echec(SERVEUR_MUET);
    ({ access_token: jeton, appareil } = await connexion.json());

    const moi = await fetch(`${API_URL}/auth/moi`, {
      headers: { Authorization: `Bearer ${jeton}` },
      cache: "no-store",
    });
    if (!moi.ok) return echec(SERVEUR_MUET);
    compte = await moi.json();
  } catch {
    return echec(SERVEUR_MUET);
  }

  boite.set(COOKIE_JETON, jeton, { ...OPTIONS_COOKIE, maxAge: DUREE_JETON_SECONDES });
  boite.set(COOKIE_APPAREIL, appareil, { ...OPTIONS_COOKIE, maxAge: DUREE_APPAREIL_SECONDES });
  redirect(destination(compte.est_admin, formulaire.get("retour")));
}

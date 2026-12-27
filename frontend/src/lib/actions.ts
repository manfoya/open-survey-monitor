"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { api } from "./api";
import { COOKIE_ENQUETE, COOKIE_JETON, DUREE_ENQUETE_SECONDES, OPTIONS_COOKIE } from "./session";
import type { Compte, Enquete } from "./types";

export async function seDeconnecter() {
  (await cookies()).delete(COOKIE_JETON);
  redirect("/connexion");
}

/** Retient l'enquête choisie pour ce compte, si la personne en est bien membre. */
export async function choisirEnquete(enqueteId: number) {
  const [moi, enquetes] = await Promise.all([
    api<Compte>("/auth/moi"),
    api<Enquete[]>("/enquetes/"),
  ]);
  if (!enquetes.some((e) => e.id === enqueteId)) redirect("/");
  (await cookies()).set(COOKIE_ENQUETE, JSON.stringify([moi.id, enqueteId]), {
    ...OPTIONS_COOKIE,
    maxAge: DUREE_ENQUETE_SECONDES,
  });
  redirect(`/enquetes/${enqueteId}/suivi`);
}

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { api } from "@/lib/api";
import { COOKIE_ENQUETE } from "@/lib/session";
import type { Compte, Enquete } from "@/lib/types";

/** L'enquête choisie la dernière fois par ce compte, s'il en est toujours membre. */
function retenue(valeur: string | undefined, compte: Compte, enquetes: Enquete[]) {
  try {
    const [compteId, enqueteId] = JSON.parse(valeur ?? "");
    return compteId === compte.id ? enquetes.find((e) => e.id === enqueteId) : undefined;
  } catch {
    return undefined;
  }
}

export default async function Accueil() {
  const compte = await api<Compte>("/auth/moi");
  if (compte.est_admin) redirect("/admin/enquetes");

  const enquetes = await api<Enquete[]>("/enquetes/");
  if (enquetes.length === 0) redirect("/sans-enquete");

  const choisie =
    retenue((await cookies()).get(COOKIE_ENQUETE)?.value, compte, enquetes) ??
    enquetes.find((e) => e.statut !== "terminee") ??
    enquetes[0];
  redirect(`/enquetes/${choisie.id}/suivi`);
}

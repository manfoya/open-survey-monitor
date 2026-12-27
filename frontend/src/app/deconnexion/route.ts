import { NextResponse, type NextRequest } from "next/server";

import { API_URL, COOKIE_JETON } from "@/lib/session";

/**
 * Là où mène une session refusée par le serveur : le cookie est effacé et la connexion
 * l'explique. Un simple lien vers cette adresse ne déconnecte pas une session valable.
 */
export async function GET(request: NextRequest) {
  const jeton = request.cookies.get(COOKIE_JETON)?.value;
  let statut = 401;
  if (jeton) {
    statut = await fetch(`${API_URL}/auth/moi`, {
      headers: { Authorization: `Bearer ${jeton}` },
      cache: "no-store",
    }).then(
      (reponse) => reponse.status,
      () => 503,
    );
  }

  // Une adresse relative : le serveur ne connaît pas toujours son nom public.
  const vers = statut === 401 ? "/connexion?motif=session" : "/";
  const reponse = new NextResponse(null, { status: 303, headers: { Location: vers } });
  if (statut === 401) reponse.cookies.delete(COOKIE_JETON);
  return reponse;
}

import { NextResponse, type NextRequest } from "next/server";

import { enDemo } from "@/lib/demo";
import { lireFiltres, ecrireFiltres, parametresApi } from "@/lib/filtres";
import { API_URL, COOKIE_JETON } from "@/lib/session";

/** Une adresse de cette application, sans dépendre de l'hôte vu par le serveur. */
function aller(chemin: string) {
  return new NextResponse(null, { status: 303, headers: { Location: chemin } });
}

/**
 * Relaie le classeur de l'API au fur et à mesure, sans le garder en mémoire. Le jeton
 * reste entre les deux serveurs.
 */
export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ enqueteId: string }> },
) {
  const { enqueteId } = await params;
  if (!/^\d{1,9}$/.test(enqueteId)) return new NextResponse(null, { status: 404 });
  const jeton = request.cookies.get(COOKIE_JETON)?.value;
  if (!jeton) return aller("/connexion");

  const filtres = lireFiltres(Object.fromEntries(request.nextUrl.searchParams));
  const echec = (motif: "refus" | "demo" | "trop" | "panne") =>
    aller(`/enquetes/${enqueteId}/fiches${ecrireFiltres(filtres, { export: motif })}`);

  let reponse: Response;
  try {
    reponse = await fetch(
      `${API_URL}/enquetes/${enqueteId}/soumissions/export.xlsx?${parametresApi(filtres)}`,
      {
        cache: "no-store",
        headers: { Authorization: `Bearer ${jeton}` },
        // Le téléchargement abandonné l'est aussi côté API.
        signal: request.signal,
      },
    );
  } catch {
    return echec("panne");
  }
  if (reponse.status === 401) return aller("/deconnexion?motif=session");
  if (!reponse.ok) {
    await reponse.body?.cancel();
    if (reponse.status === 403) return echec((await enDemo()) ? "demo" : "refus");
    return echec(reponse.status === 400 ? "trop" : "panne");
  }

  const entetes = new Headers({ "Cache-Control": "no-store" });
  for (const nom of ["Content-Type", "Content-Disposition", "Content-Length"]) {
    const valeur = reponse.headers.get(nom);
    if (valeur) entetes.set(nom, valeur);
  }
  return new NextResponse(reponse.body, { headers: entetes });
}

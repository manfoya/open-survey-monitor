import { NextResponse, type NextRequest } from "next/server";

/**
 * Sans cookie de session, on va à la connexion. Ce n'est qu'un confort : chaque appel à
 * l'API vérifie le jeton.
 */
export function proxy(request: NextRequest) {
  if (request.cookies.has("osm_jeton")) return NextResponse.next();

  const url = request.nextUrl.clone();
  const retour = url.pathname + url.search;
  url.pathname = "/connexion";
  url.search = "";
  if (retour !== "/") url.searchParams.set("retour", retour);
  return NextResponse.redirect(url);
}

export const config = {
  matcher: ["/((?!connexion|deconnexion|sante$|_next/|favicon.ico).*)"],
};

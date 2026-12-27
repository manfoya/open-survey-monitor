/**
 * L'adresse demandée avant la connexion, seulement si elle reste dans l'application.
 * « //ailleurs », « /\ailleurs » ou une adresse complète sont refusées.
 */
export function cheminSur(valeur: unknown): string | null {
  if (typeof valeur !== "string" || !valeur.startsWith("/") || valeur.startsWith("//")) return null;
  // Les barres inverses et caractères de contrôle sont réinterprétés par les navigateurs.
  if (/[\\\u0000-\u001f\u007f]/.test(valeur)) return null;
  const url = new URL(valeur, "http://application.invalid");
  if (url.origin !== "http://application.invalid") return null;
  if (/^\/(connexion|deconnexion)(\/|$)/.test(url.pathname)) return null;
  return url.pathname.startsWith("//") ? null : url.pathname + url.search;
}

/** Où aller après la connexion, selon le type de compte. */
export function destination(estAdmin: boolean, retour: unknown): string {
  const chemin = cheminSur(retour);
  const versAdmin = chemin !== null && /^\/admin(\/|$)/.test(chemin);
  if (estAdmin) return versAdmin ? chemin : "/admin/enquetes";
  return chemin !== null && !versAdmin ? chemin : "/";
}

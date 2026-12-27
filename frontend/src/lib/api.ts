import "server-only";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { API_URL, COOKIE_JETON } from "./session";

export class ErreurApi extends Error {
  constructor(
    public status: number,
    message: string,
    /** Le « detail » du serveur, quand il dit plus qu'un message. */
    public detail?: unknown,
  ) {
    super(message);
    this.name = "ErreurApi";
  }
}

export const SERVEUR_MUET = "Le serveur ne répond pas. Réessayez plus tard.";

/** Le message du serveur, qu'il soit un texte, un objet ou une liste d'erreurs. */
export function messageDErreur(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const messages = detail.map((e) => String(e?.msg ?? "").replace(/^Value error, /, ""));
    return messages.join(" ") || "Vérifiez les champs.";
  }
  if (detail && typeof detail === "object" && "message" in detail) return String(detail.message);
  return "La demande a échoué.";
}

type Options = { method?: string; corps?: unknown };

/**
 * Appelle l'API avec le jeton de la personne connectée. Seul le serveur Next le fait :
 * le jeton n'arrive jamais dans le navigateur. Une session finie renvoie à la connexion.
 */
export async function api<T>(chemin: string, { method = "GET", corps }: Options = {}): Promise<T> {
  const jeton = (await cookies()).get(COOKIE_JETON)?.value;
  if (!jeton) redirect("/connexion");

  let reponse: Response;
  try {
    reponse = await fetch(`${API_URL}${chemin}`, {
      method,
      cache: "no-store",
      headers: {
        Authorization: `Bearer ${jeton}`,
        ...(corps === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: corps === undefined ? undefined : JSON.stringify(corps),
    });
  } catch {
    throw new ErreurApi(503, SERVEUR_MUET);
  }

  if (reponse.status === 401) redirect("/deconnexion?motif=session");
  if (!reponse.ok) {
    const contenu = await reponse.json().catch(() => ({}));
    throw new ErreurApi(reponse.status, messageDErreur(contenu.detail), contenu.detail);
  }
  return reponse.status === 204 ? (undefined as T) : reponse.json();
}

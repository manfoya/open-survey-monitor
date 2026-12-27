import "server-only";

/** Le jeton reste dans un cookie que le navigateur ne peut pas lire en JavaScript. */
export const COOKIE_JETON = "osm_jeton";

/** Prouve qu'on s'est déjà connecté d'ici : les essais d'un inconnu ne ralentissent pas. */
export const COOKIE_APPAREIL = "osm_appareil";
export const DUREE_APPAREIL_SECONDES = 365 * 24 * 60 * 60;

/** La dernière enquête choisie, liée à un compte. */
export const COOKIE_ENQUETE = "osm_enquete";

export const OPTIONS_COOKIE = {
  httpOnly: true,
  sameSite: "lax",
  secure: process.env.NODE_ENV === "production",
  path: "/",
} as const;

// Plus long que la validité du jeton : c'est le serveur qui dit qu'une session est finie,
// pour pouvoir l'expliquer à la personne.
export const DUREE_JETON_SECONDES = 7 * 24 * 60 * 60;
export const DUREE_ENQUETE_SECONDES = 180 * 24 * 60 * 60;

export const API_URL = process.env.API_URL || "http://localhost:8000/api/v1";

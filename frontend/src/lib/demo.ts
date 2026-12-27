import "server-only";

import { cache } from "react";

import { API_URL } from "./session";

/** Seule l'API sait si elle est en démonstration. Sans réponse, on fait comme si non. */
export const enDemo = cache(async (): Promise<boolean> => {
  try {
    const reponse = await fetch(`${API_URL}/auth/demo`, { cache: "no-store" });
    return reponse.ok && (await reponse.json()).active === true;
  } catch {
    return false;
  }
});

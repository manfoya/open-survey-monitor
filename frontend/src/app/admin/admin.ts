import "server-only";

import { api } from "@/lib/api";
import type { Compte } from "@/lib/types";

/**
 * Les pages sont rendues en même temps que leur cadre : elles s'arrêtent avant tout
 * appel réservé aux admins, et le cadre affiche le refus.
 */
export async function estAdmin() {
  return (await api<Compte>("/auth/moi")).est_admin;
}

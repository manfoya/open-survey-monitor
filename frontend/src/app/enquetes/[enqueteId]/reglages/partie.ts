import "server-only";

import { api } from "@/lib/api";
import type { Adresse } from "@/lib/filtres";
import type { Enquete, Moi } from "@/lib/types";

export type Partie = { enquete: Enquete; moi: Moi; adresse: Adresse; lectureSeule: boolean };

export const fichesRecalculees = async (enqueteId: number) =>
  (await api<{ fiches: number }>(`/enquetes/${enqueteId}/fiches-concernees`)).fiches;

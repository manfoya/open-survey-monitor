import { Niveaux as Editeur } from "@/composants/niveaux";
import { api } from "@/lib/api";
import type { Niveau } from "@/lib/types";

import { ajouterNiveau, reglerNiveau, renommerNiveau, supprimerNiveau } from "./actions";
import type { Partie } from "./partie";

export async function Niveaux({ enquete, lectureSeule }: Partie) {
  const niveaux = await api<Niveau[]>(`/enquetes/${enquete.id}/niveaux`);
  return (
    <div className="max-w-3xl">
      <Editeur
        niveaux={niveaux}
        lectureSeule={lectureSeule}
        exportModifiable
        ajouter={ajouterNiveau.bind(null, enquete.id)}
        regler={reglerNiveau.bind(null, enquete.id)}
        renommer={renommerNiveau.bind(null, enquete.id)}
        supprimer={supprimerNiveau.bind(null, enquete.id)}
      />
    </div>
  );
}

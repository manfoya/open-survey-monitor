import Link from "next/link";

import { Attente } from "@/composants/attente";
import { classesBouton } from "@/composants/ui";
import { api } from "@/lib/api";
import { momentLong, nombreDeFiches } from "@/lib/format";
import type { PageExports } from "@/lib/types";

import type { Partie } from "./partie";

const TAILLE = 20;

export async function Exports({ enquete, adresse }: Partie) {
  const page = Math.min(1_000_000, Math.max(1, Math.trunc(Number(adresse.page)) || 1));
  const liste = await api<PageExports>(`/enquetes/${enquete.id}/exports?page=${page}&taille=${TAILLE}`);

  return (
    <div className="max-w-3xl space-y-3">
      <p>Chaque export Excel est noté : qui, quand, avec quels filtres et combien de fiches.</p>
      {liste.total === 0 ? <p>Aucun export.</p> : null}
      <ul aria-label="Trace des exports" className="border-2 border-encre empty:hidden">
        {liste.elements.map((e) => (
          <li key={e.id} className="border-b border-filet px-3 py-2 last:border-b-0">
            <p>
              <strong>{e.username}</strong>, le {momentLong(e.fait_le, enquete.fuseau_horaire)} :{" "}
              {nombreDeFiches(e.fiches)}
            </p>
            <p className="text-[15px] break-words">{e.filtres_texte}</p>
          </li>
        ))}
      </ul>
      {liste.total > TAILLE ? (
        <nav aria-label="Pages de la trace" className="flex flex-wrap gap-3">
          {page > 1 ? (
            <Link href={`?partie=exports&page=${page - 1}`} className={classesBouton("contour")}>
              Plus récents
              <Attente />
            </Link>
          ) : null}
          {page * TAILLE < liste.total ? (
            <Link href={`?partie=exports&page=${page + 1}`} className={classesBouton("contour")}>
              Plus anciens
              <Attente />
            </Link>
          ) : null}
        </nav>
      ) : null}
    </div>
  );
}

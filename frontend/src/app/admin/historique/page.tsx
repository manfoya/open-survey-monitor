import Link from "next/link";

import { Attente } from "@/composants/attente";
import { classesBouton, TitreDePage } from "@/composants/ui";
import { api } from "@/lib/api";
import type { PageHistorique } from "@/lib/types";

import { estAdmin } from "../admin";

/** Le portail n'a pas de fuseau d'enquête : celui proposé aux nouvelles enquêtes. */
const FUSEAU = "Africa/Porto-Novo";

const quand = (moment: string) =>
  new Intl.DateTimeFormat("fr-FR", { timeZone: FUSEAU, dateStyle: "long", timeStyle: "short" })
    .format(new Date(moment));

export default async function Historique({
  searchParams,
}: {
  searchParams: Promise<{ page?: string }>;
}) {
  if (!(await estAdmin())) return null;
  const page = Math.min(1_000_000, Math.max(1, Math.trunc(Number((await searchParams).page)) || 1));
  const liste = await api<PageHistorique>(`/admin/historique?page=${page}`);

  return (
    <main className="max-w-4xl space-y-5 px-4 py-6 tab:px-6">
      <TitreDePage>Historique</TitreDePage>
      <p>Les actions des administrateurs, les plus récentes d&apos;abord. Heure de Porto-Novo.</p>
      {liste.total === 0 ? <p>Aucune action.</p> : null}
      <ul aria-label="Actions des administrateurs" className="border-2 border-encre empty:hidden">
        {liste.elements.map((a) => (
          <li key={a.id} className="border-b border-filet px-3 py-2 break-words last:border-b-0">
            <p>
              <strong>{a.action}</strong>
              {a.compte ? <> · compte {a.compte}</> : null}
              {a.enquete ? <> · {a.enquete}</> : null}
            </p>
            {a.detail ? <p className="text-[15px]">{a.detail}</p> : null}
            <p className="text-[15px] text-second">
              {a.acteur}, le {quand(a.fait_le)}
            </p>
          </li>
        ))}
      </ul>
      {liste.total > liste.taille ? (
        <nav aria-label="Pages de l'historique" className="flex flex-wrap gap-3">
          {page > 1 ? (
            <Link href={`?page=${page - 1}`} className={classesBouton("contour")}>
              Plus récentes
              <Attente />
            </Link>
          ) : null}
          {page * liste.taille < liste.total ? (
            <Link href={`?page=${page + 1}`} className={classesBouton("contour")}>
              Plus anciennes
              <Attente />
            </Link>
          ) : null}
        </nav>
      ) : null}
    </main>
  );
}

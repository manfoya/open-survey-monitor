import Link from "next/link";

import { BarreEnquete } from "@/composants/barre-enquete";
import { contexte } from "@/lib/contexte";
import { ongletsDe } from "@/lib/droits";

export default async function CadreEnquete({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ enqueteId: string }>;
}) {
  const ctx = await contexte((await params).enqueteId);
  if (!ctx) {
    return (
      <main className="p-4 tab:p-6">
        <h1 className="mb-3 text-3xl">Enquête inaccessible</h1>
        <p role="alert" className="mb-4">
          Cette enquête n&apos;existe pas, ou vous n&apos;en faites pas partie.
        </p>
        <Link href="/" className="underline">
          Revenir à mon enquête
        </Link>
      </main>
    );
  }

  const { compte, enquetes, enquete, moi } = ctx;
  return (
    <>
      <BarreEnquete
        enquete={{ id: enquete.id, nom: enquete.nom }}
        enquetes={enquetes.map(({ id, nom }) => ({ id, nom }))}
        onglets={ongletsDe(moi)}
        nom={compte.username}
        niveau={moi.niveau.nom}
      />
      {enquete.statut === "terminee" ? (
        <p role="status" className="border-b-2 border-encre bg-leger px-4 py-2 font-bold tab:px-6">
          Enquête terminée : lecture seule.
        </p>
      ) : null}
      {enquete.statut === "preparation" ? (
        <p role="status" className="border-b-2 border-encre bg-leger px-4 py-2 font-bold tab:px-6">
          Enquête en préparation.
        </p>
      ) : null}
      {children}
    </>
  );
}

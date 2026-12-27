import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { enDemo } from "@/lib/demo";
import { cheminSur } from "@/lib/retour";
import { API_URL, COOKIE_JETON } from "@/lib/session";

import { ChoixDuRole } from "./choix-du-role";
import { FormulaireConnexion } from "./formulaire";

async function dejaConnecte() {
  const jeton = (await cookies()).get(COOKIE_JETON)?.value;
  if (!jeton) return false;
  return fetch(`${API_URL}/auth/moi`, {
    headers: { Authorization: `Bearer ${jeton}` },
    cache: "no-store",
  }).then(
    (reponse) => reponse.ok,
    () => false,
  );
}

export default async function Connexion({
  searchParams,
}: {
  searchParams: Promise<{ retour?: string; motif?: string }>;
}) {
  if (await dejaConnecte()) redirect("/");
  const { retour, motif } = await searchParams;
  const demo = await enDemo();

  return (
    <main
      // En démonstration, le bandeau prend 3 rem en haut.
      className={`grid ${demo ? "min-h-[calc(100vh-3rem)]" : "min-h-screen"} grid-rows-[auto_1fr] tab:grid-cols-[1fr_1.15fr] tab:grid-rows-1`}
    >
      <div className="flex flex-col justify-end bg-appli px-4 py-8 text-white tab:px-8 tab:py-14 pc:px-16">
        <p className="max-w-[11ch] font-titre text-[44px] leading-none font-bold tab:text-[56px] pc:text-[88px]">
          Open Survey Monitor
        </p>
      </div>
      <div className="carnet flex items-start justify-center px-4 py-8 tab:items-center tab:px-8">
        {demo ? (
          <ChoixDuRole motif={motif === "session"} />
        ) : (
          <FormulaireConnexion retour={cheminSur(retour) ?? ""} motif={motif === "session"} />
        )}
      </div>
    </main>
  );
}

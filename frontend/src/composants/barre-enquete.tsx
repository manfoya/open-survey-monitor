"use client";

import * as Dialog from "@radix-ui/react-dialog";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { startTransition, useState } from "react";

import { choisirEnquete, seDeconnecter } from "@/lib/actions";

import { Dialogue } from "./dialogue";

type Onglet = { cle: string; nom: string };
type Choix = { id: number; nom: string };

type Props = {
  enquete: Choix;
  enquetes: Choix[];
  onglets: Onglet[];
  nom: string;
  niveau: string;
};

/**
 * Sous 700 px : un bouton et un menu latéral. Jusqu'à 1099 px : des onglets sous la
 * barre. Au-delà : des onglets dans la barre.
 */
export function BarreEnquete({ enquete, enquetes, onglets, nom, niveau }: Props) {
  const chemin = usePathname();
  const [menu, setMenu] = useState(false);
  const [choix, setChoix] = useState(false);
  const plusieurs = enquetes.length > 1;
  const adresse = (cle: string) => `/enquetes/${enquete.id}/${cle}`;
  const actif = (cle: string) => chemin === adresse(cle);

  const selecteur = plusieurs ? (
    <button
      type="button"
      onClick={() => setChoix(true)}
      className="min-h-11 font-titre text-xl font-bold"
      aria-haspopup="dialog"
    >
      {enquete.nom} <span aria-hidden="true">▾</span>
      <span className="sr-only">, changer d&apos;enquête</span>
    </button>
  ) : (
    <span className="font-titre text-xl font-bold">{enquete.nom}</span>
  );

  return (
    <header className="bg-appli text-white">
      <div className="flex min-h-16 items-center gap-4 px-3 tab:px-6">
        <Dialog.Root open={menu} onOpenChange={setMenu}>
          <Dialog.Trigger className="flex h-11 w-11 flex-col items-center justify-center gap-[5px] tab:hidden">
            <span className="sr-only">Ouvrir le menu</span>
            {[0, 1, 2].map((trait) => (
              <span key={trait} className="h-[3px] w-6 bg-white" />
            ))}
          </Dialog.Trigger>
          <Dialog.Portal>
            <Dialog.Overlay className="fixed inset-0 z-40 bg-encre/55" />
            <Dialog.Content
              aria-describedby={undefined}
              className="fixed inset-y-0 left-0 z-50 flex w-[min(82vw,320px)] flex-col overflow-y-auto border-r-2 border-encre bg-white text-encre"
            >
              <div className="bg-appli px-4 py-4 text-white">
                <div className="flex items-start justify-between gap-2">
                  <Dialog.Title className="font-titre text-2xl font-bold">{enquete.nom}</Dialog.Title>
                  <Dialog.Close className="h-11 w-11 text-2xl">
                    <span aria-hidden="true">✕</span>
                    <span className="sr-only">Fermer le menu</span>
                  </Dialog.Close>
                </div>
                <p>
                  {nom}, {niveau}
                </p>
              </div>
              <nav aria-label="Pages de l'enquête">
                {onglets.map((onglet) => (
                  <Link
                    key={onglet.cle}
                    href={adresse(onglet.cle)}
                    onClick={() => setMenu(false)}
                    aria-current={actif(onglet.cle) ? "page" : undefined}
                    className={`flex min-h-14 items-center border-b border-filet px-4 text-lg ${
                      actif(onglet.cle) ? "border-l-6 border-l-appli font-bold" : ""
                    }`}
                  >
                    {onglet.nom}
                  </Link>
                ))}
              </nav>
              <div className="flex flex-col items-start px-4 py-3">
                {plusieurs ? (
                  <button
                    type="button"
                    className="min-h-12 underline"
                    onClick={() => {
                      setMenu(false);
                      setChoix(true);
                    }}
                  >
                    Changer d&apos;enquête
                  </button>
                ) : null}
                <Link href="/mon-compte" className="flex min-h-12 items-center underline">
                  Mon compte
                </Link>
                <form action={seDeconnecter}>
                  <button type="submit" data-quitte className="min-h-12 underline">
                    Se déconnecter
                  </button>
                </form>
              </div>
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>

        {selecteur}

        <nav aria-label="Pages de l'enquête" className="hidden flex-1 flex-wrap gap-1 pc:flex">
          {onglets.map((onglet) => (
            <Link
              key={onglet.cle}
              href={adresse(onglet.cle)}
              aria-current={actif(onglet.cle) ? "page" : undefined}
              className={`flex min-h-11 items-center px-3 font-bold ${
                actif(onglet.cle) ? "bg-white text-appli" : ""
              }`}
            >
              {onglet.nom}
            </Link>
          ))}
        </nav>

        <div className="ml-auto hidden items-center gap-4 text-[15px] tab:flex">
          <span>{nom}</span>
          <Link href="/mon-compte" className="flex min-h-11 items-center underline">
            Mon compte
          </Link>
          <form action={seDeconnecter}>
            <button type="submit" data-quitte className="min-h-11 underline">
              Se déconnecter
            </button>
          </form>
        </div>
      </div>

      <nav
        aria-label="Pages de l'enquête"
        className="hidden flex-wrap border-t-2 border-encre bg-white px-3 text-encre tab:flex pc:hidden"
      >
        {onglets.map((onglet) => (
          <Link
            key={onglet.cle}
            href={adresse(onglet.cle)}
            aria-current={actif(onglet.cle) ? "page" : undefined}
            className={`flex min-h-12 items-center border-b-4 px-3 font-bold ${
              actif(onglet.cle) ? "border-appli text-appli" : "border-transparent"
            }`}
          >
            {onglet.nom}
          </Link>
        ))}
      </nav>

      <Dialogue ouvert={choix} surChangement={setChoix} titre="Choisir une enquête">
        <ul className="text-encre">
          {enquetes.map((e) => (
            <li key={e.id} className="border-b border-filet">
              <button
                type="button"
                data-quitte
                onClick={() => {
                  setChoix(false);
                  startTransition(() => choisirEnquete(e.id));
                }}
                className={`min-h-12 w-full px-2 text-left ${e.id === enquete.id ? "bg-leger font-bold" : ""}`}
                aria-current={e.id === enquete.id ? "true" : undefined}
              >
                {e.nom}
              </button>
            </li>
          ))}
        </ul>
      </Dialogue>
    </header>
  );
}

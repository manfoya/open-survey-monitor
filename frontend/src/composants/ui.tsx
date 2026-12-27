/** Les briques communes : coins droits, bordures de 2 px, 44 px de haut au minimum. */
import { useId, type ComponentProps, type ReactNode } from "react";

type Variante = "plein" | "contour" | "retrait";

const VARIANTES: Record<Variante, string> = {
  plein: "border-encre bg-encre text-white",
  contour: "border-encre bg-white text-encre",
  retrait: "border-invalide bg-white text-invalide",
};

export function classesBouton(variante: Variante = "plein") {
  return `inline-flex min-h-12 items-center justify-center border-2 px-5 font-titre text-[17px] font-bold disabled:opacity-50 ${VARIANTES[variante]}`;
}

export function Bouton({
  variante = "plein",
  className = "",
  type = "button",
  ...reste
}: ComponentProps<"button"> & { variante?: Variante }) {
  return <button type={type} className={`${classesBouton(variante)} ${className}`} {...reste} />;
}

const SAISIE =
  "mt-1.5 block min-h-12 w-full border-2 border-encre bg-white px-3 py-2 text-[17px] font-normal disabled:opacity-50";

export function Champ({
  libelle,
  aide,
  ...reste
}: ComponentProps<"input"> & { libelle: string; aide?: string }) {
  return (
    <label className="block font-bold">
      {libelle}
      <input className={SAISIE} {...reste} />
      {aide ? <span className="mt-1 block text-[15px] font-normal text-second">{aide}</span> : null}
    </label>
  );
}

export function Selection({
  libelle,
  children,
  ...reste
}: ComponentProps<"select"> & { libelle: string }) {
  // Sans cela, le nom de la liste reprendrait aussi le texte de ses choix.
  const id = useId();
  return (
    <label className="block font-bold">
      <span id={id}>{libelle}</span>
      <select className={SAISIE} aria-labelledby={id} {...reste}>
        {children}
      </select>
    </label>
  );
}

/** Un message d'erreur ou de confirmation, annoncé par les lecteurs d'écran. */
export function Alerte({ genre = "erreur", children }: { genre?: "erreur" | "info" | "reussite"; children: ReactNode }) {
  const couleurs = {
    erreur: "border-invalide text-invalide",
    info: "border-encre bg-probleme",
    reussite: "border-valide text-valide",
  }[genre];
  return (
    <p role={genre === "erreur" ? "alert" : "status"} className={`border-2 px-3 py-2 ${couleurs}`}>
      {children}
    </p>
  );
}

export function Etiquette({ children }: { children: ReactNode }) {
  return (
    <span className="border-2 border-encre bg-white px-2 py-0.5 text-[15px] font-bold whitespace-nowrap">
      {children}
    </span>
  );
}

export function TitreDePage({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h1 className="text-[34px]">{children}</h1>
      {action}
    </div>
  );
}

export function Interdit() {
  return (
    <main className="p-4 tab:p-6">
      <h1 className="mb-3 text-3xl">Accès refusé</h1>
      <p role="alert">Vos droits dans cette enquête ne permettent pas d&apos;ouvrir cette page.</p>
    </main>
  );
}

"use client";

import * as Dialog from "@radix-ui/react-dialog";
import type { ReactNode } from "react";

/** Une fenêtre par-dessus la page : focus retenu, fermée par Échap ou un appui à côté. */
export function Dialogue({
  ouvert,
  surChangement,
  titre,
  declencheur,
  children,
}: {
  ouvert: boolean;
  surChangement: (ouvert: boolean) => void;
  titre: string;
  declencheur?: ReactNode;
  children: ReactNode;
}) {
  return (
    <Dialog.Root open={ouvert} onOpenChange={surChangement}>
      {declencheur ? <Dialog.Trigger asChild>{declencheur}</Dialog.Trigger> : null}
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-encre/55" />
        <Dialog.Content
          aria-describedby={undefined}
          className="fixed top-1/2 left-1/2 z-50 max-h-[90vh] w-[min(92vw,460px)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto border-2 border-encre bg-white p-5"
        >
          <Dialog.Title className="mb-4 font-titre text-2xl font-bold">{titre}</Dialog.Title>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

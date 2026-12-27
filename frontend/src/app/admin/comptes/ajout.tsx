"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { Alerte, Champ, Selection } from "@/composants/ui";
import type { MembreAdmin, Niveau } from "@/lib/types";

export type EnqueteOuverte = {
  id: number;
  nom: string;
  responsable: boolean;
  niveaux: Niveau[];
  membres: MembreAdmin[];
};

const SANS_RESPONSABLE = "Nommez d'abord le responsable principal de cette enquête.";

/** Les champs pour placer un compte dans une enquête. Le niveau 1 n'est pas proposé. */
export function ChampsAjout({
  enquetes,
  facultatif = false,
}: {
  enquetes: EnqueteOuverte[];
  facultatif?: boolean;
}) {
  const [enqueteId, setEnqueteId] = useState("");
  const [niveauId, setNiveauId] = useState("");
  const liste = useRef<HTMLSelectElement>(null);
  const enquete = enquetes.find((e) => e.id === Number(enqueteId));
  const niveaux = enquete?.niveaux.filter((n) => n.position > 1) ?? [];
  const niveau = niveaux.find((n) => n.id === Number(niveauId));
  const chefs = (enquete?.membres ?? []).flatMap((m) => {
    const sien = enquete?.niveaux.find((n) => n.id === m.niveau_id);
    return niveau && sien && sien.position < niveau.position ? [{ ...m, niveau: sien.nom }] : [];
  });
  const bloque = Boolean(enquete && !enquete.responsable);

  // Le formulaire ne part pas tant que l'enquête n'a pas de responsable.
  useEffect(() => {
    liste.current?.setCustomValidity(bloque ? SANS_RESPONSABLE : "");
  }, [bloque]);

  return (
    <>
      <Selection
        ref={liste}
        libelle={facultatif ? "Ajouter à une enquête (facultatif)" : "Enquête"}
        name="enquete_id"
        value={enqueteId}
        required={!facultatif}
        onChange={(e) => {
          setEnqueteId(e.target.value);
          setNiveauId("");
        }}
      >
        <option value="">{facultatif ? "Aucune" : "Choisir une enquête"}</option>
        {enquetes.map((e) => (
          <option key={e.id} value={e.id}>
            {e.nom}
          </option>
        ))}
      </Selection>
      {bloque && enquete ? (
        <Alerte genre="info">
          {SANS_RESPONSABLE}{" "}
          <Link href={`/admin/enquetes?enquete=${enquete.id}#detail`} className="underline">
            Ouvrir l&apos;enquête
          </Link>
        </Alerte>
      ) : null}
      {enquete && !bloque ? (
        <>
          <Selection
            key={`niveau-${enquete.id}`}
            libelle="Niveau"
            name="niveau_id"
            value={niveauId}
            required
            onChange={(e) => setNiveauId(e.target.value)}
          >
            <option value="">Choisir un niveau</option>
            {niveaux.map((n) => (
              <option key={n.id} value={n.id}>
                {n.nom}
              </option>
            ))}
          </Selection>
          {niveau ? (
            <Selection key={`chef-${niveau.id}`} libelle="Chef" name="chef_id" required defaultValue="">
              <option value="" disabled>
                Choisir un chef
              </option>
              {chefs.map((m) => (
                <option key={m.membre_id} value={m.membre_id}>
                  {m.username}, {m.niveau}
                </option>
              ))}
            </Selection>
          ) : null}
          {niveau?.droits.includes("collecter") ? (
            <Champ libelle="Code agent (facultatif)" name="code_agent" autoComplete="off" />
          ) : null}
        </>
      ) : null}
    </>
  );
}

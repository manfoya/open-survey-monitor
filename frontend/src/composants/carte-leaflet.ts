"use client";

import "leaflet/dist/leaflet.css";

import type * as Leaflet from "leaflet";
import { useEffect, useState, type RefObject } from "react";

export type Carte = { L: typeof Leaflet; map: Leaflet.Map };

/** Une carte sur le fond OpenStreetMap, dans le conteneur donné. */
export function useCarte(conteneur: RefObject<HTMLDivElement | null>) {
  const [carte, setCarte] = useState<Carte | null>(null);
  const [fondAbsent, setFondAbsent] = useState(false);

  useEffect(() => {
    let map: Leaflet.Map | null = null;
    let abandonne = false;
    async function ouvrir() {
      // Leaflet lit « window » dès son chargement ; le regroupement s'accroche à lui.
      const L = (await import("leaflet")).default;
      await import("leaflet.markercluster");
      if (abandonne || !conteneur.current) return;
      map = L.map(conteneur.current).setView([0, 0], 2);
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution:
          '&copy; les contributeurs d\'<a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
      })
        .on("tileerror", () => setFondAbsent(true))
        .on("tileload", () => setFondAbsent(false))
        .addTo(map);
      setCarte({ L, map });
    }
    ouvrir();
    return () => {
      abandonne = true;
      map?.remove();
    };
  }, [conteneur]);

  return { carte, fondAbsent };
}

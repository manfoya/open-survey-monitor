"use client";

import "leaflet/dist/leaflet.css";
import "leaflet.markercluster/dist/MarkerCluster.css";

import type * as Leaflet from "leaflet";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { COULEURS_POINTS, NOMS_ETATS, numero } from "@/lib/format";
import type { Point, Zone } from "@/lib/types";

type Carte = { L: typeof Leaflet; map: Leaflet.Map };

// Les noms viennent de la base : toujours du texte, jamais du HTML.
function element(classes: string, visible: string, lu: string) {
  const boite = document.createElement("span");
  boite.className = classes;
  const vu = document.createElement("span");
  vu.setAttribute("aria-hidden", "true");
  vu.textContent = visible;
  const nom = document.createElement("span");
  nom.className = "sr-only";
  nom.textContent = lu;
  boite.append(vu, nom);
  return boite;
}

export function Fond({
  points,
  zones,
  choisie,
  cadrage,
  adresse,
}: {
  points: Point[];
  zones: Zone[];
  choisie: number | null;
  /** Change avec les filtres : la carte se recadre alors. */
  cadrage: string;
  /** L'adresse de la page et ses filtres, à laquelle on ajoute la fiche touchée. */
  adresse: string;
}) {
  const conteneur = useRef<HTMLDivElement>(null);
  const [carte, setCarte] = useState<Carte | null>(null);
  const [fondAbsent, setFondAbsent] = useState(false);
  const cadre = useRef<string | null>(null);
  const router = useRouter();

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
  }, []);

  useEffect(() => {
    if (!carte) return;
    const { L, map } = carte;
    const ouvrir = (id: number) => {
      const separateur = adresse.includes("?") ? "&" : "?";
      // Sous la carte sur petit écran : on y descend. À côté sur grand écran.
      const dessous = !window.matchMedia("(min-width: 1100px)").matches;
      router.push(`${adresse}${separateur}fiche=${id}${dessous ? "#fiche" : ""}`, {
        scroll: dessous,
      });
    };
    const couche = L.layerGroup().addTo(map);
    const limites = L.latLngBounds([]);

    for (const zone of zones) {
      const centre = L.latLng(zone.latitude, zone.longitude);
      const nom = document.createElement("span");
      nom.textContent = zone.nom;
      L.circle(centre, {
        radius: zone.rayon_metres,
        color: "#12323a",
        weight: 2,
        dashArray: "7 6",
        fillOpacity: 0.08,
        interactive: false,
      })
        .bindTooltip(nom, { permanent: true, direction: "bottom" })
        .addTo(couche);
      limites.extend(centre.toBounds(2 * zone.rayon_metres));
    }

    const groupe = L.markerClusterGroup({
      showCoverageOnHover: false,
      maxClusterRadius: 40,
      animate: false,
      iconCreateFunction: (amas) => {
        const nombre = amas.getChildCount();
        return L.divIcon({
          className: "",
          iconSize: [48, 48],
          html: element(
            "grid h-12 w-12 place-items-center rounded-full border-2 border-encre bg-appli font-bold text-white",
            String(nombre),
            `${nombre} fiches regroupées, agrandir`,
          ),
        });
      },
    });
    let marqueChoisie: Leaflet.Marker | null = null;
    for (const point of points) {
      const ici = point.id === choisie;
      const marque = L.marker([point.latitude, point.longitude], {
        zIndexOffset: ici ? 1000 : 0,
        icon: L.divIcon({
          className: "",
          iconSize: [48, 30],
          html: element(
            `grid h-[30px] w-12 place-items-center border-2 text-[15px] font-bold ${
              ici ? "border-encre bg-encre text-white" : COULEURS_POINTS[point.etat]
            }`,
            numero(point.id),
            `Fiche ${numero(point.id)}, ${NOMS_ETATS[point.etat]}, ${point.agent ?? "sans agent"}`,
          ),
        }),
      });
      marque.on("click", () => ouvrir(point.id));
      // Leaflet ne fait pas d'Entrée un clic.
      marque.on("keypress", (e) => {
        if ((e as Leaflet.LeafletKeyboardEvent).originalEvent.key === "Enter") ouvrir(point.id);
      });
      // La fiche ouverte reste visible : elle n'est jamais regroupée.
      if (ici) {
        marque.addTo(couche);
        marqueChoisie = marque;
      } else groupe.addLayer(marque);
      limites.extend(marque.getLatLng());
    }
    groupe.on("clusterkeypress", (e) => {
      const evenement = e as unknown as {
        originalEvent: KeyboardEvent;
        layer: Leaflet.MarkerCluster;
      };
      if (evenement.originalEvent.key === "Enter") evenement.layer.zoomToBounds();
    });
    couche.addLayer(groupe);

    if (cadre.current !== cadrage && limites.isValid()) {
      cadre.current = cadrage;
      map.fitBounds(limites, { padding: [30, 30], maxZoom: 17, animate: false });
      if (marqueChoisie) map.setView(marqueChoisie.getLatLng(), 15, { animate: false });
    }
    if (marqueChoisie) map.panInside(marqueChoisie.getLatLng(), { padding: [30, 30] });

    return () => {
      couche.remove();
    };
  }, [carte, points, zones, choisie, cadrage, adresse, router]);

  return (
    <div className="space-y-2">
      {fondAbsent ? (
        <p role="status" className="border-2 border-encre bg-probleme px-3 py-2">
          Le fond de carte ne charge pas. Les zones et les fiches restent affichées.
        </p>
      ) : null}
      {/* « isolate » : les couches de la carte ne passent pas au-dessus des menus. */}
      <div
        ref={conteneur}
        role="region"
        aria-label="Carte des fiches"
        className="isolate h-[60vh] min-h-80 border-2 border-encre font-sans pc:h-[68vh]"
      />
    </div>
  );
}

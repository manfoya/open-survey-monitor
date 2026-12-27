"use client";

import { useEffect, useRef, useState } from "react";

import type { Resultat } from "@/composants/action-en-dialogue";
import { useCarte } from "@/composants/carte-leaflet";
import { FormulaireReglage } from "@/composants/formulaire-reglage";
import { Champ } from "@/composants/ui";
import type { Zone } from "@/lib/types";

const lire = (texte: string) => (texte.trim() ? Number(texte.replace(",", ".")) : NaN);

/** Une zone : son centre posé en touchant la carte ou saisi, et son rayon. */
export function Editeur({
  zones,
  zone,
  fiches,
  lectureSeule,
  action,
}: {
  zones: Zone[];
  zone: Zone | null;
  fiches: number | null;
  lectureSeule: boolean;
  action: (donnees: FormData) => Promise<Resultat>;
}) {
  const [nom, setNom] = useState(zone?.nom ?? "");
  const [latitude, setLatitude] = useState(String(zone?.latitude ?? ""));
  const [longitude, setLongitude] = useState(String(zone?.longitude ?? ""));
  const [rayon, setRayon] = useState(String(zone?.rayon_metres ?? 500));
  const [posee, setPosee] = useState(false);
  const conteneur = useRef<HTMLDivElement>(null);
  const { carte, fondAbsent } = useCarte(conteneur);
  const cadree = useRef(false);

  useEffect(() => {
    if (!carte) return;
    const { L, map } = carte;
    const couche = L.layerGroup().addTo(map);
    const limites = L.latLngBounds([]);
    for (const autre of zones) {
      const centre = L.latLng(autre.latitude, autre.longitude);
      if (!zone || autre.id === zone.id) limites.extend(centre.toBounds(2 * autre.rayon_metres));
      if (autre.id === zone?.id) continue;
      const texte = document.createElement("span");
      texte.textContent = autre.nom;
      L.circle(centre, {
        radius: autre.rayon_metres,
        color: "#45636b",
        weight: 2,
        dashArray: "7 6",
        fillOpacity: 0.05,
        interactive: false,
      })
        .bindTooltip(texte, { permanent: true, direction: "bottom" })
        .addTo(couche);
    }
    if (!cadree.current && limites.isValid()) {
      cadree.current = true;
      map.fitBounds(limites, { padding: [30, 30], maxZoom: 16, animate: false });
    }
    return () => {
      couche.remove();
    };
  }, [carte, zones, zone]);

  useEffect(() => {
    if (!carte) return;
    const { L, map } = carte;
    const [lat, lon, metres] = [lire(latitude), lire(longitude), Number(rayon)];
    if (!(Math.abs(lat) <= 90 && Math.abs(lon) <= 180)) return;
    const couche = L.layerGroup().addTo(map);
    L.circle([lat, lon], {
      radius: metres > 0 ? metres : 1,
      color: "#0b5a66",
      weight: 3,
      fillOpacity: 0.15,
      interactive: false,
    }).addTo(couche);
    L.circleMarker([lat, lon], { radius: 5, color: "#12323a", interactive: false }).addTo(couche);
    return () => {
      couche.remove();
    };
  }, [carte, latitude, longitude, rayon]);

  useEffect(() => {
    if (!carte || lectureSeule) return;
    const { map } = carte;
    const poser = (e: { latlng: { wrap: () => { lat: number; lng: number } } }) => {
      const point = e.latlng.wrap();
      setLatitude(point.lat.toFixed(6));
      setLongitude(point.lng.toFixed(6));
      setPosee(true);
    };
    map.on("click", poser);
    return () => {
      map.off("click", poser);
    };
  }, [carte, lectureSeule]);

  return (
    <div className="space-y-3">
      {fondAbsent ? (
        <p role="status" className="border-2 border-encre bg-probleme px-3 py-2">
          Le fond de carte ne charge pas. Vous pouvez saisir la latitude et la longitude.
        </p>
      ) : null}
      {lectureSeule ? null : <p>Touchez la carte pour placer le centre de la zone.</p>}
      <div
        ref={conteneur}
        role="region"
        aria-label="Carte de la zone"
        className="isolate h-[50vh] min-h-72 border-2 border-encre font-sans"
      />
      <FormulaireReglage
        nom="Zone"
        action={action}
        recalcul={fiches}
        modifie={posee}
        lectureSeule={lectureSeule}
        surEnregistre={() => setPosee(false)}
      >
        <Champ libelle="Nom de la zone" name="nom" required value={nom} onChange={(e) => setNom(e.target.value)} />
        <div className="grid gap-3 tab:grid-cols-3">
          <Champ
            libelle="Latitude"
            name="latitude"
            inputMode="decimal"
            required
            pattern="-?\d{1,2}([.,]\d+)?"
            value={latitude}
            onChange={(e) => setLatitude(e.target.value)}
          />
          <Champ
            libelle="Longitude"
            name="longitude"
            inputMode="decimal"
            required
            pattern="-?\d{1,3}([.,]\d+)?"
            value={longitude}
            onChange={(e) => setLongitude(e.target.value)}
          />
          <Champ
            libelle="Rayon, en mètres"
            name="rayon_metres"
            type="number"
            required
            min={1}
            max={1_000_000}
            value={rayon}
            onChange={(e) => setRayon(e.target.value)}
          />
        </div>
      </FormulaireReglage>
    </div>
  );
}

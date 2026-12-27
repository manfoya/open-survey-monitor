import { nombreDeFiches } from "@/lib/format";

/** À montrer avant un changement qui recalcule toute l'enquête. */
export function AvisRecalcul({ fiches, si }: { fiches: number; si?: string }) {
  return (
    <p className="border-2 border-encre bg-probleme px-3 py-2">
      {si ? `${si}, les` : "Les"} contrôles de toutes les fiches sont recalculés (
      {nombreDeFiches(fiches)}). Les rejets faits à la main restent.
    </p>
  );
}

"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

/** Relit la page tant qu'une synchro est en attente ou en cours. */
export function Suivre() {
  const router = useRouter();
  useEffect(() => {
    const minuteur = setInterval(() => router.refresh(), 5000);
    return () => clearInterval(minuteur);
  }, [router]);
  return null;
}

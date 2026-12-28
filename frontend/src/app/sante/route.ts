import { API_URL } from "@/lib/session";

// Surveillance, sans connexion : 200 ou 503, rien d'autre.
export const dynamic = "force-dynamic";

export async function GET() {
  let status = 503;
  try {
    const reponse = await fetch(`${API_URL}/sante`, {
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    if (reponse.status === 200) status = 200;
  } catch {
    // API muette ou trop lente.
  }
  return new Response(null, { status, headers: { "Cache-Control": "no-store" } });
}

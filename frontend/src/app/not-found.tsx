import Link from "next/link";

export default function Introuvable() {
  return (
    <main className="p-4 tab:p-6">
      <h1 className="mb-3 text-3xl">Page introuvable</h1>
      <Link href="/" className="underline">
        Revenir à l&apos;accueil
      </Link>
    </main>
  );
}

/**
 * Lance la version construite (npm run build). Avec le réglage « standalone », c'est son
 * propre serveur qu'on lance, après y avoir copié les fichiers servis tels quels.
 *
 *     npm start -- --port 3000 --hostname 127.0.0.1
 */
import { cpSync, existsSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

const racine = fileURLToPath(new URL("..", import.meta.url));
const construit = join(racine, ".next", "standalone");

if (!existsSync(join(construit, "server.js"))) {
  console.error("Construisez d'abord l'interface : npm run build");
  process.exit(1);
}

const { values } = parseArgs({
  options: { port: { type: "string" }, hostname: { type: "string" } },
});

cpSync(join(racine, "public"), join(construit, "public"), { recursive: true });
cpSync(join(racine, ".next", "static"), join(construit, ".next", "static"), { recursive: true });

process.env.PORT = values.port ?? process.env.PORT ?? "3000";
// Pas la variable HOSTNAME : beaucoup de systèmes y mettent le nom de la machine.
process.env.HOSTNAME = values.hostname ?? "127.0.0.1";
await import(join(construit, "server.js"));

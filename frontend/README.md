# Interface d'Open Survey Monitor

Next.js. Le style est décrit dans `../docs/maquettes/STYLE.md`.

```sh
npm ci
npm run dev          # http://localhost:3000, API attendue sur API_URL
npm run type-check
npm run lint
npm run build
npm run test:e2e     # navigateur ; voir AGENTS.md
```

Seul le serveur Next appelle l'API : le jeton est dans un cookie `httpOnly`.

- `src/lib` : appels à l'API, session, droits.
- `src/composants` : briques communes, barre et menu.
- `src/app` : les pages.

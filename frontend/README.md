# Explanix frontend

The Next.js 16 app. The repository root [README](../README.md) and [docs/](../docs) describe the whole system.

```powershell
npm install
copy .env.example .env.local
npm run dev         # http://localhost:3000
npm run typecheck
npm run lint
npm test            # vitest
npm run build
```

Next.js 16 has breaking changes compared with earlier versions. Read `AGENTS.md` and `node_modules/next/dist/docs/` before changing routing or data-fetching code.

# PR Sentinel frontend

Next.js (App Router) + TypeScript strict + Tailwind + shadcn/ui + TanStack Query.
API calls go only through `services/api.ts`; `/api/*` is proxied to `BACKEND_URL` (default `http://localhost:8000`) at build time.

| Script | Purpose |
|---|---|
| `pnpm dev` | Dev server on :3000 |
| `pnpm build` | Production build (standalone) |
| `pnpm start` | Start the production build |
| `pnpm lint` | ESLint |
| `pnpm typecheck` | `tsc --noEmit` |
| `pnpm test` | Vitest |

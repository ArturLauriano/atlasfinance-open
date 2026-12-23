# ADR-0001: Contratos Frontend via OpenAPI (Fonte Única no Backend)

- Status: `Accepted`
- Data: `2026-02-26`

## Contexto

O projeto mantinha contratos duplicados:

- Backend: `apps/market-api/app/schemas/contracts.py`
- Frontend: `apps/frontend-shell/src/types/contracts.ts`

Isso criava risco de drift e refactor duplicado.

## Decisão

- O backend (FastAPI) é a fonte de verdade dos contratos.
- O OpenAPI é exportado para `packages/contracts/openapi/market-api.v1.json`.
- O frontend gera tipos TypeScript com `openapi-typescript` em `apps/frontend-shell/src/types/generated/openapi.ts`.
- `apps/frontend-shell/src/types/contracts.ts` permanece como facade de compatibilidade (frontend-only + aliases de tipos).

## Consequências

### Positivas

- Menos drift backend/frontend.
- Refactors de schema propagam via geração.
- CI pode detectar contratos desatualizados.

### Custos

- Passo adicional de geração em mudanças de schema.
- OpenAPI gerado precisa ser versionado/atualizado no PR.

## Fluxo operacional

```powershell
apps/market-api/.venv/Scripts/python.exe apps/market-api/scripts/export_openapi.py
cd apps/frontend-shell
npm run generate:types
```

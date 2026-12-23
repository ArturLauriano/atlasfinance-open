# Contracts

Contratos compartilhados entre backend e frontend via OpenAPI.

## Fonte de verdade

- Backend (`FastAPI`): schemas Pydantic em `apps/market-api/app/schemas/contracts.py`
- Artefato gerado: `packages/contracts/openapi/market-api.v1.json`
- Tipos frontend gerados: `apps/frontend-shell/src/types/generated/openapi.ts`
- Facade compativel: `apps/frontend-shell/src/types/contracts.ts`

## Fluxo de geracao

1. Exportar OpenAPI do backend:
   - `apps/market-api/.venv/Scripts/python.exe apps/market-api/scripts/export_openapi.py`
2. Gerar tipos TypeScript no frontend:
   - `cd apps/frontend-shell`
   - `npm run generate:types`

## Regras

- Nao editar manualmente `apps/frontend-shell/src/types/generated/openapi.ts`
- Mudancas de contrato devem partir do backend e regenerar os tipos

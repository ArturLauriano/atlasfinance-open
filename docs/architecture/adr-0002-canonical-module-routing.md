# ADR-0002: Roteamento Canônico por `module_id`

- Status: `Accepted`
- Data: `2026-02-26`

## Contexto

Havia duplicação de aliases e lógica de roteamento:

- Backend resolvia aliases em `command_engine` / `module_registry`.
- Frontend repetia aliases e fazia `switch` em `App.tsx`.

Isso permitia inconsistência entre o que o backend resolvia e o que o frontend renderizava.

## Decisão

- Aliases ficam centralizados no backend.
- Backend retorna `module_id` canônico em parse/execute.
- Frontend renderiza exclusivamente por `module_id` via registry (`componentByModuleId`).
- Frontend normaliza aliases legados salvos no `localStorage` para manter compatibilidade.

## Consequências

### Positivas

- Uma única fonte de verdade para aliases.
- Menor risco de navegação quebrada em novos comandos.
- Frontend mais simples (lookup por mapa, sem `switch` de alias).

### Custos

- Mudanças de módulo exigem atualização do registry canônico no frontend.
- Migração inicial de estado persistido (localStorage) foi necessária.

## Implementação (referências)

- Backend: `apps/market-api/app/services/module_registry.py`
- Backend: `apps/market-api/app/services/command_engine.py`
- Frontend: `apps/frontend-shell/src/modules/registry.tsx`
- Frontend: `apps/frontend-shell/src/modules/moduleIds.ts`
- Frontend: `apps/frontend-shell/src/store/appStore.ts`

# Architecture Notes

Este diretório consolida decisões arquiteturais da trilha de hardening.

## Objetivos da trilha

- Reduzir risco de drift entre backend e frontend.
- Padronizar bootstrap/config/erros/observabilidade.
- Melhorar robustez de conectores externos e persistência local.
- Evoluir sem quebra de compatibilidade na API `/api/v1`.

## Estado consolidado

- Contratos frontend gerados a partir do OpenAPI do backend.
- `module_id` canônico como chave de roteamento no frontend.
- App factory no backend (`create_app`) com CORS validado por settings.
- Middleware de `X-Request-ID` + envelope de erro padronizado.
- Camada HTTP compartilhada para conectores (retry/timeout/log).
- Repositório de portfólio com escrita atômica e lock.

## Referências

- `docs/architecture/adr-0001-openapi-contracts.md`
- `docs/architecture/adr-0002-canonical-module-routing.md`

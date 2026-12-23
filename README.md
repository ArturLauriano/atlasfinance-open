# AtlasFinance

**Uma estação de trabalho para análise de mercados financeiros.**

AtlasFinance é um projeto pessoal de Artur Lauriano, desenvolvido para explorar a aplicação de tecnologia à análise de investimentos e mercados financeiros.

AtlasFinance reúne cotações, renda fixa, notícias, dados macroeconômicos, gráficos e análise de carteiras em uma interface modular. Uma barra de comandos permite navegar rapidamente entre ferramentas e organizar painéis de acordo com o fluxo de trabalho.

## Demonstração da interface

Capturas da interface real do AtlasFinance, com valores, títulos e notícias **exclusivamente sintéticos**. Não representam cotações, notícias, carteiras ou investimentos reais.

![Workspace AtlasFinance com dados sintéticos](docs/screenshots/01-workspace.png)

*Workspace modular, com gráficos, mercados, renda fixa e notícias.*

![Detalhe e histórico de preço de bond fictício](docs/screenshots/06-bond-pricing.png)

*Renda fixa: detalhe de um título demonstrativo, yield, preço e histórico.*

![Gráfico interativo com dados sintéticos](docs/screenshots/04-chart.png)

![Monitor de mercados com dados sintéticos](docs/screenshots/02-markets.png)

<details>
<summary>Outras telas de demonstração</summary>

![Screener de títulos fictícios](docs/screenshots/03-fixed-income.png)

![Notícias fictícias com vídeo externo desativado](docs/screenshots/05-news.png)

</details>

## Funcionalidades

| Módulo | O que faz |
| --- | --- |
| `market` | Índices globais, commodities, maiores movimentos e curvas de juros |
| `fixed-income` | Busca de bonds, filtros por emissor, detalhes, watchlist e histórico de preços e yields |
| `grafico` | Séries históricas, gráficos comparativos, retornos e atualizações quando suportadas |
| `fred` | Consulta e comparação de séries macroeconômicas do FRED |
| `news` | Notícias de mercado, filtros e visualização rápida |
| `simulador` | Simulação histórica de carteiras, benchmarks, estatísticas e exportação PDF |
| `comparador` | Comparação de ativos e carteiras |
| `painel` | Painéis personalizáveis com widgets interligados |
| `help` | Comandos e funcionalidades disponíveis |

A disponibilidade, cobertura e atraso das informações dependem dos provedores. Os módulos de renda fixa, gráficos e macroeconomia estão em beta.

## Arquitetura

- **Frontend:** React, TypeScript e Vite; Zustand, Recharts e Lightweight Charts.
- **Backend:** Python 3.11+, FastAPI, Pandas e NumPy. API versionada em `/api/v1`.
- **Contratos:** OpenAPI gerado a partir do backend e tipos TypeScript sincronizados.
- **Persistência:** arquivos locais para carteiras e painéis; não é uma plataforma multiusuário autenticada.
- **Execução:** imagem Docker para uso local; blueprint Render sem deploy automático. Não exponha a instalação sem autenticação e controles de acesso.

```text
apps/
  frontend-shell/       Interface web
  market-api/           API, conectores, análise e testes
packages/
  contracts/            Contrato OpenAPI compartilhado
docs/
  architecture/         Decisões de arquitetura
```

## Desenvolvimento local

Pré-requisitos: Python 3.11+, Node.js 20+ e npm.

**Backend** (em um terminal):

```bash
cd apps/market-api
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8010
```

**Frontend** (em outro terminal):

```bash
cd apps/frontend-shell
npm ci
npm run dev
```

Abra http://localhost:5173. O Vite encaminha chamadas de `/api` ao backend na porta 8010. No Windows também é possível usar `start_dev.ps1` após instalar as dependências.

### Configuração

O código pode ser executado sem chaves; por padrão, todos os módulos que consultam provedores externos estão **desativados**, e vídeo externo não é carregado. As capturas acima usam fixtures fictícias.

Somente depois de obter autorização de todos os provedores envolvidos, habilite localmente os grupos necessários em `ATLAS_ENABLED_DATA_MODULES` (valores: `assets,chart,fred,quotes,fixed-income,news,simulator,comparator`). Cada grupo pode recorrer a mais de um provedor. Não use chaves compartilhadas, não redistribua resultados sem autorização e respeite requisitos de cache. Por padrão, nenhum módulo está autorizado. Para FRED use apenas a API oficial, com chave individual e sem cache dos resultados.


Crie `apps/market-api/.env` usando [o arquivo de exemplo](apps/market-api/.env.example). Chaves, tokens e cookies devem permanecer apenas no ambiente local ou no gerenciador de segredos do serviço de hospedagem.

| Configuração | Finalidade |
| --- | --- |
| `ATLAS_ENABLED_DATA_MODULES` | Grupos de dados expressamente autorizados; vazio por padrão |
| `FRED_API_KEY` | Acesso às séries macroeconômicas com chave individual |
| `VITE_ENABLE_EXTERNAL_MEDIA` | Carregar vídeo externo (false por padrão) |
| `FINRA_*` | Configuração do provedor de dados de renda fixa |
| `ALPACA_*` | Dados de mercado para ações e ETFs |
| `BAHA_*` | Configuração opcional para sugestões de busca |
| `CORS_ALLOWED_ORIGINS` | Origens autorizadas da interface |
| `CHART_MODULE_ENABLED` | Ativação do módulo de gráficos |
| `ATLAS_FUND_CATALOG_PATH` | Catálogo local opcional de fundos, com colunas `FundName` e `Isin` |

O catálogo local não é obrigatório; na ausência dele, a busca só usa os conectores quando o grupo estiver expressamente habilitado. Use somente dados cuja divulgação seja autorizada. O sistema não lê nem divulga taxas privadas do catálogo. Alguns provedores exigem conta, chave ou licença própria.

## Validação

```bash
cd apps/market-api
pytest -q
cd ../..
python apps/market-api/scripts/export_openapi.py
cd apps/frontend-shell
npm run generate:types
npm run typecheck
npm run build
```

Após mudanças em schemas ou rotas, exporte o OpenAPI antes de regenerar os tipos. O pipeline de CI valida testes, contratos, TypeScript e build.

## Docker

```bash
docker build -t atlasfinance .
docker run --rm -p 127.0.0.1:10000:10000 atlasfinance
```

Interface: http://localhost:10000 · Saúde da API: http://localhost:10000/api/v1/health · Documentação: http://localhost:10000/docs

## Documentação técnica

- [Decisões de arquitetura](docs/architecture/README.md)
- [Backend](apps/market-api/README.md)
- [Frontend](apps/frontend-shell/README.md)
- [Contrato OpenAPI](packages/contracts/openapi/market-api.v1.json)

## Dados e responsabilidade

AtlasFinance é uma ferramenta de pesquisa e análise. Não realiza ordens de negociação nem oferece recomendação de investimentos. Resultados históricos e simulações não garantem desempenho futuro. Dados de terceiros estão sujeitos às condições e licenças de seus respectivos provedores; este repositório não concede direitos de redistribuição sobre esses dados.

## Licença

O código autoral do AtlasFinance é disponibilizado sob a [licença MIT](LICENSE), © 2026 Artur Lauriano. Software, marcas, APIs e dados de terceiros permanecem sujeitos às respectivas licenças. Consulte [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). A publicação deste código-fonte não concede licença de redistribuição de notícias ou dados financeiros nem implica autorização para hospedar um serviço público com dados ao vivo.

A persistência local de carteiras e painéis não tem autenticação ou isolamento multiusuário. Execute localmente; implemente controles de acesso antes de qualquer deploy público. As capturas desta apresentação usam somente dados de demonstração.

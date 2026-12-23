# Market API

Backend FastAPI do AtlasFinance.

## Rodar local

```powershell
cd apps/market-api
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8010
```

Para desenvolvimento + testes:

```powershell
pip install -r requirements-dev.txt
```

### Variaveis de ambiente (Alpaca)

Para habilitar dados de acoes/ETFs via Alpaca, crie `apps/market-api/.env` com base em `apps/market-api/.env.example`:

```env
APP_ENV=dev
CORS_ALLOWED_ORIGINS=http://127.0.0.1:5173,http://localhost:5173
CORS_ALLOW_CREDENTIALS=false

ALPACA_API_KEY_ID=...
ALPACA_API_SECRET_KEY=...
ALPACA_TRADING_BASE_URL=https://paper-api.alpaca.markets
ALPACA_DATA_BASE_URL=https://data.alpaca.markets
ALPACA_DEFAULT_FEED=delayed_sip
```

### Variaveis de ambiente (Baha para fallback no grafico)

Para habilitar sugestoes Baha no endpoint `/api/v1/chart/search`, adicione no `apps/market-api/.env`:

```env
BAHA_BASE_URL=https://www.baha.com
BAHA_SUGGEST_COOKIE=<cookie completo da sessao autenticada>
BAHA_SUGGEST_CULTURE=en-Inter
BAHA_TIMEOUT_SECONDS=20
```

Observacoes:
- O cookie pode expirar; quando isso ocorrer a busca Baha degrada silenciosamente e os outros providers continuam ativos.
- O backend nao loga o valor do cookie.
- `CORS_ALLOWED_ORIGINS` aceita CSV (ou lista JSON) e nao pode usar `*` quando `CORS_ALLOW_CREDENTIALS=true`.

## Endpoints principais

- `GET /api/v1/health`
- `GET /api/v1/modules`
- `POST /api/v1/commands/parse`
- `POST /api/v1/commands/execute`
- `GET /api/v1/quotes/indices?region=global|americas|europeandafrica|asiapacific`
- `GET /api/v1/help/faq`
- `GET /api/v1/news/headlines`
- `POST /api/v1/simulator/run`
- `POST /api/v1/comparator/run`

## Testes

```powershell
pytest -q
```



**Release independente:** módulos que acessam dados externos começam desativados. Consulte [configuração e termos](../../README.md#configuração) antes de habilitá-los. Não use uma instalação pública sem autenticação.

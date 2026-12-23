# Frontend Shell

Interface React + Vite do AtlasFinance, com barra de comandos.

## Rodar local

```powershell
cd apps/frontend-shell
npm ci
npm run dev
```

Por padrão, o frontend proxy para `http://127.0.0.1:8010` em `/api`.



**Release independente:** módulos que acessam dados externos começam desativados. Consulte [configuração e termos](../../README.md#configuração) antes de habilitá-los. Não use uma instalação pública sem autenticação.

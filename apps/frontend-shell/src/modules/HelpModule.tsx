import { useEffect, useMemo, useState } from "react";

import { getHelpFaq } from "../api/services";
import type { HelpFaqResponse, HelpFunctionItem } from "../types/contracts";

function normalizeText(value: unknown): string {
  return String(value ?? "")
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "");
}

function matchesQuery(parts: Array<string | null | undefined>, query: string): boolean {
  if (!query) return true;
  const needle = normalizeText(query);
  return parts.some((part) => normalizeText(part).includes(needle));
}

function renderFunctionItem(item: HelpFunctionItem) {
  return (
    <article key={item.name} className="help-command-card card">
      <div className="help-command-top">
        <code>{item.name}</code>
      </div>
      <p>{item.description}</p>
      {item.aliases.length > 0 && (
        <div className="help-command-aliases">
          {item.aliases.map((alias) => (
            <span key={`${item.name}-${alias}`} className="help-tag">
              {alias}
            </span>
          ))}
        </div>
      )}
    </article>
  );
}

export function HelpModule() {
  const [data, setData] = useState<HelpFaqResponse | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    getHelpFaq()
      .then(setData)
      .catch((err) => setError(String(err)));
  }, []);

  const filteredFunctions = useMemo(() => {
    if (!data) return [];
    const q = query.trim();
    if (!q) return data.functions;
    return data.functions.filter((item) => matchesQuery([item.name, item.description, ...(item.aliases ?? [])], q));
  }, [data, query]);

  if (error) return <p className="error-text">{error}</p>;
  if (!data) return <p>Carregando help...</p>;

  return (
    <section className="help-shell">
      <div className="help-hero card">
        <div>
          <h2>{data.title}</h2>
          {data.subtitle && <p className="muted-text">{data.subtitle}</p>}
          <div className="help-meta muted-text">
            {filteredFunctions.length} funcoes disponiveis | atualizado em {new Date(data.updated_at).toLocaleString()}
          </div>
        </div>
        <div className="help-search-wrap">
          <label className="form-label" htmlFor="help-search">
            <span>Buscar funcao</span>
            <input
              id="help-search"
              className="text-input"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="ex.: news, painel, grafico"
            />
          </label>
        </div>
      </div>

      <section className="help-block">
        <div className="help-block-head">
          <h3>Funcoes disponiveis</h3>
          <p className="muted-text">Digite o nome da funcao na command bar para abrir o modulo correspondente.</p>
        </div>
        {filteredFunctions.length > 0 ? (
          <div className="help-command-grid">{filteredFunctions.map(renderFunctionItem)}</div>
        ) : (
          <article className="help-command-card card">
            <p>Nenhuma funcao encontrada para a busca atual.</p>
          </article>
        )}
      </section>
    </section>
  );
}

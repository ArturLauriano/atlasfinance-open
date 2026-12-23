import { QuotesModule } from "./QuotesModule";

export function MarketModule() {
  return (
    <section className="market-shell">
      <div className="quotes-wei-head">
        <div>
          <h2>Market</h2>
          <p className="muted-text">Cotacoes globais, commodities, market movers e bonds.</p>
        </div>
      </div>
      <div className="market-shell-body">
        <QuotesModule />
      </div>
    </section>
  );
}

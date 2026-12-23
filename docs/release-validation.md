# Independent source release validation

- Based on reviewed private main commit 801b94b810702d5d80a61e7870505ca832a34c07.
- MIT is applied to original AtlasFinance code; third-party notices are separate.
- External data modules and embedded external video default to disabled; FRED application caching removed.
- Backend tests, OpenAPI generation, frontend typecheck/build and actual browser rendering with synthetic-only fixtures completed during candidate creation.
- No provider calls during screenshot rendering; browser external requests blocked. The screenshots were visually illustrative fictional data, not vendor feeds.
- The original Git history, data caches, ROA CSV, private settings, stored portfolios/panels, logs, dependency binaries and build outputs are not included.
- A pattern-based secret scan was run on candidate textual source; this is not a guarantee against unknown secrets.
- A source ZIP is not a certification for redistribution of compiled product/container or any hosted market data. Review prebuilt dependency notices, provider agreements and authentication before deploying publicly.

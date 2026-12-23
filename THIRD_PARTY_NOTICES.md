# Third-party notices

The MIT license in the root covers the original AtlasFinance source code only.
Third-party software, trademarks, market data, news, and API access retain their respective licenses and terms. No authorization to redistribute market data or news is granted here.

## Bundled frontend dependencies

- **TradingView Lightweight Charts v4.2.3:** Apache-2.0. See [LICENSE](docs/licenses/TradingView-Lightweight-Charts-LICENSE.txt) and [NOTICE](docs/licenses/TradingView-Lightweight-Charts-NOTICE.txt); attribution and a TradingView link are shown in the application.
- **Plotly.js v2.30.0:** MIT. [Upstream license](docs/licenses/Plotly-LICENSE.txt), [official npm package](https://www.npmjs.com/package/plotly.js-dist-min/v/2.30.0). The source no longer vendors a minified Plotly bundle; the npm dependency is pinned. Before distributing an executable/browser bundle or container, review notices of dependencies inside Plotly's official prebuilt distribution as well as those listed in our generated npm dependency inventory.
- Other installed frontend packages retain their own licenses. See [the generated runtime dependency inventory](docs/licenses/npm-runtime-licenses.json) and [license texts](docs/licenses/npm-runtime/).

## Python dependencies

See the [resolved dependency metadata](docs/licenses/python-resolved-licenses.json). Python dependencies are not redistributed in this source archive. In particular, [fpdf2](https://pypi.org/project/fpdf2/) uses LGPL-3.0-only in its current release. Distribution of a built Docker image or executable requires the applicable license notices, source and other LGPL obligations. The source archive is not a binary-distribution compliance certification.

## Data-provider terms

- [FRED API terms](https://fred.stlouisfed.org/legal/terms/) — API access is optional, uses an individual key, and storage/caching of FRED content is disabled.
- [FINRA API terms](https://developer.finra.org/finra-api-terms-service)
- [Alpaca redistribution policies](https://alpaca.markets/support/redistribute-alpaca-api)
- [Baha terms](https://www.baha.com/companyinfo/termsOfUse/2)
- Financial Times and Dow Jones content are not bundled. Access and redistribution must be separately authorized.

All live-data routes and embedded external video are disabled by default. An operator must review the applicable providers' agreements before enabling a module, including limits on caching, access, display, redistribution and professional/commercial use. This project includes no provider credentials, real portfolios, employer data, or cached market data. README screenshots contain fictional values and headlines only.

This notice file is informational and is not an expanded license for third-party works.

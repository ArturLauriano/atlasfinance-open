from __future__ import annotations

from app.services.connectors.ft_bonds_connector import parse_bond_curve_payload, parse_bond_yield_table_html
from app.services.connectors.ft_commodities_connector import parse_commodities_sections
from app.services.connectors.ft_market_movers_connector import parse_market_mover_sets, parse_market_movers_table


def test_parse_commodities_sections_extracts_three_tabs():
    html = """
    <div class="mod-module__header--tabbed">
      <button class="mod-ui-tab mod-ui-tab__module-header" aria-controls="energy-panel">Energy</button>
      <button class="mod-ui-tab mod-ui-tab__module-header" aria-controls="metals-panel">Metals</button>
      <button class="mod-ui-tab mod-ui-tab__module-header" aria-controls="agricultureandlumber-panel">Agriculture & lumber</button>
    </div>
    <div id="energy-panel" class="mod-ui-tab-content">
      <table><tbody>
        <tr>
          <td><a href="/data/commodities/tearsheet/summary?c=RBOB+Gasoline">RBOB Gasoline</a><div class="mod-disclaimer">As of Feb 20 2026 01:32 GMT.</div></td>
          <td>2.02<br><span class="mod-format__currency">USD</span></td>
          <td><span class="mod-format--pos"><span class="mod-format--pp-sn-color">+0.0087</span><br/>+0.43%</span></td>
          <td></td>
          <td class="mod-ui-table__range-cell">
            <div class="mod-ui-range-bar__container__bar"><div class="mod-ui-range-bar__indicator" style="left:47%"></div></div>
            <span class="mod-ui-range-bar__container__label--lo"><span class="mod-ui-range-bar__container__value">1.67</span><span>Jan 05 2026</span></span>
            <span class="mod-ui-range-bar__container__label--hi"><span class="mod-ui-range-bar__container__value">2.41</span><span>Jun 23 2025</span></span>
          </td>
        </tr>
      </tbody></table>
    </div>
    <div id="metals-panel" class="mod-ui-tab-content">
      <table><tbody>
        <tr>
          <td><a href="/data/commodities/tearsheet/summary?c=Copper">Copper</a></td>
          <td>5.73<br><span class="mod-format__currency">USD</span></td>
          <td><span class="mod-format--neg"><span class="mod-format--pp-sn-color">-0.05</span><br/>-0.87%</span></td>
          <td></td>
          <td class="mod-ui-table__range-cell">
            <span class="mod-ui-range-bar__container__label--lo"><span class="mod-ui-range-bar__container__value">4.10</span><span>Apr 08 2025</span></span>
            <span class="mod-ui-range-bar__container__label--hi"><span class="mod-ui-range-bar__container__value">6.51</span><span>Jan 29 2026</span></span>
          </td>
        </tr>
      </tbody></table>
    </div>
    <div id="agricultureandlumber-panel" class="mod-ui-tab-content">
      <table><tbody>
        <tr>
          <td><a href="/data/commodities/tearsheet/summary?c=Orange+Juice">Orange Juice</a></td>
          <td>188.00<br><span class="mod-format__currency">USc</span></td>
          <td><span class="mod-format--pos"><span class="mod-format--pp-sn-color">+0.70</span><br/>+0.37%</span></td>
          <td></td>
          <td class="mod-ui-table__range-cell">
            <span class="mod-ui-range-bar__container__label--lo"><span class="mod-ui-range-bar__container__value">132.50</span><span>Nov 24 2025</span></span>
            <span class="mod-ui-range-bar__container__label--hi"><span class="mod-ui-range-bar__container__value">358.35</span><span>Feb 19 2025</span></span>
          </td>
        </tr>
      </tbody></table>
    </div>
    """

    sections = parse_commodities_sections(html)
    assert len(sections) == 3
    assert sections[0]["title"] == "Energy"
    assert len(sections[0]["rows"]) == 1
    first = sections[0]["rows"][0]
    assert first["commodity"] == "RBOB Gasoline"
    assert first["direction"] == "pos"
    assert first["position_52w_pct"] == 47.0


def test_parse_market_movers_set_and_rows():
    sets_html = """
    <select class="mod-equities-market-movers__controls__select--rankingset">
      <option value="SP500">United States</option>
      <option value="LondonStockExchange">United Kingdom</option>
    </select>
    """
    sets = parse_market_mover_sets(sets_html)
    assert len(sets) == 2
    assert sets[0]["value"] == "SP500"

    table_html = """
    <table><tbody>
      <tr>
        <td><a href="//markets.ft.com/data/equities/tearsheet/summary?s=OMC:NYQ">Omnicom Group Inc</a><span class="mod-ui-table__cell__disclaimer">OMC:NYQ</span></td>
        <td>80.94<br><span class="mod-format__currency">USD</span></td>
        <td><span class="mod-format--pos"><span class="mod-format--pp-sn-color">+10.78</span><br/>+15.36%</span></td>
        <td>14.54m</td>
        <td><a href="//markets.ft.com/data/equities/tearsheet/charts?s=OMC:NYQ">chart</a></td>
      </tr>
      <tr>
        <td><a href="//markets.ft.com/data/equities/tearsheet/summary?s=EPAM:NYQ">Epam Systems Inc</a><span class="mod-ui-table__cell__disclaimer">EPAM:NYQ</span></td>
        <td>139.16<br><span class="mod-format__currency">USD</span></td>
        <td><span class="mod-format--neg"><span class="mod-format--pp-sn-color">-28.53</span><br/>-17.01%</span></td>
        <td>5.42m</td>
        <td><a href="//markets.ft.com/data/equities/tearsheet/charts?s=EPAM:NYQ">chart</a></td>
      </tr>
    </tbody></table>
    """
    rows = parse_market_movers_table(table_html)
    assert len(rows) == 2
    assert rows[0]["symbol"] == "OMC:NYQ"
    assert rows[0]["direction"] == "pos"
    assert rows[1]["direction"] == "neg"


def test_parse_bonds_curve_and_table():
    payload = {
        "categories": ["1M", "3M", "10Y"],
        "latest": [3.67, 3.68, 4.07],
        "oneWeek": [3.70, 3.69, 4.14],
        "oneMonth": [3.66, 3.64, 4.27],
    }
    curve = parse_bond_curve_payload(payload)
    assert curve["categories"] == ["1M", "3M", "10Y"]
    assert curve["latest"][2] == 4.07
    assert curve["one_week"][0] == 3.70

    table_html = """
    <tbody>
      <tr>
        <td class="mod-ui-table__cell--text"><span class="mod-ui-hide-xsmall">1 Month</span><span class="mod-ui-hide-small-above">1M</span></td>
        <td>3.68%</td>
        <td>0.00</td>
        <td>3.85%</td>
        <td>3.86%</td>
      </tr>
    </tbody>
    """
    rows = parse_bond_yield_table_html(table_html)
    assert len(rows) == 1
    assert rows[0]["maturity"] == "1 Month"
    assert rows[0]["current"] == "3.68%"

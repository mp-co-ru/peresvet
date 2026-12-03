import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DASHBOARD_PATH = ROOT / "src/grafana/tags/Теги.json"


def _parts():
    dashboard = json.loads(DASHBOARD_PATH.read_text(encoding="utf-8"))
    options = dashboard["panels"][0]["options"]
    return options["html"], options["css"], options["onRender"]


def test_sidebar_splitter_matches_configurator_grip_and_can_collapse():
    html, css, javascript = _parts()

    assert 'id="layoutSplitter"' in html
    assert "Двойной щелчок скрывает или показывает панель." in html
    assert "flex: 0 0 var(--splitterW);" in css
    assert "width: 2px;" in css
    assert "width: 16px;\n  height: 28px;" in css
    assert 'content: "⋮"' not in css
    assert '#tagChartsRoot[data-sidebar="collapsed"] .sidebar{' in css
    assert "flex: 0 0 0px;" in css
    assert "readSidebarCollapsed" in javascript
    assert "applySidebarCollapsed(readSidebarCollapsed())" in javascript
    assert "applySidebarCollapsed(false)" not in javascript
    assert 'sp.addEventListener("dblclick"' in javascript
    assert 'if (ev.key !== "Enter" && ev.key !== " ") return;' in javascript


def test_widget_add_buttons_are_compact():
    _html, css, _javascript = _parts()
    assert ".widgetAddBtn{\n  flex: 0 0 auto;\n  width: 34px;\n  height: 34px;" in css
    assert ".widgetAddBtn__icon{\n  width: 18px;\n  height: 18px;" in css


def test_sidebar_cards_are_rounded_and_resize_grid_is_finer():
    _html, css, javascript = _parts()

    assert ".sidebar details.panel.palette{\n  border-radius: var(--radius);" in css
    assert "--gridRow: 44px;" in css
    assert "grid-template-columns: repeat(48, 1fr);" in css
    assert "const GRID_COLS = 48;" in javascript
    assert "const GRID_MIN_H = 4;" in javascript
    assert "const LAYOUT_GRID = 2;" in javascript
    assert "expandLegacyLayoutRow" in javascript
    assert "if (migrated) saveLayout(out);" in javascript
    assert "grid: LAYOUT_GRID" in javascript


def test_value_cards_show_value_time_then_path_and_description():
    _html, css, javascript = _parts()

    assert "tagValueCard__valueRow" in javascript
    assert "tagValueCard__path" in javascript
    assert "formatTagPathArrow(info, id)" in javascript
    assert 'lab.textContent = "Теги"' not in javascript
    assert "const showChips = !isValueWidget(item);" in javascript
    assert 'class="tagValueCard__name"' in javascript
    assert "data-remove-tag" in javascript
    assert ".tagValueCard__path,\n.tagValueCard__desc{" in css
    assert "font-size: 10px;\n  font-weight: 600;\n  line-height: 1.35;" in css
    name_at = javascript.index('class="tagValueCard__name"')
    value_at = javascript.index('class="tagValueCard__value"')
    time_at = javascript.index('class="tagValueCard__time')
    path_at = javascript.index('class="tagValueCard__path')
    desc_at = javascript.index('class="tagValueCard__desc')
    assert name_at < value_at < time_at < path_at < desc_at


def test_tag_buttons_replace_the_chart_legend():
    _html, css, javascript = _parts()

    assert "data-chart-legend" not in javascript
    assert "tagChartLegend" not in javascript
    assert "Скрыть теги" not in javascript
    assert "Показать теги" not in javascript
    assert 'menuItemTags.textContent = "Поиск"' in javascript
    assert 'wrap.setAttribute("data-tag-search"' in javascript
    assert '.dashWidget[data-tag-search="collapsed"] .tagPicker__searchRow' in css
    assert ".tagChartToolbar" not in css.split("data-tag-search")[1][:240]
    assert "formatTagPathArrow" in javascript
    assert '.join(" -> ")' in javascript
    assert "formatTagButtonTooltip" in javascript
    assert 'chip.title = formatTagButtonTooltip(info, id)' in javascript
    assert 'class="tagSwatch"' in javascript
    assert "CHART_COLORS[idx % CHART_COLORS.length]" in javascript

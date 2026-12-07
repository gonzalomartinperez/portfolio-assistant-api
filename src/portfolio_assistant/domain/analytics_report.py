"""Aggregate observations; they do not establish visitor identity or attention."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from portfolio_assistant.domain.analytics_interactions import (
    REGIONS,
    SHELL_REGIONS,
    Region,
    Viewport,
)

if TYPE_CHECKING:
    from datetime import date, datetime

    from portfolio_assistant.domain.analytics import EventName, Section, Target
    from portfolio_assistant.domain.analytics_periods import CalendarWindow, Period


@dataclass(frozen=True)
class AnalyticsQuery:
    """Validated filters for a product analytics report."""

    period: Period = "month"
    offset: int = 0
    section: Section = "home"
    region_id: Region = "home-featured"
    viewport: Viewport = "desktop"
    locale: Literal["all", "en", "es"] = "all"

    def __post_init__(self) -> None:
        """Reject a query with an unknown period, offset, section, region, viewport or locale."""
        if (
            self.period not in ("day", "week", "month")
            or type(self.offset) is not int
            or not 0 <= self.offset <= 2
            or self.section not in REGIONS
            or self.region_id not in REGIONS[self.section] | SHELL_REGIONS
            or self.viewport not in ("mobile", "tablet", "desktop")
            or self.locale not in ("all", "en", "es")
        ):
            raise ValueError("invalid_analytics_query")


@dataclass(frozen=True)
class ActivityTotals:
    """Total page views, public clicks and section exposures in a window."""

    page_views: int
    public_clicks: int
    section_exposures: int


@dataclass(frozen=True)
class DailyViews:
    """Page views counted on one day."""

    day: date
    count: int


@dataclass(frozen=True)
class CountryViews:
    """Page views attributed to one country."""

    country: str
    count: int


@dataclass(frozen=True)
class SectionActivity:
    """Page views, clicks and exposures of one section."""

    section: Section
    page_views: int
    public_clicks: int
    section_exposures: int


@dataclass(frozen=True)
class RegionActivity:
    """Public clicks and section exposures of one layout region."""

    region_id: Region
    public_clicks: int
    section_exposures: int


@dataclass(frozen=True)
class HeatmapCell:
    """One cell of the click heatmap with its count."""

    x: int
    y: int
    count: int


@dataclass(frozen=True)
class SemanticActivity:
    """Count of one semantic event for a section, locale and target."""

    event_name: EventName
    section: Section
    locale: Literal["en", "es"]
    target: Target | None
    count: int


@dataclass(frozen=True)
class ProductReport:
    """Product analytics report for one calendar window."""

    window: CalendarWindow
    generated_at: datetime
    first_observed_at: datetime | None
    last_observed_at: datetime | None
    totals: ActivityTotals
    daily: tuple[DailyViews, ...]
    countries: tuple[CountryViews, ...]
    sections: tuple[SectionActivity, ...]
    regions: tuple[RegionActivity, ...]
    cells: tuple[HeatmapCell, ...]
    actions: tuple[SemanticActivity, ...]
    selected_region_exposures: int
    suppressed_cell_clicks: int

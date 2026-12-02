"""Stakeholder mapping and relationship intelligence.

Produces a power and sentiment grid, coverage gaps, and specific relationship plays.
The grid is the classic influence by sentiment map that every enterprise seller and
CSM draws on a whiteboard, made computable so it can be kept current automatically.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..util.clock import days_between

INFLUENCE = {"c_level": 5, "executive": 5, "sponsor": 5, "vp": 4, "director": 4, "manager": 3, "lead": 2, "user": 1}
SENTIMENT = {"champion": 2, "positive": 1, "neutral": 0, "negative": -1, "detractor": -2}


@dataclass
class Stakeholder:
    name: str
    role: str
    level: str
    sentiment: str
    influence: int
    last_contact: str | None = None
    days_since_contact: int | None = None
    quadrant: str = ""
    notes: str = ""


@dataclass
class StakeholderMap:
    account_id: str
    people: list[Stakeholder] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    plays: list[str] = field(default_factory=list)
    coverage_score: float = 0.0

    def by_quadrant(self) -> dict[str, list[Stakeholder]]:
        out: dict[str, list[Stakeholder]] = {}
        for p in self.people:
            out.setdefault(p.quadrant, []).append(p)
        return out

    def render(self) -> str:
        lines = [f"Stakeholder coverage {self.coverage_score:.0f} of 100"]
        for quadrant, people in self.by_quadrant().items():
            lines.append(f"  {quadrant}: " + ", ".join(f"{p.name} ({p.role})" for p in people))
        for gap in self.gaps:
            lines.append(f"  gap: {gap}")
        for play in self.plays:
            lines.append(f"  play: {play}")
        return "\n".join(lines)


def build_stakeholder_map(account: dict[str, Any]) -> StakeholderMap:
    raw = account.get("stakeholders") or []
    people: list[Stakeholder] = []

    for p in raw:
        level = str(p.get("level", "user")).lower()
        sentiment = str(p.get("sentiment", "neutral")).lower()
        influence = INFLUENCE.get(level, 2)
        last = p.get("last_contact")
        days = days_between(last) if last else None
        people.append(
            Stakeholder(
                name=str(p.get("name", "unnamed")),
                role=str(p.get("role", "unknown")),
                level=level,
                sentiment=sentiment,
                influence=influence,
                last_contact=last,
                days_since_contact=days,
                quadrant=_quadrant(influence, SENTIMENT.get(sentiment, 0)),
                notes=str(p.get("notes", "")),
            )
        )

    gaps, plays = [], []
    high_influence = [p for p in people if p.influence >= 4]
    champions = [p for p in people if p.sentiment == "champion"]
    blockers = [p for p in people if p.sentiment in ("negative", "detractor")]

    if not high_influence:
        gaps.append("no relationship above director level")
        plays.append("Ask your strongest contact for a warm introduction to their leadership, "
                     "anchored on a business outcome rather than a product update.")
    if not champions:
        gaps.append("no identified champion")
        plays.append("Identify the person who gains most from your success and invest in making "
                     "them visibly successful internally.")
    if len(champions) == 1:
        gaps.append("single point of relationship failure")
        plays.append(f"Develop a second advocate outside {champions[0].role}'s function within 60 days.")
    for b in blockers:
        if b.influence >= 4:
            gaps.append(f"influential detractor: {b.name} ({b.role})")
            plays.append(f"Meet {b.name} directly and ask what would have to be true for them to "
                         "support this. Detractors with influence rarely change through a third party.")
    stale = [p for p in people if p.days_since_contact and p.days_since_contact > 90 and p.influence >= 4]
    for p in stale:
        plays.append(f"Re-engage {p.name} ({p.role}), {p.days_since_contact} days since last contact.")

    coverage = _coverage_score(people)
    return StakeholderMap(
        account_id=str(account.get("account_id") or account.get("id") or "unknown"),
        people=people, gaps=gaps, plays=plays, coverage_score=coverage,
    )


def _quadrant(influence: int, sentiment: int) -> str:
    high = influence >= 4
    if sentiment > 0:
        return "advocate" if high else "supporter"
    if sentiment < 0:
        return "blocker" if high else "sceptic"
    return "power_to_convert" if high else "neutral"


def _coverage_score(people: list[Stakeholder]) -> float:
    if not people:
        return 0.0
    score = 0.0
    if any(p.influence >= 5 for p in people):
        score += 35
    elif any(p.influence >= 4 for p in people):
        score += 20
    score += min(len(people) / 6.0, 1.0) * 20
    score += min(len([p for p in people if p.sentiment in ("champion", "positive")]) / 3.0, 1.0) * 25
    fresh = [p for p in people if p.days_since_contact is not None and p.days_since_contact <= 45]
    score += min(len(fresh) / 3.0, 1.0) * 20
    score -= 10 * len([p for p in people if p.sentiment == "detractor" and p.influence >= 4])
    return round(max(0.0, min(100.0, score)), 1)

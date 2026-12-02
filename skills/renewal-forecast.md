# Skill: renewal forecast

**Implementation:** `cxagent.domain.commercial.forecast_renewal`
**Tool:** `forecast_renewal`

## When to use
Weekly across the portfolio, and at every stage of the renewal motion.

## Output
Probability, category, weighted ARR, the full adjustment list with each delta and its
reason, blockers, and required actions.

## Rules
- The adjustment list is the point. A probability without its adjustments cannot be
  argued with, and a forecast nobody can argue with is a guess with a decimal place.
- Never forecast commit without an identified economic buyer.
- Downgrade the moment evidence changes. Forecast credibility is built by early downgrades.
- Weighted ARR is for pipeline maths only. Never tell a customer their renewal probability.

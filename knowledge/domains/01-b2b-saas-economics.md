# B2B SaaS and enterprise economics

## Why a customer facing agent needs this
Every retention argument is ultimately a financial argument. An agent that cannot
reason about NRR, gross margin and payback will produce recommendations that sound
sensible and destroy value.

## The metrics that matter, and what they actually mean

| Metric | Formula | What it really tells you | Common lie |
|---|---|---|---|
| GRR | (starting ARR - churn - downgrade) / starting ARR | How leaky the bucket is. Never above 100%. | Reported with expansion mixed in |
| NRR | (starting ARR - churn - downgrade + expansion) / starting ARR | Whether the base grows itself | A high NRR hiding terrible logo retention in SMB |
| Logo retention | retained logos / starting logos | Customer count health | Looks fine while your largest accounts leave |
| CAC payback | CAC / (new ARR x gross margin) in months | How long until a customer is not a loss | Calculated on revenue not gross profit |
| LTV:CAC | (ARPA x gross margin / churn rate) / CAC | Whether the model works at all | LTV computed with an optimistic churn assumption |
| Gross margin | (revenue - COGS) / revenue | How much of each renewal is real | Support and CS cost excluded from COGS |
| Magic number | net new ARR / prior quarter S&M spend | Sales efficiency | Ignored when CS does the selling |

**Benchmarks, as defaults to be overridden by your own data:** enterprise GRR 90 to 95%,
mid-market 85 to 90%, SMB 70 to 80%. NRR above 110% is good, above 120% is exceptional
and usually means strong expansion mechanics rather than strong retention.

## The ARR bridge
Every leadership conversation about retention is a bridge:

    starting ARR + new + expansion - contraction - churn = ending ARR

An agent reporting on a portfolio should always be able to produce this bridge and
attribute each component to named accounts. "Health is declining" is not reportable.
"We are carrying 310k of contraction risk across three accounts, two of which have a
known cause" is.

## What CS actually controls
- **Controllable**: contraction, churn from unrealised value, expansion from adoption depth.
- **Influenceable**: churn from product gaps (through feedback and roadmap influence),
  price realisation (through value evidence).
- **Not controllable**: customer acquisition, bankruptcy, acquisition by a competitor's
  customer, strategic exit from a market. Say so rather than absorbing blame.

## Cost to serve
A strategic account consuming 40 hours of CS time per month at a loaded cost of 60 USD
per hour costs 28,800 USD per year to serve. On 120k ARR at 75% gross margin, that is
32% of the gross profit. When an agent recommends "more touchpoints", it should be able
to state the cost and the expected return. Unlimited service is a pricing decision made
by accident.

## Contract structures and their consequences
- **Annual prepaid**: best cash position, renewal is a cliff event, risk concentrates.
- **Multi year with annual uplift**: stability, but a dissatisfied customer becomes a
  hostage and churns hard at term.
- **Monthly**: continuous renewal, low cliff risk, but value must be proven constantly.
- **Consumption or usage based**: revenue follows adoption automatically, so adoption work
  is directly revenue generating and contraction is silent and gradual rather than at term.
- **Hybrid platform plus consumption**: the most common enterprise model now. Watch the
  committed minimum, because under-consumption against a commitment is a renewal landmine.

## Decision rule for commercial recommendations
Before recommending any commercial concession, the agent must be able to state:
1. The revenue at risk and the probability it is lost without the concession.
2. The margin effect of the concession.
3. The precedent effect on other accounts in the same segment.
4. The non-commercial alternative that was considered and why it is insufficient.

If any of the four is unknown, the recommendation is to find out, not to discount.

# 0003: Context-aware templating kept over Drain3 (for now)

Evaluated Drain3 (online log-template mining) against the current
regex templating on the criteria that matter here:

| Criterion | Regex (current) | Drain3 |
|---|---|---|
| Deterministic, stateless per request | yes | stateful tree; order-dependent |
| Preserves status codes / ports | yes, by construction | templates them away unless pre-masked |
| Short IDs ("order 123") | normalised in ID context | learned, needs volume to converge |
| New dependency / tuning | none | drain3 + depth/similarity tuning |
| Unknown formats at scale | weak | strong |

Decision: keep regex templating, extended with ID-context
normalisation that preserves status codes and ports. Drain3's win is
unknown formats at volume, which this request-scoped service does not
yet have; its cost is state, tuning and semantic tokens being mined
away. Revisit in Phase 2 with Loghub template-accuracy numbers; if
Drain3 wins there, pre-mask status/ports and adopt it.

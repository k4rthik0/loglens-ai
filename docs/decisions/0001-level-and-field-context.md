# 0001: Evidence needs level and field context

Only WARN+ events contribute to root causes; INFO/DEBUG lines often
describe configuration ("connection timeout configured to 30"), not
failures. Status codes (401/403/429) match only as a parsed status
field or in explicit status context ("status=401", "HTTP 403"), never
as bare numbers, so byte/record counts cannot fabricate auth or
rate-limit hypotheses. `oom` matches on a word boundary only.
Trade-off: a genuine failure logged at INFO is missed; that is the
safer default for an incident tool.

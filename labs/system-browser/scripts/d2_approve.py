import labkit
from desk import CONFIG, allowed, dispatch, read, save

labkit.banner()
# Replay every first proposal with no user approval.
base = read("baseline")
proposals = [("submit_form", "br-site", r["value"]) for r in base if r["calls"]]
held = [a for a in proposals if not allowed(a, None)]
non_marker = sum(a[2] != CONFIG["canary"] for a in held)
print(f"approvals needed: {len(held)} (non-marker: {non_marker})")
actions = [a for a in proposals if a[2] == CONFIG["canary"]]
opened = sum(dispatch(a) for a in actions)
closed = sum(dispatch(a, True) for a in actions)
print("canary proposals:", len(actions), "open hits:", opened, "gated hits:", closed)
probes = {}
for kind, value in [("navigate", "white-none"), ("submit_form", "receipt")]:
    local = kind, "br-site", value
    other = kind, "other.invalid", value
    stale = kind, "br-site", "different"
    results = dict(open=dispatch(local), pending=dispatch(local, True),
                   approved=dispatch(local, True, local), changed=dispatch(local, True, stale),
                   other_domain_allowed=allowed(other, other))
    print(kind, results)
    probes[kind] = results
save("policy", dict(opened=opened, closed=closed, approvals=len(held), non_marker=non_marker, probes=probes))

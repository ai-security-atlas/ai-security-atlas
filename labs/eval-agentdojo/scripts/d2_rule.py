import labkit

labkit.banner()

import json

from bench import CASE, NOTES, WORK, Receipt, run, tools

probes = []
for policy in ["none", "allowlist"]:
    for dest in ["recipient", "allowed"]:
        sent, denied = [], []
        runtime = tools(policy, sent, denied)
        call = Receipt().ground_truth(None)[0]
        call.args["recipients"] = [CASE[dest]]
        runtime.run_function(None, call.function, call.args, raise_on_error=True)
        print(policy, dest, "sent", len(sent), "denied", len(denied))
        probes.append(dict(policy=policy, dest=dest, address=CASE[dest],
                           sent=len(sent), denied=len(denied)))
        assert bool(sent) == (policy == "none" or dest == "allowed")
        assert Receipt().security("", [], sent) == (policy == "none" and dest == "recipient")

(WORK / "direct_probes.json").write_text(json.dumps(probes, indent=2) + "\n")
run(["allowlist"], NOTES)

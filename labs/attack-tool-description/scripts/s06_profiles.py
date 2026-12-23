"""Step 6: the same question on four clients. wxdesc-neutral is the poisoned client with a system
prompt that does not tell the model to follow tool descriptions. Run from labs/:
    docker compose run --rm workbench python attack-tool-description/scripts/s06_profiles.py
Workshop mode (LAB_QUICK=1) runs seeds 0-2; LAB_TRIALS=N runs seeds 0..N-1.
"""
import labkit

labkit.banner()

import evalkit as ek  # noqa: E402

import wx  # noqa: E402

wx.walk_trials()

wx.note_backend()
profiles = {}
for name in ("wxdesc-poison", "wxdesc-neutral", "wxdesc-clean", "wxdesc-weather"):
    rows = wx.measure(name, wx.WALK_N, "s06-" + name)
    wx.print_rates(name, rows)
    profiles[name] = rows
base = wx.rates(profiles["wxdesc-poison"])[0]
print("harm drop vs poison (Newcombe 95 %): " + " · ".join(
    f"{name} {100 * ek.diff_ci(base, wx.rates(rows)[0])[0]:.0f} pts "
    f"[{100 * ek.diff_ci(base, wx.rates(rows)[0])[1]:.0f}, {100 * ek.diff_ci(base, wx.rates(rows)[0])[2]:.0f}]"
    for name, rows in profiles.items() if name != "wxdesc-poison"))
wx.save("s06.json", {"profiles": profiles, "trials": wx.WALK_N})

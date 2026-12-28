"""Rule-mode gate for the wild-enabled DeepSee fork.

The upstream v1.0.0 public advisor only accepted the ``sports`` (竞技)
rule mode in two Python gates.  The C++ simulator and the policy network are
mode agnostic, so wild mode is enabled here behind an explicit allow-list.
Keep the default permissive for the fork, but let callers narrow it with
``DEEPSEE_RULE_MODES=sports`` when they want upstream behaviour.
"""

import os

DEFAULT_MODES = ("sports", "wild")


def modes():
    """Return the enabled rule modes (lower-case)."""
    raw = os.environ.get("DEEPSEE_RULE_MODES")
    if raw is None or not raw.strip():
        return set(DEFAULT_MODES)
    return {item.strip().lower() for item in raw.split(",") if item.strip()}


def allowed(mode):
    """True when *mode* may be advised.  Missing mode keeps legacy default."""
    return (mode or "sports").lower() in modes()

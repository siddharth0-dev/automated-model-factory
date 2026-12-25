ALLOWED_TRANSITIONS = {
    "pending": {"queued", "cancel_requested", "cancelled", "failed"},
    "queued": {"leased", "cancel_requested", "cancelled", "failed", "timed_out"},
    "leased": {"running", "cancel_requested", "cancelled", "failed", "timed_out"},
    "running": {
        "succeeded",
        "failed",
        "cancel_requested",
        "cancelled",
        "timed_out",
    },
    "cancel_requested": {"cancelled", "failed", "timed_out"},
    "succeeded": set(),
    "failed": set(),
    "cancelled": set(),
    "timed_out": set(),
}


def transition_allowed(current: str, target: str) -> bool:
    return target in ALLOWED_TRANSITIONS.get(current, set())

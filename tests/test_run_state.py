from amf.run_state import transition_allowed


def test_valid_run_transitions() -> None:
    assert transition_allowed("pending", "queued")
    assert transition_allowed("queued", "leased")
    assert transition_allowed("leased", "running")
    assert transition_allowed("running", "succeeded")
    assert transition_allowed("running", "cancel_requested")


def test_invalid_run_transitions() -> None:
    assert not transition_allowed("succeeded", "running")
    assert not transition_allowed("cancelled", "queued")
    assert not transition_allowed("pending", "succeeded")


def test_cancel_requested_can_only_reach_bounded_terminal_state() -> None:
    assert transition_allowed("cancel_requested", "cancelled")
    assert transition_allowed("cancel_requested", "failed")
    assert transition_allowed("cancel_requested", "timed_out")
    assert not transition_allowed("cancel_requested", "succeeded")

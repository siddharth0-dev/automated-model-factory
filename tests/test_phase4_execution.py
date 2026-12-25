from hashlib import sha256

from amf.run_state import transition_allowed
from amf.scheduler import recovery_action
from amf.storage import ArtifactStorage


def test_artifact_storage_round_trip_and_checksum(tmp_path) -> None:
    storage = ArtifactStorage(str(tmp_path))
    content = b"amf artifact content"

    stored = storage.put("projects/test/runs/1/output.bin", content)

    assert stored["size_bytes"] == len(content)
    assert stored["sha256"] == sha256(content).hexdigest()
    assert storage.get("projects/test/runs/1/output.bin") == content
    assert storage.verify(
        "projects/test/runs/1/output.bin",
        sha256(content).hexdigest(),
    )


def test_artifact_storage_rejects_path_traversal(tmp_path) -> None:
    storage = ArtifactStorage(str(tmp_path))

    try:
        storage.put("../outside.bin", b"x")
    except ValueError:
        pass
    else:
        raise AssertionError("Path traversal object key was accepted")


def test_worker_terminal_transitions_are_bounded() -> None:
    assert transition_allowed("running", "succeeded")
    assert transition_allowed("running", "failed")
    assert transition_allowed("running", "cancel_requested")
    assert not transition_allowed("succeeded", "failed")


def test_scheduler_recovery_policy() -> None:
    assert recovery_action(1) == "retry"
    assert recovery_action(2) == "retry"
    assert recovery_action(3) == "timed_out"

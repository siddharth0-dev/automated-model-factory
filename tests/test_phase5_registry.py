from amf.schemas import ApprovalDecision, PolicyCreate


def test_model_registry_validation() -> None:
    policy = PolicyCreate(
        policy_key="promotion",
        policy={"minimum_accuracy": 0.8, "require_verified_artifact": True},
    )
    assert policy.policy["minimum_accuracy"] == 0.8

    decision = ApprovalDecision(decision="approved", reason="Meets baseline")
    assert decision.decision == "approved"


def test_rejected_approval_decision_is_valid() -> None:
    decision = ApprovalDecision(decision="rejected", reason="Insufficient accuracy")
    assert decision.decision == "rejected"

from datetime import datetime, timezone

from seismic_risk.kafka_flow import build_simulated_study_events
from seismic_risk.morocco import is_in_morocco


def test_simulated_events_are_reproducible_and_explicit():
    instant = datetime(2026, 1, 1, tzinfo=timezone.utc)
    first = build_simulated_study_events(count=4, seed=314, occurred_at=instant)
    second = build_simulated_study_events(count=4, seed=314, occurred_at=instant)

    assert first == second
    assert len(first) == 4
    assert all(event["source_type"] == "SIMULATED" for event in first)
    assert len({event["event_id"] for event in first}) == 4
    assert all(is_in_morocco(event["longitude"], event["latitude"]) for event in first)
    assert any(event["longitude"] < -8.8 or event["longitude"] > -7.0 for event in first)
    assert all(3.5 <= event["magnitude"] <= 5.8 for event in first)


def test_simulated_event_count_is_bounded():
    try:
        build_simulated_study_events(count=0)
        assert False, "zero synthetic events should be rejected"
    except ValueError:
        pass

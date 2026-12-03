from mmm_decision_lab.config import PROFILES


def test_smoke_profile_is_not_decision_grade() -> None:
    assert PROFILES["smoke"].decision_grade is False


def test_standard_profile_has_four_chains_and_fixed_draw_count() -> None:
    standard = PROFILES["standard"]
    assert standard.decision_grade is True
    assert standard.chains == 4
    assert standard.draws == 1000

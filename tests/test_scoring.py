from typing import get_args

import pytest

from driverkarma.services.scoring import (
    MAX_SCORE,
    MIN_SCORING_DISTANCE_M,
    PENALTY_LABELS,
    PENALTY_WEIGHTS,
    REFERENCE_DISTANCE_M,
    PenaltyType,
    calculate_score,
)

TEN_KM = REFERENCE_DISTANCE_M  # at 10 km every penalty costs exactly its weight


def test_penalty_type_lists_match():
    assert set(get_args(PenaltyType)) == set(PENALTY_WEIGHTS) == set(PENALTY_LABELS)


def test_no_penalties_is_full_score():
    assert calculate_score([], TEN_KM) == (MAX_SCORE, "No penalties")
    assert calculate_score([], 300) == (MAX_SCORE, "No penalties")


def test_each_penalty_deducts_its_weight_at_10_km():
    for ptype, weight in PENALTY_WEIGHTS.items():
        score, _ = calculate_score([ptype], TEN_KM)
        assert score == MAX_SCORE - weight


def test_penalties_add_up():
    score, _ = calculate_score(["hard_brake", "hard_brake", "speeding"], TEN_KM)
    assert score == MAX_SCORE - 2 * PENALTY_WEIGHTS["hard_brake"] - PENALTY_WEIGHTS["speeding"]


def test_same_rate_of_penalties_gives_same_score_whatever_the_distance():
    # 1 hard brake per 5 km, on a 5 km drive and on a 200 km drive
    short, _ = calculate_score(["hard_brake"], 5_000)
    long, _ = calculate_score(["hard_brake"] * 40, 200_000)
    assert short == long == MAX_SCORE - 2 * PENALTY_WEIGHTS["hard_brake"]


def test_one_penalty_costs_less_on_a_longer_drive():
    assert calculate_score(["hard_brake"], 20_000)[0] > calculate_score(["hard_brake"], TEN_KM)[0]


def test_short_drives_count_as_the_minimum_distance():
    at_minimum, _ = calculate_score(["hard_brake"], MIN_SCORING_DISTANCE_M)
    assert calculate_score(["hard_brake"], 300)[0] == at_minimum
    assert calculate_score(["hard_brake"], 0)[0] == at_minimum


def test_score_rounds_down_so_any_penalty_costs_a_point():
    # 5 points x (10 km / 200 km) = 0.25 points, which still shows as 99
    assert calculate_score(["hard_brake"], 200_000)[0] == MAX_SCORE - 1


def test_score_is_a_whole_number_without_floating_point_dust():
    # 5 x (10 / 12.5) = 4 exactly, so 96 and not 95
    assert calculate_score(["hard_brake"], 12_500) == (96, "1 harsh braking event")


def test_score_never_below_zero():
    score, _ = calculate_score(["phone_use"] * 50, TEN_KM)
    assert score == 0


def test_notes_count_and_pluralise():
    _, notes = calculate_score(["hard_brake", "hard_brake", "speeding"], TEN_KM)
    assert "2 harsh braking events" in notes
    assert "1 speeding event" in notes


def test_unknown_penalty_type_rejected():
    with pytest.raises(ValueError):
        calculate_score(["texting_while_parked"], TEN_KM)

import random

import pytest

from research.orb_price import estimate, sim


def test_in_a_one_s_world_the_team_s_chance_is_5e_plus_s_times_the_excess():
    rng = random.Random(1)
    five = tuple(f"p{k}" for k in range(5))
    ability = {p: rng.uniform(0.01, 0.15) for p in five}
    is_big = dict.fromkeys(five, False)
    for s, world in ((0.0, "s0"), (0.5, "s0.5"), (1.0, "s1")):
        q = sim.rates(world, five, ability, 0.047, is_big, None)
        assert sum(q) == pytest.approx(5 * 0.047 + s * sum(ability[p] - 0.047 for p in five))


def test_only_bigs_take_and_only_from_bigs():
    five = ("g1", "g2", "w", "b1", "b2")
    ability = {"g1": 0.02, "g2": 0.02, "w": 0.03, "b1": 0.08, "b2": 0.12}
    is_big = {"g1": False, "g2": False, "w": False, "b1": True, "b2": True}
    q = sim.rates("bigs take only from bigs", five, ability, 0.05, is_big, None)
    assert q[:3] == [0.02, 0.02, 0.03]  # guards and wings neither take nor give
    # b2 takes (1 - 0.5)(0.12 - 0.05) from b1; b1 takes (0.5)(0.08 - 0.05) from b2
    assert q[3] == pytest.approx(0.08 - 0.035)
    assert q[4] == pytest.approx(0.12 - 0.015)


def test_a_rotation_has_five_different_players_every_minute_even_with_absences():
    rng = random.Random(2)
    absent = {"t00sPG", "t00bPG", "t00sC"}
    minutes = sim.rotation(rng, 0, absent)
    assert len(minutes) == 48 and all(len(set(five)) == 5 for five in minutes)
    assert not {p for five in minutes for p in five} & {"t00sPG", "t00bPG", "t00sC"}


@pytest.fixture(scope="module")
def made():
    return sim.dataset(random.Random(3), "s1")


def test_cells_give_the_same_fit_as_single_units(made):
    data = estimate.Data(made["games"], made["big"])
    units = [{**g, "cells": [(t, o, d, 1, int(k < y)) for t, o, d, n, y, _ in g["cells"] for k in range(n)]}
             for g in made["games"][:200]]
    small = estimate.Data(made["games"][:200], made["big"])
    assert estimate.fit(small)["coef"] == pytest.approx(estimate.fit(estimate.Data(units, made["big"]))["coef"])
    assert data.games == len(made["games"])


def test_without_a_defence_effect_the_slope_finds_s_1(monkeypatch):
    monkeypatch.setattr(sim, "DEFENCE", 0.0)
    made = sim.dataset(random.Random(1), "s1")
    assert made["truth"]["all"] == pytest.approx(1.0, abs=0.01)
    s = estimate.fit(estimate.Data(made["games"], made["big"]), opponent=False)["coef"][0]
    assert s == pytest.approx(1.0, abs=0.05)

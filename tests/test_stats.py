"""Statistics, checked against values computed by hand (z rounded to 1.96 in the comments)."""

import pytest

from edgeagent.stats import percentile, wilson_interval


def close(obtained, expected, what, tol=1e-3):
    assert abs(obtained - expected) < tol, \
        f"ECHEC {what}: obtenu {obtained:.5f}, attendu {expected:.5f}"


def test_wilson_8_of_10():
    # p = 0.8, z^2 = 3.8416, denom = 1 + 3.8416/10 = 1.38416
    # centre = (0.8 + 3.8416/20) / 1.38416 = 0.99208 / 1.38416 = 0.71674
    # half = 1.96 * sqrt(0.8*0.2/10 + 3.8416/400) / 1.38416
    #      = 1.96 * sqrt(0.016 + 0.009604) / 1.38416 = 1.96 * 0.16001 / 1.38416 = 0.22658
    lo, hi = wilson_interval(8, 10)
    close(lo, 0.71674 - 0.22658, "borne basse 8/10")   # 0.49016
    close(hi, 0.71674 + 0.22658, "borne haute 8/10")   # 0.94332


def test_wilson_0_of_10():
    # p = 0: centre = 0.19208 / 1.38416 = 0.13877, half = 1.96 * 0.098 / 1.38416 = 0.13877
    lo, hi = wilson_interval(0, 10)
    close(lo, 0.0, "borne basse 0/10")
    close(hi, 0.27754, "borne haute 0/10")


def test_wilson_rejects_bad_input():
    with pytest.raises(ValueError):
        wilson_interval(3, 0)
    with pytest.raises(ValueError):
        wilson_interval(11, 10)


def test_percentile():
    close(percentile([4, 1, 3, 2], 50), 2.5, "médiane de 1..4")       # between 2 and 3
    close(percentile([1, 2, 3, 4, 5], 95), 4.8, "p95 de 1..5")        # pos 3.8 -> 4 + 0.8
    close(percentile([7.0], 95), 7.0, "un seul point")


def test_mcnemar_exact():
    from edgeagent.stats import mcnemar_exact
    # 1 vs 6 discordant: n = 7, P(X <= 1) = (C(7,0) + C(7,1)) / 2^7 = 8 / 128 = 0.0625,
    # two-sided p = 0.125
    close(mcnemar_exact(1, 6), 0.125, "McNemar 1 contre 6")
    close(mcnemar_exact(6, 1), 0.125, "symétrie")
    # 0 vs 5: 2 x 1/32 = 0.0625
    close(mcnemar_exact(0, 5), 0.0625, "McNemar 0 contre 5")
    close(mcnemar_exact(3, 3), 1.0, "égalité")
    close(mcnemar_exact(0, 0), 1.0, "aucune paire discordante")

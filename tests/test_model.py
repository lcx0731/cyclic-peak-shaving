"""Independent references for the cyclic storage optimization problem."""

from dataclasses import replace
from fractions import Fraction as F
from itertools import product
from random import Random

import numpy as np
import pytest
from scipy.optimize import linprog

from peakcycle import Cycle, Infeasible, InsufficientCharge, PowerLimit


def all_intervals(cycle, cap):
    """Enumerate every possible start and length with rational Wh arithmetic."""
    if max(cycle.load_w) > cap + cycle.discharge_w:
        return None
    delta = F(cycle.minutes, 60)
    losses = []
    for load in cycle.load_w:
        if load <= cap:
            losses.append(-min(cycle.charge_w, cap - load) * delta * cycle.efficiency)
        else:
            losses.append((load - cap) * delta / cycle.efficiency)
    if sum(losses) > 0:
        return None
    doubled = losses + losses
    n = len(losses)
    return {(i, k): sum(doubled[i:i+k], F(0)) for i in range(n) for k in range(n+1)}


def linear_program(cycle, cap):
    """Minimize capacity using separate AC charge, discharge and boundary variables."""
    n = len(cycle.load_w)
    eta, dt = float(cycle.efficiency), cycle.minutes / 60
    # Variables are [charge, discharge, state, capacity]. Each block except the last has n entries.
    objective = np.zeros(3*n + 1)
    objective[-1] = 1
    eq = np.zeros((n, 3*n+1))
    upper = np.zeros((3*n, 3*n+1))
    rhs = np.zeros(3*n)
    for i, load in enumerate(cycle.load_w):
        eq[i, i] = -eta * dt
        eq[i, n+i] = dt / eta
        eq[i, 2*n+i] -= 1
        eq[i, 2*n+(i+1) % n] += 1
        upper[i, i], upper[i, n+i], rhs[i] = 1, -1, cap - load
        upper[n+i, i], upper[n+i, n+i], rhs[n+i] = -1, 1, load
        upper[2*n+i, 2*n+i], upper[2*n+i, -1] = 1, -1
    bounds = ([(0, cycle.charge_w)] * n + [(0, cycle.discharge_w)] * n
              + [(0, None)] * (n + 1))
    res = linprog(objective, upper, rhs, eq, np.zeros(n), bounds=bounds, method="highs")
    assert res.status in (0, 2), res.message
    return res.fun if res.success else None


def test_critical_interval_wraps_and_initial_state_is_required():
    cycle = Cycle((8, 0, 0, 7), 60, 4, 4, F(1))
    plan = cycle.plan(4)
    assert plan.critical_window == (3, 2)
    assert plan.capacity_wh == 7
    assert F(plan.states[0], plan.ticks_per_wh) == 4
    assert cycle.replay(plan) == (4, 3, 4, 4)


def test_all_short_traces_against_circular_enumeration():
    for loads in product([0, 2, 5], repeat=4):
        for eta in [F(1), F(4, 5)]:
            cycle = Cycle(loads, 17, 2, 3, eta)
            for cap in (1, 2, 3, 5):
                reference = all_intervals(cycle, cap)
                if reference is None:
                    with pytest.raises(Infeasible):
                        cycle.plan(cap)
                else:
                    plan = cycle.plan(cap)
                    assert plan.capacity_wh == max(reference.values())
                    assert reference[plan.critical_window] == plan.capacity_wh
                    cycle.replay(plan)


def test_matches_relaxed_linear_program_on_seeded_profiles():
    rng = Random(631)
    cases = set()
    for _ in range(80):
        lengths = rng.randrange(1, 15)
        loads = tuple(rng.randrange(0, 10) for _ in range(lengths))
        cycle = Cycle(loads, rng.choice([10, 15, 60]), rng.randrange(1, 8),
                      rng.randrange(1, 9), rng.choice([F(1), F(9, 10), F(3, 4)]))
        cap = rng.randrange(2, 10)
        reference = linear_program(cycle, cap)
        if reference is None:
            with pytest.raises(Infeasible):
                cycle.plan(cap)
            cases.add("infeasible")
        else:
            plan = cycle.plan(cap)
            assert float(plan.capacity_wh) == pytest.approx(reference, abs=1e-8)
            cases.add("positive" if plan.capacity_wh else "zero")
    assert cases == {"zero", "positive", "infeasible"}


def test_insufficient_recharge_and_insufficient_power_have_distinct_causes():
    with pytest.raises(PowerLimit) as err:
        Cycle((0, 12), 60, 10, 4).plan(6)
    assert (err.value.slot, err.value.excess_w) == (1, 2)
    with pytest.raises(InsufficientCharge) as err:
        Cycle((0, 12), 60, 10, 10, F(3, 4)).plan(6)
    assert err.value.missing_wh == F(7, 2)
    with pytest.raises(InsufficientCharge):
        Cycle((0, 12), 60, 5, 10, F(1)).plan(6)


def test_exact_inverse_and_feasibility_boundary():
    for budget in [0, F(1, 7), 1, F(37, 10), 25]:
        c = Cycle((3, 17, 12, 2, 0, 8), 15, 8, 12, F(4, 5))
        best = c.lowest_cap(budget)
        assert best.capacity_wh <= budget
        possible = [k for k in range(18) if (ref := all_intervals(c, k)) is not None
                    and max(ref.values()) <= budget]
        assert best.cap_w == min(possible)


def test_zero_load_and_zero_power():
    empty = Cycle((0,), 10, 0, 0).lowest_cap(0)
    assert empty.cap_w == 0 and empty.critical_window == (0, 0)
    assert Cycle((1, 9, 0), 10, 0, 0).lowest_cap(100).cap_w == 9


def test_replay_rejects_tampered_states_and_grid_cap():
    cycle = Cycle((0, 9, 0), 10, 5, 5)
    plan = cycle.plan(5)
    with pytest.raises(ValueError, match="boundary"):
        cycle.replay(replace(plan, states=plan.states[:-1] + (1,)))
    with pytest.raises(ValueError, match="grid"):
        cycle.replay(replace(plan, cap_w=4))
    with pytest.raises(ValueError, match="converter"):
        cycle.replay(replace(plan, states=(0, 100 * plan.ticks_per_wh, 0, 0)))


@pytest.mark.parametrize("change", [
    {"load_w": ()}, {"load_w": (1, -1)}, {"minutes": 0}, {"charge_w": -1},
    {"discharge_w": True}, {"efficiency": 0.95}, {"efficiency": F(2)},
])
def test_invalid_cycle_parameters(change):
    with pytest.raises(ValueError):
        replace(Cycle((4,), 10, 5, 5), **change)

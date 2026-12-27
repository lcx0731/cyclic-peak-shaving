"""Integer arithmetic for exact storage sizing on a periodic load trace."""

from dataclasses import dataclass
from fractions import Fraction
from itertools import accumulate


class Infeasible(ValueError):
    """No finite energy capacity suffices for this cap."""


class PowerLimit(Infeasible):
    def __init__(self, slot: int, excess_w: int):
        self.slot, self.excess_w = slot, excess_w
        super().__init__(f"slot {slot} needs {excess_w} W beyond discharge power")


class InsufficientCharge(Infeasible):
    def __init__(self, missing_wh: Fraction):
        self.missing_wh = missing_wh
        super().__init__(f"cycle lacks {missing_wh} Wh of stored energy")


def _nonnegative_integer(value, name):
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a nonnegative integer")


@dataclass(frozen=True)
class Dispatch:
    cap_w: int
    ticks_per_wh: int
    states: tuple[int, ...]  # n + 1 boundary states in integer ticks, including closure

    @property
    def capacity_wh(self) -> Fraction:
        return Fraction(max(self.states), self.ticks_per_wh)

    @property
    def critical_window(self) -> tuple[int, int]:
        """Return (start, length) in slots. The interval may cross the cycle seam."""
        n = len(self.states) - 1
        start = self.states.index(max(self.states))
        for length in range(n + 1):
            if self.states[(start + length) % n] == 0:
                return start, length
        raise ArithmeticError("minimal schedule must touch zero")


@dataclass(frozen=True)
class Cycle:
    load_w: tuple[int, ...]
    minutes: int
    charge_w: int
    discharge_w: int
    efficiency: Fraction = Fraction(19, 20)  # applies separately in each direction

    def __post_init__(self):
        object.__setattr__(self, "load_w", tuple(self.load_w))
        if not self.load_w or type(self.minutes) is not int or self.minutes <= 0:
            raise ValueError("a nonempty trace and positive integer minutes are required")
        for watt in self.load_w:
            _nonnegative_integer(watt, "load")
        _nonnegative_integer(self.charge_w, "charge power")
        _nonnegative_integer(self.discharge_w, "discharge power")
        if not isinstance(self.efficiency, Fraction) or not 0 < self.efficiency <= 1:
            raise ValueError("use an exact Fraction in (0, 1] for one-way efficiency")

    def plan(self, cap_w: int) -> Dispatch:
        """Construct a minimum-capacity periodic dispatch, or explain infeasibility."""
        _nonnegative_integer(cap_w, "cap")
        a, b = self.efficiency.as_integer_ratio()
        scale = 60 * a * b
        deficit = []
        for i, load in enumerate(self.load_w):
            gap = load - cap_w
            if gap > self.discharge_w:
                raise PowerLimit(i, gap - self.discharge_w)
            # Positive values require stored energy. Negative values bound refills.
            if gap > 0:
                deficit.append(self.minutes * gap * b * b)
            else:
                deficit.append(self.minutes * max(gap, -self.charge_w) * a * a)

        total = sum(deficit)
        if total > 0:
            raise InsufficientCharge(Fraction(total, scale))

        # The maximum prefix is the smallest feasible boundary reserve.
        # No second lap can increase it because the total deficit is nonpositive.
        terminal = max(accumulate(deficit, initial=0))
        states = [0] * len(deficit) + [terminal]
        for i in reversed(range(len(deficit))):
            states[i] = max(0, states[i + 1] + deficit[i])
        if states[0] != terminal:
            raise ArithmeticError("reserve failed to close across the cycle seam")
        return Dispatch(cap_w, scale, tuple(states))

    def lowest_cap(self, capacity_wh: int | Fraction) -> Dispatch:
        """Find the least attainable whole-watt peak with this usable capacity."""
        if type(capacity_wh) not in (int, Fraction) or capacity_wh < 0:
            raise ValueError("capacity must be a nonnegative integer or Fraction in Wh")
        lo, best = -1, self.plan(max(self.load_w))
        while best.cap_w - lo > 1:
            mid = (lo + best.cap_w) // 2
            try:
                trial = self.plan(mid)
            except Infeasible:
                lo = mid
                continue
            if trial.capacity_wh <= capacity_wh:
                best = trial
            else:
                lo = mid
        return best

    def replay(self, dispatch: Dispatch) -> tuple[Fraction, ...]:
        """Convert stored energy changes back to grid watts and check physical limits."""
        states = dispatch.states
        if (len(states) != len(self.load_w) + 1 or states[0] != states[-1]
                or min(states) < 0 or dispatch.ticks_per_wh <= 0):
            raise ValueError("invalid boundary states")
        grid = []
        for i, load in enumerate(self.load_w):
            change = Fraction(60 * (states[i+1] - states[i]), self.minutes * dispatch.ticks_per_wh)
            flow = change / self.efficiency if change > 0 else change * self.efficiency
            if not -self.discharge_w <= flow <= self.charge_w:
                raise ValueError(f"converter power violated at {i}")
            if not 0 <= load + flow <= dispatch.cap_w:
                raise ValueError(f"grid limits violated at {i}")
            grid.append(load + flow)
        return tuple(grid)

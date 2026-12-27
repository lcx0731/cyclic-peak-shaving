# Battery sizing between the clock hours

Could a battery sized from hourly meter readings hold **ten-minute** grid
demand below 2.50 kW? On one public appliance trace, the clock-hour estimate
was **36.8% too small**. Even with advance knowledge of the entire trace,
that storage budget could only hold the peak to **3.17 kW**.

![Ten-minute demand crosses an hour boundary. Storage estimates for six different hourly groupings range from 1.211 to 1.916 kWh.](results/alignment.png)

The solver finds the minimum usable capacity, a schedule that attains it
and the time interval that proves why less storage would fail. It also
solves the inverse problem of finding the lowest feasible whole-watt peak
for a fixed energy budget.

## The hour that mattered

On January 24, 2016, six consecutive ten-minute intervals from 08:20 to
09:20 averaged **4.32 kW**. Every reading in that hour exceeded the cap.
The battery had to supply 1.82 kWh to the load, drawing
`1.82 / 0.95 = 1.916 kWh` from storage. A full-trace replay confirms that
this lower bound suffices. The clock-hour grouping splits the event at
09:00 and sees a peak of only 3.65 kW.

| Data used for sizing | Minimum usable kWh | Best peak on the original ten-minute trace |
| --- | ---: | ---: |
| Ten-minute readings | 1.916 | 2.50 kW |
| Hours starting at :00 | 1.211 | 3.17 kW |
| Hours starting at :10 | 1.579 | 2.82 kW |
| Hours starting at :20 | 1.916 | 2.50 kW |
| Hours starting at :30 | 1.768 | 2.64 kW |
| Hours starting at :40 | 1.484 | 2.91 kW |
| Hours starting at :50 | 1.274 | 3.11 kW |

Each row uses the same 3,289 hours of energy. The experiment moves the
hour boundary in ten-minute steps, wrapping the last few readings to the
beginning of the cycle. For each budget it **reoptimizes dispatch** on
the original trace using unrounded capacity. The values in the last
column therefore give the best achievable peak for that budget.

The :20 grouping captures the critical interval here. A short pulse can
escape every alignment. One test places a single 600 W ten-minute pulse
in an otherwise idle hour. Every hour averages 100 W, yet a 150 W cap
requires about 79 Wh of storage at ten-minute resolution.

[Full results](results/summary.json) include exact fractions and start times.
[Capacity curves](results/frontier.csv) cover 56 caps from 1,000 to 6,500 W.
The entries are Wh, with `power` marking a discharge limit and `balance`
marking insufficient recharge. The largest ten-minute reading is 6,480 W,
so a 5,000 W converter rules out any cap below 1,480 W regardless of storage.

## Reproduce

From the repository root with Python 3.11–3.13, run the following commands.
The prepared data are included. Tests and analysis run offline after installation.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install --no-deps .
python -m pip check
python -m pytest -q
peak-study --output reproduced
cmp results/summary.json reproduced/summary.json
cmp results/frontier.csv reproduced/frontier.csv
```

The two comparisons print nothing on success. The command also renders
`reproduced/alignment.png`. To rebuild the input from UCI, run the optional
step below. The preparation script checks the download digest and time grid.

```sh
curl --fail --location --retry 3 --output .uci.zip \
  'https://archive.ics.uci.edu/static/public/374/appliances+energy+prediction.zip'
python -m peakcycle.data .uci.zip reproduced/appliances.csv
cmp data/appliances.csv reproduced/appliances.csv
```

### Try an interval that crosses the cycle boundary

```python
from fractions import Fraction
from peakcycle import Cycle

cycle = Cycle((8, 0, 0, 7), minutes=60, charge_w=4, discharge_w=4,
              efficiency=Fraction(1))
plan = cycle.plan(cap_w=4)
assert plan.capacity_wh == 7
assert plan.critical_window == (3, 2)  # slots 3 and 0
assert cycle.replay(plan) == (4, 3, 4, 4)
assert cycle.lowest_cap(6).cap_w == 5
```

## Why the schedule is optimal

The grid can charge the battery. Export and simultaneous charging and
discharging are excluded. The initial state is free to choose and must
equal the final state. For slot length `h` in hours, load `L`, cap `K`,
charge limit `P` and one-way efficiency `eta`, define the signed stored
energy deficit in Wh.

```text
L > K      d = h (L - K) / eta
L <= K     d = -h eta min(P, K - L)
```

1. Reject any slot requiring more discharge power than the converter
   provides. Reject a positive total deficit because even maximum charging
   cannot restore the initial state.
2. At each boundary, the battery must hold enough energy to cover any
   consecutive deficit starting there, including intervals crossing the
   cycle boundary. The largest such sum, allowing the empty interval, is
   the required reserve. A second lap adds a nonpositive total.
3. Set the terminal reserve to the maximum prefix sum, including zero.
   Work backward with `R[t] = max(0, d[t] + R[t+1])`. This computes each
   boundary's largest forward deficit and returns to the terminal value.
   In a deficit slot the battery supplies exactly the excess. In a surplus
   slot it charges only enough to reach the next reserve.
4. These reserves form a feasible schedule. Their maximum is also a
   lower bound on any battery's capacity. The interval from this maximum
   to the next zero witnesses the bound.

[The solver](src/peakcycle/model.py) uses integer energy units for rational
efficiency. A fixed-cap query takes linear time and space in the number of
slots. Raising the cap preserves feasibility, so binary search over integer
watts solves the inverse problem. The [tests](tests/test_model.py) compare
the algorithm with all circular intervals on short traces and a separate
SciPy linear program on 80 seeded synthetic profiles. The linear program
allows simultaneous flows as a relaxation. The constructive schedule
satisfies the stricter rules.

## Scope and data

The 2.50 kW target, 5 kW charge and discharge limits and 95% efficiency
in each direction are illustrative assumptions. This is a perfect-foresight
calculation on a single appliance series. The grid cap applies to interval
averages. Subinterval spikes, other household loads, forecast errors,
battery degradation, reserve margins and tariffs are outside the model.

Luis Candanedo (2017), [Appliances Energy Prediction](https://doi.org/10.24432/C5VC8G),
UCI Machine Learning Repository. Each ten-minute appliance reading in Wh
is multiplied by six to obtain average W. The final incomplete hour is
excluded. See [data preparation and attribution](data/README.md) for the
changes to the source. The [MIT License](LICENSE) covers code. The adapted
measurements retain [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

"""Plot the critical interval and the consequence of shifting the meter clock."""

from datetime import timedelta

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def draw(fine, origin, summary, path):
    cap = summary["target_w"]
    first, count = fine.plan(cap).critical_window
    left = first // 6 * 6
    right = max(left + 6, ((first + count + 5) // 6) * 6)
    trace = np.asarray([fine.load_w[i % len(fine.load_w)] for i in range(left, right)]) / 1000
    hourly = trace.reshape(-1, 6).mean(axis=1)
    times = [origin + timedelta(minutes=10*i) for i in range(left, right + 1)]
    window = f"{times[first-left]:%H:%M}–{times[first-left+count]:%H:%M}"
    navy, teal, orange, gray = "#142E43", "#00736F", "#C2501C", "#4A6375"
    with plt.rc_context({"font.size": 10.5, "text.color": navy, "xtick.color": gray,
                         "ytick.color": gray, "axes.labelcolor": gray}):
        fig, (a, b) = plt.subplots(1, 2, figsize=(12.4, 5.95),
                                   gridspec_kw={"width_ratios": [1.18, 1]})
        fig.subplots_adjust(left=.072, right=.963, top=.70, bottom=.221, wspace=.248)
        fig.text(.053, .895, "How much storage does an hourly average hide?",
                 weight="bold", fontsize=21)
        fig.text(.053, .816, f"UCI appliance load    /    {summary['hours']:,} hours    /    "
                 f"{cap/1000:.2f} kW grid cap    /    95% efficiency each way", color=gray, fontsize=11.5)
        for ax in (a, b):
            ax.spines[:].set_visible(False)
            ax.set_axisbelow(True)
            ax.tick_params(length=0, pad=7)
        a.set_title(f"A    Demand on {times[0]:%d %b %Y}  (kW)", loc="left",
                    pad=17, color=navy, weight="bold", fontsize=12)
        a.grid(axis="y", lw=.7, color="#DFE8ED")
        a.axvspan(first-left, first+count-left, color="#E1F3EF", zorder=0)
        a.stairs(trace, np.arange(len(trace)+1), color=teal, linewidth=2.6, baseline=None,
                 label="10 min")
        a.stairs(hourly, np.arange(len(hourly)+1)*6, color=orange, linewidth=2.5,
                 baseline=None, label="Clock hour")
        a.axhline(cap/1000, color=navy, linestyle=(0, (4, 3)), lw=1.5, label="Grid cap")
        a.set_xlim(0, len(trace))
        a.set_ylim(0, max(max(trace), cap/1000)*1.19)
        ticks = np.arange(0, len(trace)+1, max(1, len(trace)//4))
        a.set_xticks(ticks, [times[i].strftime("%H:%M") for i in ticks])
        if count:
            a.text(first-left+count/2, max(trace)*1.087, window, color=teal, ha="center",
                   fontsize=11, weight="bold")
        a.legend(loc="upper center", bbox_to_anchor=(.5, -.145), ncol=3,
                 frameon=False, handlelength=1.9, columnspacing=1.7, fontsize=10)
        b.set_title("B    Storage by hour start  (kWh)", loc="left", pad=17, color=navy,
                    weight="bold", fontsize=12)
        need = summary["ten_minute"]["capacity_wh"] / 1000
        rows = summary["hourly"]
        b.set_xlim(0, need * 1.24 if need else 1)
        b.set_ylim(len(rows)-.5, -.5)
        b.grid(axis="x", lw=.7, color="#DFE8ED")
        b.axvline(need, color=teal, ls=(0, (3, 3)), lw=1.3)
        b.set_xticks(np.arange(0, need + .25, .5))
        b.set_yticks(range(len(rows)), [f":{r['offset_minutes']:02d}" for r in rows])
        for i, row in enumerate(rows):
            value = row["capacity_wh"] / 1000
            color = orange if not i else teal if value == need else "#7C9BAC"
            b.barh(i, value, color=color, height=.43)
            b.text(value + .045, i, f"{value:.3f}", va="center", color=navy, weight="bold",
                   bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})
        b.text(.45, -.192, f"10-minute requirement  {need:.3f} kWh", color=teal,
               weight="bold", ha="center", transform=b.transAxes, fontsize=10)
        note = ("Shading marks the interval that sets the minimum capacity."
                if count else "The original trace already satisfies the cap.")
        fig.text(.053, .029, note + " Every hourly grouping uses the same energy and a cyclic boundary.",
                 color=gray, fontsize=9.7)
        fig.savefig(path, dpi=150, metadata={"Software": "peakcycle"})
        plt.close(fig)

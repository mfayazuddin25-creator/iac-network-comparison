import csv, statistics
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
rows = list(csv.DictReader(open(ROOT / "results" / "times.csv")))
tools = ["terraform", "opentofu", "ansible", "pulumi"]
labels = ["Terraform", "OpenTofu", "Ansible", "Pulumi"]

def get(col):
    return {t: [float(r[col]) for r in rows if r["tool"] == t] for t in tools}

apply, destroy = get("apply_s"), get("destroy_s")
x = range(len(tools))
w = 0.36

fig, ax = plt.subplots(figsize=(8, 5), dpi=200)
for off, data, name, color in [(-w/2, apply, "Apply", "#2b6cb0"),
                               (w/2, destroy, "Destroy", "#dd6b20")]:
    means = [statistics.mean(data[t]) for t in tools]
    sds = [statistics.stdev(data[t]) for t in tools]
    pos = [i + off for i in x]
    ax.bar(pos, means, w, yerr=sds, capsize=4, label=name, color=color, alpha=0.85)
    for p, t in zip(pos, tools):
        ax.scatter([p] * len(data[t]), data[t], color="black", s=10, zorder=3)
    for p, m in zip(pos, means):
        ax.text(p, 0.3, f"{m:.1f}", ha="center", va="bottom", color="white",
                fontsize=9, fontweight="bold")

ax.set_xticks(list(x))
ax.set_xticklabels(labels)
ax.set_ylabel("Time (seconds)")
ax.set_title("Mean deployment time per tool (n = 5 runs, LocalStack)")
ax.legend()
ax.grid(axis="y", alpha=0.3)
ax.set_axisbelow(True)
fig.text(0.5, 0.005, "Bars = mean, error bars = standard deviation, dots = individual runs",
         ha="center", fontsize=8)
fig.tight_layout(rect=(0, 0.03, 1, 1))
out = ROOT / "results" / "deployment_times.png"
fig.savefig(out)
print("Saved", out)

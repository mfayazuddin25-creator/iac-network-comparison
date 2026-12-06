#!/usr/bin/env python3
"""Benchmark apply/destroy time of four IaC tools against LocalStack."""
import argparse, csv, json, os, random, shutil, statistics, subprocess, sys, time, urllib.request
from pathlib import Path
import boto3

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
LOGS = RESULTS / "logs"
TIMES = RESULTS / "times.csv"
INITS = RESULTS / "init_times.csv"
SUMMARY = RESULTS / "summary.csv"
ENDPOINT = "http://localhost:4566"

ENV = dict(
    os.environ,
    PULUMI_CONFIG_PASSPHRASE=os.environ.get("PULUMI_CONFIG_PASSPHRASE", ""),
    PULUMI_SKIP_UPDATE_CHECK="true",
    ANSIBLE_NOCOLOR="1",
    PYTHONWARNINGS="ignore",
    TF_IN_AUTOMATION="1",
    CHECKPOINT_DISABLE="1",
    AWS_ACCESS_KEY_ID="test",
    AWS_SECRET_ACCESS_KEY="test",
    AWS_DEFAULT_REGION="us-east-1",
)

TOOLS = {
    "terraform": dict(
        bin="terraform", cwd=ROOT / "terraform",
        init=["terraform", "init", "-input=false", "-no-color"],
        apply=["terraform", "apply", "-auto-approve", "-input=false", "-no-color"],
        destroy=["terraform", "destroy", "-auto-approve", "-input=false", "-no-color"]),
    "opentofu": dict(
        bin="tofu", cwd=ROOT / "opentofu",
        init=["tofu", "init", "-input=false", "-no-color"],
        apply=["tofu", "apply", "-auto-approve", "-input=false", "-no-color"],
        destroy=["tofu", "destroy", "-auto-approve", "-input=false", "-no-color"]),
    "ansible": dict(
        bin="ansible-playbook", cwd=ROOT / "ansible", init=None,
        apply=["ansible-playbook", "-i", "localhost,", "deploy.yml"],
        destroy=["ansible-playbook", "-i", "localhost,", "destroy.yml"]),
    "pulumi": dict(
        bin="pulumi", cwd=ROOT / "pulumi", init=None,
        apply=["pulumi", "up", "--yes", "--skip-preview", "--non-interactive"],
        destroy=["pulumi", "destroy", "--yes", "--skip-preview", "--non-interactive"]),
}


def ec2():
    return boto3.client("ec2", endpoint_url=ENDPOINT, region_name="us-east-1",
                        aws_access_key_id="test", aws_secret_access_key="test")


def our_vpcs():
    return ec2().describe_vpcs(Filters=[{"Name": "cidr", "Values": ["10.0.0.0/16"]}])["Vpcs"]


def deployed():
    vpcs = our_vpcs()
    if len(vpcs) != 1:
        return False
    subs = ec2().describe_subnets(
        Filters=[{"Name": "vpc-id", "Values": [vpcs[0]["VpcId"]]}])["Subnets"]
    return sorted(s["CidrBlock"] for s in subs) == ["10.0.1.0/24", "10.0.2.0/24"]


def clean():
    return len(our_vpcs()) == 0


def reset_localstack():
    subprocess.run(["docker", "restart", "localstack"], check=True, stdout=subprocess.DEVNULL)
    deadline = time.time() + 180
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(ENDPOINT + "/_localstack/health", timeout=3) as r:
                if json.load(r)["services"].get("ec2") in ("available", "running"):
                    time.sleep(3)
                    return
        except Exception:
            pass
        time.sleep(2)
    raise RuntimeError("LocalStack did not become healthy after restart")


def run_timed(cmd, cwd, logfile):
    t0 = time.perf_counter()
    with open(logfile, "w") as f:
        p = subprocess.run(cmd, cwd=cwd, env=ENV, stdout=f, stderr=subprocess.STDOUT)
    return time.perf_counter() - t0, p.returncode


def one_run(tool, label):
    cfg = TOOLS[tool]
    reset_localstack()
    a_log = LOGS / f"{tool}_{label}_apply.log"
    d_log = LOGS / f"{tool}_{label}_destroy.log"
    apply_s, rc = run_timed(cfg["apply"], cfg["cwd"], a_log)
    if rc != 0 or not deployed():
        raise RuntimeError(f"{tool} apply failed or network not found. See {a_log}")
    destroy_s, rc = run_timed(cfg["destroy"], cfg["cwd"], d_log)
    if rc != 0 or not clean():
        raise RuntimeError(f"{tool} destroy failed or network still present. See {d_log}")
    return apply_s, destroy_s


def measure_init():
    with open(INITS, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tool", "init_s"])
        for tool in ("terraform", "opentofu"):
            cfg = TOOLS[tool]
            shutil.rmtree(cfg["cwd"] / ".terraform", ignore_errors=True)
            (cfg["cwd"] / ".terraform.lock.hcl").unlink(missing_ok=True)
            secs, rc = run_timed(cfg["init"], cfg["cwd"], LOGS / f"{tool}_init.log")
            if rc != 0:
                raise RuntimeError(f"{tool} init failed. See {LOGS / (tool + '_init.log')}")
            w.writerow([tool, f"{secs:.2f}"])
            print(f"  init (provider download, excluded from results): {tool} {secs:.1f}s", flush=True)


def summarize():
    rows = list(csv.DictReader(open(TIMES)))
    header = ["tool", "n", "apply_mean", "apply_min", "apply_max", "apply_sd",
              "destroy_mean", "destroy_min", "destroy_max", "destroy_sd"]
    out = []
    for tool in TOOLS:
        a = [float(r["apply_s"]) for r in rows if r["tool"] == tool]
        d = [float(r["destroy_s"]) for r in rows if r["tool"] == tool]
        if not a:
            continue
        sd = lambda x: statistics.stdev(x) if len(x) > 1 else 0.0
        out.append([tool, len(a), statistics.mean(a), min(a), max(a), sd(a),
                    statistics.mean(d), min(d), max(d), sd(d)])
    with open(SUMMARY, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows([[r[0], r[1]] + [f"{v:.2f}" for v in r[2:]] for r in out])
    print("\nSummary (seconds)")
    print(f"{'tool':<10} {'n':>2} | {'apply mean':>10} {'min':>7} {'max':>7} | "
          f"{'destroy mean':>12} {'min':>7} {'max':>7}")
    for r in out:
        print(f"{r[0]:<10} {r[1]:>2} | {r[2]:>10.2f} {r[3]:>7.2f} {r[4]:>7.2f} | "
              f"{r[6]:>12.2f} {r[7]:>7.2f} {r[8]:>7.2f}")
    print(f"\nSaved: {SUMMARY}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--skip-init", action="store_true")
    ap.add_argument("--summary-only", action="store_true")
    args = ap.parse_args()

    RESULTS.mkdir(exist_ok=True)
    LOGS.mkdir(exist_ok=True)
    if args.summary_only:
        summarize()
        return

    missing = [t for t, c in TOOLS.items() if shutil.which(c["bin"]) is None]
    if missing:
        sys.exit(f"Missing from PATH: {missing}. Is the venv active?")

    seed = args.seed if args.seed is not None else random.randrange(10**6)
    random.seed(seed)
    (RESULTS / "run_info.txt").write_text(f"seed={seed}\nruns_per_tool={args.runs}\n")
    print(f"Seed {seed}, {args.runs} runs per tool", flush=True)

    try:
        if not args.skip_init:
            print("Timing provider download separately...", flush=True)
            measure_init()
        print("Warm-up runs (not recorded)...", flush=True)
        for tool in TOOLS:
            a, d = one_run(tool, "warmup")
            print(f"  warm-up {tool}: apply {a:.1f}s, destroy {d:.1f}s", flush=True)

        with open(TIMES, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["tool", "run", "apply_s", "destroy_s"])
            for run in range(1, args.runs + 1):
                order = list(TOOLS)
                random.shuffle(order)
                print(f"\nRound {run}/{args.runs}, order: {', '.join(order)}", flush=True)
                for tool in order:
                    a, d = one_run(tool, str(run))
                    w.writerow([tool, run, f"{a:.2f}", f"{d:.2f}"])
                    f.flush()
                    print(f"  {tool:<10} apply {a:6.2f}s   destroy {d:6.2f}s", flush=True)
    except RuntimeError as e:
        print(f"\nERROR: {e}")
        sys.exit(1)

    summarize()


if __name__ == "__main__":
    main()

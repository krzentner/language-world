"""Headless demo for language-world (ICRA 2024).

Three stages, all CPU-only and offline:

1. ``pytest`` on the ``language_world`` package (its tests live in the module).
2. The package's MT10 scripted skill selectors (``SKILL_SELECTORS``) driving
   ``run_scripted_skill`` in Meta-World (MT50-rand, goal observable, 500-step
   episodes), i.e. the hand-written "oracle plans" of the benchmark.
3. Replay of the cached LLM-generated plans of the paper (``llm-skill-mixing``
   branch, ``data/<llm>/<encoding>/<task>-<i>.*``): each plan is decoded, its
   conditions/skills projected onto the supported ones (string edit distance),
   and executed with the scripted skills by the authors' ``ScriptedCondAgent``.
   The measured success rate is compared with the recorded one
   (``<task>-<i>-perf.json``, 100 episodes).

Environment variables: DEMO_EPISODES, DEMO_TASKS, DEMO_PLANS, DEMO_ATTEMPTS,
DEMO_SEED, DEMO_OUT, DEMO_TOL (see the Dockerfile header).
"""

import contextlib
import glob
import io
import json
import os
import random
import sys
import tempfile
import time

import numpy as np

LSM_ROOT = os.environ.get("LSM_ROOT", "/opt/llm-skill-mixing")
sys.path.insert(0, os.path.join(LSM_ROOT, "src"))

import language_world as lw  # noqa: E402
from metaworld.envs import ALL_V2_ENVIRONMENTS_GOAL_OBSERVABLE  # noqa: E402

EPISODES = int(os.environ.get("DEMO_EPISODES", "10"))
SEED = int(os.environ.get("DEMO_SEED", "1111"))
TOL = float(os.environ.get("DEMO_TOL", "0.15"))
PLANS = os.environ.get(
    "DEMO_PLANS", "ulm340b/chain_py,text-davinci-003/basic_py,gpt-3.5-turbo/basic_py_md"
).split(",")
ATTEMPTS = [int(a) for a in os.environ.get("DEMO_ATTEMPTS", "0").split(",")]
_tasks = os.environ.get("DEMO_TASKS", "mt10")
if _tasks == "mt10":
    TASKS = list(lw.MT10_ENV_NAMES)
elif _tasks == "mt50":
    TASKS = list(lw.MT50_ENV_NAMES)
else:
    TASKS = _tasks.split(",")


def log(*args):
    print("[demo]", *args, flush=True)


def make_env(task, seed):
    """Same construction as the experiments' sample_utils.make_env."""
    env = ALL_V2_ENVIRONMENTS_GOAL_OBSERVABLE[f"{task}-v2-goal-observable"](seed)
    env.seeded_rand_vec = True
    env.max_episode_length = 500
    return env


def success_rate(task, act, n_episodes, seed):
    """Fraction of n_episodes (500 steps, no action noise) with info['success'].

    Equivalent to sample_utils.eval_policy(vec_envs=1, noise_scale=0) of the
    experiment code, except that an episode stops at its first success (the
    metric only asks whether success was reached at any step).
    """
    random.seed(seed)
    np.random.seed(seed)
    env = make_env(task, seed)
    successes = []
    for _ in range(n_episodes):
        obs = env.reset()
        success = False
        for _ in range(env.max_episode_length):
            obs, _, _, info = env.step(act(obs))
            if info.get("success", 0) > 0:
                success = True
                break
        successes.append(success)
    return float(np.mean(successes))


def stage_pytest():
    import pytest

    path = os.path.join(os.path.dirname(lw.__file__), "__init__.py")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = pytest.main(["-q", "-p", "no:cacheprovider",
                            "-o", "python_files=__init__.py", path])
    last = (buf.getvalue().strip().splitlines() or ["(no output)"])[-1]
    log("pytest:", last)
    return int(code) == 0, last


def stage_selectors():
    rates = {}
    for task in TASKS:
        if task not in lw.SKILL_SELECTORS:
            continue
        selector = lw.SKILL_SELECTORS[task]

        def act(obs, selector=selector):
            parsed = lw.ParsedObs.from_obs(obs)
            return lw.run_scripted_skill(selector(parsed), parsed)

        t0 = time.time()
        rates[task] = success_rate(task, act, EPISODES, SEED)
        log(f"selector  {task:22s} success {rates[task]:.2f}  ({time.time() - t0:.0f} s)")
    return rates


def plan_file(plan, task, attempt):
    matches = [
        f for f in glob.glob(os.path.join(LSM_ROOT, "data", plan, f"{task}-{attempt}.*"))
        if not f.endswith("-perf.json")
    ]
    return matches[0] if matches else None


def stage_llm_plans():
    from plan_encoding import decode
    from scripted_cond_agent import ScriptedCondAgent, project_plan

    rows = []
    for plan in PLANS:
        for task in TASKS:
            for attempt in ATTEMPTS:
                pfile = plan_file(plan, task, attempt)
                if pfile is None:
                    continue
                perf_path = os.path.join(LSM_ROOT, "data", plan, f"{task}-{attempt}-perf.json")
                with open(perf_path) as f:
                    recorded = json.load(f).get(task)
                decoded = decode(pfile, encoding="guess", task=task).get(task)
                if decoded is None:
                    measured = None
                    n_steps = 0
                else:
                    projected = project_plan(decoded, task)
                    n_steps = len(projected)
                    agent = ScriptedCondAgent(env_name=task, cond_to_scripted_skill=projected)
                    measured = success_rate(task, lambda o, a=agent: a.get_action(o)[0],
                                            EPISODES, SEED)
                rows.append({"plan": plan, "task": task, "attempt": attempt,
                             "plan_steps": n_steps, "recorded": recorded,
                             "measured": measured})
                log(f"plan {plan:26s} {task:22s} #{attempt} steps {n_steps:2d} "
                    f"recorded {recorded if recorded is not None else '-'!s:>4} "
                    f"measured {measured if measured is not None else '-'!s:>4}")
    return rows


def main():
    out_dir = os.environ.get("DEMO_OUT") or tempfile.mkdtemp(prefix="lw_demo_")
    os.makedirs(out_dir, exist_ok=True)
    log(f"tasks={len(TASKS)} episodes={EPISODES} seed={SEED} plans={PLANS} attempts={ATTEMPTS}")

    ok_tests, test_line = stage_pytest()
    sel = stage_selectors()
    rows = stage_llm_plans()

    sel_mean = float(np.mean(list(sel.values()))) if sel else float("nan")
    log(f"scripted selectors: mean success {sel_mean:.2f} over {len(sel)} tasks")
    summary = {}
    ok_plans = True
    for plan in PLANS:
        prs = [r for r in rows if r["plan"] == plan and r["recorded"] is not None
               and r["measured"] is not None]
        if not prs:
            continue
        rec = float(np.mean([r["recorded"] for r in prs]))
        mea = float(np.mean([r["measured"] for r in prs]))
        mad = float(np.mean([abs(r["recorded"] - r["measured"]) for r in prs]))
        summary[plan] = {"n": len(prs), "recorded_mean": rec, "measured_mean": mea,
                         "mean_abs_diff": mad}
        ok_plans &= abs(rec - mea) <= TOL
        log(f"LLM plans {plan:26s} n={len(prs):3d} recorded mean {rec:.3f} "
            f"measured mean {mea:.3f} |diff| {abs(rec - mea):.3f} per-plan MAD {mad:.3f}")

    result = {"pytest": test_line, "selectors": sel, "llm_plans": rows,
              "llm_summary": summary, "episodes": EPISODES, "seed": SEED}
    with open(os.path.join(out_dir, "results.json"), "w") as f:
        json.dump(result, f, indent=1)
    log("results written to", os.path.join(out_dir, "results.json"))

    ok = ok_tests and (not sel or sel_mean >= 0.5) and ok_plans
    log("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

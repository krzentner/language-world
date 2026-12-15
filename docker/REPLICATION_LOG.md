---
venue: ICRA
year: 2024
repo: krzentner__language-world
url: https://github.com/krzentner/language-world
commit: 395b443
paper: Conditionally Combining Robot Skills using Large Language Models
languages: Python
ros: none
upstream_docker: none
replication_files: Dockerfile, docker/demo/run_demo.py
base_image: python:3.8-slim-bookworm
gpu_required: "no"
data: "downloaded: upstream branch llm-skill-mixing at 862267be (GitHub archive; experiment src/, vendored Meta-World, cached LLM plans + recorded success rates of PaLM 2 / GPT-3 / GPT-3.5, ~150 MB); MuJoCo 2.1.0 binaries"
demo: "pytest of the language_world package; its MT10 scripted skill selectors in Meta-World (MT50-rand, goal observable, 500-step episodes); replay of the paper's cached LLM-generated plans with the authors' ScriptedCondAgent + scripted skills, compared with the recorded per-plan success rates"
run_command: docker build --build-arg MAKEFLAGS=-j3 -t osrr/krzentner__language-world:demo . && docker run --rm --cpus=3 -e NVIDIA_VISIBLE_DEVICES=void osrr/krzentner__language-world:demo
result: partial
result_detail: "pytest 130 passed; package selectors solve 9/10 MT10 tasks (door-open 0/10, also 0/10 on Farama Metaworld v2.0.0); cached LLM plans re-executed with scripted skills match the recorded success rates: MT10 x 5 samples (150 plans, 20 ep) PaLM2 chain_py 0.368 vs 0.363, GPT-3 basic_py 0.348 vs 0.347, GPT-3.5 basic_py_md 0.311 vs 0.310; MT50 sample 0 (150 plans) 0.371/0.278/0.197 vs 0.373/0.277/0.200, max per-plan diff 0.25 (20 vs 100 episodes); LLM querying and PCBC/MLP training not run"
fixes: python:3.8-slim-bookworm instead of bullseye (bullseye-security packages 404); MuJoCo 2.1.0 + mujoco-py 2.1.2.14 with Cython<3, compiled at build time and generated/ made world-writable for the non-root user; branch fetched as a GitHub archive (only src/, metaworld/, three LLM data folders); own 500-step episode loop because sample_utils.eval_policy/vec_sample_noisy_policy at the branch head no longer match ScriptedCondAgent.get_actions (env_names argument); pytest needs -o python_files=__init__.py to collect the in-module tests
image_size: 1.14 GB
build_minutes: 7
work_minutes: 110
date: "2026-12-15"
---

## Summary

Partial. `language-world` (main branch) is a small, dependency-free package: MT50 task
descriptions, scripted skills and skill selectors for MT10, and a template-query evaluator over
Meta-World observations. The paper's experiments are in the upstream branch `llm-skill-mixing`:
LLMs (PaLM 2 "ulm340b", GPT-3 text-davinci-003, GPT-3.5-turbo) write conditional plans, which
are run with scripted skills (the LLM comparison figures) and then used to train
Plan-Conditioned Behavioral Cloning (PCBC) policies (the main few-shot results).

The Docker image runs everything that needs neither an LLM API nor training: the package's
tests, its MT10 selectors in Meta-World, and a re-execution of the paper's cached LLM plans with
the authors' `ScriptedCondAgent`. The re-executed success rates agree with the recorded ones to
within 0.005 on average for all three LLMs on MT10 (5 samples per task) and MT50 (first sample).
Querying the LLMs (commercial APIs / internal PaLM 2) and the PCBC / descriptor-conditioned MLP
training (neural network training, out of scope) were not run. CPU only; every container ran
with `--cpus=3`, the build with `MAKEFLAGS=-j3`.

## Repository

- main @ 395b443: `src/language_world/__init__.py` (single module, 1145 lines, tests at the end),
  `pyproject.toml`, `setup.py`. No Dockerfile.
- branch `llm-skill-mixing` @ 862267be: `exps.py` (experiment graph), `src/` (plan encoding,
  `scripted_cond_agent.py`, `metaworld_scripted_skills.py`, `cond_agent.py` (PCBC), `mlp_agent.py`,
  LLM clients), vendored `metaworld/` (mujoco-py), `data/` (prompts, LLM outputs per model /
  encoding / task / sample, `*-perf.json` success rates, PDF figures, PCBC result ndjson).

## Steps

1. Read the README and module; fetched the `llm-skill-mixing` branch to a scratch directory to find
   the experiment code and cached results. `exps.py` shows the scripted-skill LLM evaluation:
   `scripted_cond_agent.py --task=<t> <model>/<enc>/<t>-<i>.<ext> <...>-perf.json`, 100 episodes,
   seed 1111; the figure `scripted_skill_performance.pdf` uses PaLM2 `chain_py`, GPT3 `basic_py`,
   GPT3.5 `basic_py_md`.
2. Wrote `Dockerfile`: MuJoCo 2.1.0, mujoco-py 2.1.2.14 (Cython<3), gym 0.23.1, numpy 1.23.5,
   the branch archive (src, vendored metaworld installed editable, three data folders), the
   package; non-root user `demo`.
3. First build on `python:3.8-slim-bullseye` failed in apt:
   `Failed to fetch http://deb.debian.org/debian-security/pool/updates/main/... 404 Not Found`
   (bullseye security archive gone). Switched to `python:3.8-slim-bookworm`; build OK (~4 min,
   mujoco-py Cython extension compiled at build time, `generated/` chmod a+rwX so the runtime
   user can take mujoco-py's build lock).
4. At the branch head `run_plan_file` -> `sample_utils.eval_policy` is broken (
   `vec_sample_noisy_policy` now calls `policy.get_actions(observations, env_names)` and indexes
   `env_names[i]` with `None`). The version that produced the perf files (commit 1e186ed3) used a
   one-env loop with no noise; the demo reimplements that loop (500 steps, success at any step,
   stops an episode at the first success) and uses the branch's `decode`, `project_plan` and
   `ScriptedCondAgent` unchanged.
5. `pytest src/language_world/__init__.py` reported "no tests ran"; `-o python_files=__init__.py`
   collects them (130 passed). pytest is called in-process (`pytest.main`) to keep the demo free
   of subprocess.
6. Runs: default (MT10, sample 0, 10 episodes, ~3.5 min); MT10 x 5 samples x 3 LLMs (150 plans,
   20 episodes); MT50 sample 0 x 3 LLMs (150 plans, 20 episodes, ~45 min). All PASS.
7. Door-open: the package's selector reaches 0/10. It is identical to the branch's
   `metaworld_scripted_skills.door_open`; tracing shows the gripper oscillating around the handle
   ("put gripper around door handle" <-> "pull door open") and only partly opening the door.
   Same 0/10 with Farama Metaworld v2.0.0 (the repo's declared dev dependency), so it is not a
   Meta-World version issue. Recorded LLM plans for door-open are 0.0 in 184/250 files, i.e. this
   matches the authors' data.
8. pyflakes clean; bandit clean after removing the subprocess call.

## Result

Default run:

```
[demo] tasks=10 episodes=10 seed=1111 plans=['ulm340b/chain_py', 'text-davinci-003/basic_py', 'gpt-3.5-turbo/basic_py_md'] attempts=[0]
[demo] pytest: 130 passed in 71.23s (0:01:11)
[demo] selector  reach                  success 1.00  (0 s)
[demo] selector  door-open              success 0.00  (2 s)
...
[demo] scripted selectors: mean success 0.90 over 10 tasks
[demo] plan ulm340b/chain_py           pick-place             #0 steps  3 recorded 0.97 measured  1.0
[demo] plan text-davinci-003/basic_py  reach                  #0 steps  4 recorded  1.0 measured  1.0
[demo] plan gpt-3.5-turbo/basic_py_md  reach                  #0 steps  2 recorded  0.0 measured  0.0
...
[demo] LLM plans ulm340b/chain_py           n= 10 recorded mean 0.397 measured mean 0.400 |diff| 0.003 per-plan MAD 0.003
[demo] LLM plans text-davinci-003/basic_py  n= 10 recorded mean 0.500 measured mean 0.500 |diff| 0.000 per-plan MAD 0.000
[demo] LLM plans gpt-3.5-turbo/basic_py_md  n= 10 recorded mean 0.300 measured mean 0.300 |diff| 0.000 per-plan MAD 0.000
[demo] RESULT: PASS
```

Larger runs (20 episodes per plan; recorded values are the authors' 100-episode runs):

| set | plans | PaLM2 chain_py (meas / rec) | GPT-3 basic_py | GPT-3.5 basic_py_md |
|---|---|---|---|---|
| MT10, samples 0-4 | 3 x 50 | 0.368 / 0.363 | 0.348 / 0.347 | 0.311 / 0.310 |
| MT50, sample 0 | 3 x 50 | 0.371 / 0.373 | 0.278 / 0.277 | 0.197 / 0.200 |

Per-plan mean absolute difference 0.001-0.015; max 0.25 (MT50) and 0.22 (MT10), 6 of 300 plans
differ by more than 0.1, all intermediate-rate plans where 20 episodes give a noisy estimate.
Most plans are 0.0 or 1.0 in both.

## How to reproduce

```
git clone -b osrr-replication https://github.com/OpenSourceRoboticsRepos/krzentner__language-world.git
cd krzentner__language-world
docker build --build-arg MAKEFLAGS=-j3 -t osrr/krzentner__language-world:demo .
docker run --rm --cpus=3 osrr/krzentner__language-world:demo
# larger runs (results.json in <out>):
docker run --rm --cpus=3 -v <out>:/out -e DEMO_OUT=/out -e DEMO_TASKS=mt50 -e DEMO_EPISODES=20 \
  osrr/krzentner__language-world:demo
docker run --rm --cpus=3 -v <out>:/out -e DEMO_OUT=/out -e DEMO_ATTEMPTS=0,1,2,3,4 -e DEMO_EPISODES=20 \
  osrr/krzentner__language-world:demo
```

(On hosts whose default Docker runtime is nvidia, add `-e NVIDIA_VISIBLE_DEVICES=void`.)

## Limitations / notes

- No LLM was queried: plans are the authors' cached outputs (PaLM 2 is internal; GPT-3
  text-davinci-003 is retired; GPT models need paid API keys). The plan generation step itself is
  therefore not reproduced, only the execution/evaluation of the generated plans.
- PCBC (`cond_agent.py`) and descriptor-conditioned MLP (`mlp_agent.py`) results, the paper's
  main few-/zero-shot numbers, need neural-network training and were not run; their recorded
  ndjson results are in the branch `data/` but were not re-derived.
- Success rates use 10-20 episodes per plan instead of 100 (time); the aggregate agreement is
  still within 0.005. Episodes stop at the first success (same metric).
- The package's door-open skill selector does not solve door-open (0/10) on either the vendored
  or the Farama v2.0.0 Meta-World.
- `ScriptedCondAgent` picks randomly among skills whose conditions hold; the demo seeds Python's
  and NumPy's RNG (`DEMO_SEED`, default 1111) so runs are repeatable.

## Reviewer note (main session, 2026-12-15)
Partial confirmed. Re-executing the authors' cached LLM plans with their scripted skills reproduces the recorded success rates closely (MT10 5 samples, MT50 sample 0: within 0.003). LLM querying (PaLM 2 internal, text-davinci-003 retired, paid APIs not allowed) and the PCBC/MLP few-shot results (neural-network training) were not run. The episode loop is our own copy of the version at 1e186ed3, because eval_policy at the branch head is broken. It runs 10-20 episodes per plan vs 100 in the paper.

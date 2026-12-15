# Headless CPU demo image for language-world
# ("Conditionally Combining Robot Skills using Large Language Models", ICRA 2024).
#
# Contents:
#   * this checkout (the `language_world` package: task descriptions, MT10 scripted
#     skills and skill selectors, query evaluation), installed with pip;
#   * the authors' experiment branch `llm-skill-mixing` (commit 862267be), fetched as a
#     GitHub archive: experiment code (src/), the vendored Meta-World (mujoco-py) and
#     the cached LLM-generated plans with their recorded success rates (data/);
#   * MuJoCo 2.1.0 + mujoco-py 2.1.2.14 (compiled at build time, osmesa headless).
# No GPU, no LLM API key and no network access are needed at run time. No neural
# network is trained.
#
# Build (from the repository root; at most 3 parallel compile jobs):
#   docker build --build-arg MAKEFLAGS=-j3 -t osrr/krzentner__language-world:demo .
#
# Run the default demo (pytest of the package; the package's scripted skill selectors
# on the 10 MT10 tasks of Meta-World; replay of the cached PaLM 2 / GPT-3 / GPT-3.5
# plans with scripted skills on MT10, compared with the recorded success rates;
# prints "[demo] RESULT: PASS|FAIL"):
#   docker run --rm --cpus=3 -e NVIDIA_VISIBLE_DEVICES=void \
#     osrr/krzentner__language-world:demo
# Options (environment variables, see docker/demo/run_demo.py):
#   -e DEMO_EPISODES=10        episodes per task / plan (the paper uses 100)
#   -e DEMO_TASKS=mt10|mt50|drawer-open,push,...
#   -e DEMO_PLANS=ulm340b/chain_py,text-davinci-003/basic_py,gpt-3.5-turbo/basic_py_md
#   -e DEMO_ATTEMPTS=0         which of the 5 cached LLM samples per task (e.g. 0,1,2,3,4)
#   -e DEMO_OUT=/path          where results.json is written (default: a temp dir)
FROM python:3.8-slim-bookworm

ARG MAKEFLAGS=-j3
ARG LSM_COMMIT=862267be4b8d7041855a8c33b59a85a3fbe9d383
ENV MAKEFLAGS=${MAKEFLAGS} \
    MUJOCO_PY_MUJOCO_PATH=/opt/mujoco210 \
    LD_LIBRARY_PATH=/opt/mujoco210/bin \
    MUJOCO_GL=osmesa \
    PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    LSM_ROOT=/opt/llm-skill-mixing

# hadolint ignore=DL3008
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential ca-certificates curl libosmesa6-dev libgl1-mesa-dev \
        libglew-dev libglfw3 patchelf \
    && rm -rf /var/lib/apt/lists/*

# MuJoCo 2.1.0 (Apache-2.0 binaries released by DeepMind)
RUN curl -fsSL https://github.com/google-deepmind/mujoco/releases/download/2.1.0/mujoco210-linux-x86_64.tar.gz \
        | tar -xz -C /opt

# Pinned for the 2022/2023 stack used by the experiments (mujoco-py needs Cython < 3)
RUN pip install "numpy==1.23.5" "cython<3" "mujoco-py==2.1.2.14" "gym==0.23.1" \
        "scipy==1.10.1" "tqdm==4.66.1" "clize==5.0.2" "pytest==7.4.4" \
    && python -c "import mujoco_py; print('mujoco_py', mujoco_py.__version__)" \
    && chmod -R a+rwX "$(python -c 'import mujoco_py, os; print(os.path.dirname(mujoco_py.__file__))')/generated"

# Experiment branch (code, vendored Meta-World and cached plans/results)
RUN mkdir -p ${LSM_ROOT} \
    && curl -fsSL https://github.com/krzentner/language-world/archive/${LSM_COMMIT}.tar.gz \
        | tar -xz -C ${LSM_ROOT} --strip-components=1 \
            language-world-${LSM_COMMIT}/src language-world-${LSM_COMMIT}/metaworld \
            language-world-${LSM_COMMIT}/data/ulm340b language-world-${LSM_COMMIT}/data/text-davinci-003 \
            language-world-${LSM_COMMIT}/data/gpt-3.5-turbo language-world-${LSM_COMMIT}/README.md \
    && pip install --no-deps -e ${LSM_ROOT}/metaworld \
    && python -c "import metaworld; print('metaworld OK')"

COPY . /opt/language-world
RUN pip install --no-deps /opt/language-world \
    && useradd -m -u 1000 demo

USER demo
WORKDIR /home/demo
CMD ["python", "/opt/language-world/docker/demo/run_demo.py"]

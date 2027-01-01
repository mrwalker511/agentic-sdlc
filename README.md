# agentic-sdlc

An agentic software development lifecycle system that routes work between local models (llama.cpp) and frontier models (Vertex AI).

Local models read, draft and run checks. Frontier models plan, take the hard coding and review. Every result is verified by tests before it moves on.

## How a task runs (milestone 1)

1. **Plan:** the frontier model writes a short plan from the task file.
2. **Execute locally:** Pi runs headless on `local-code` in a fresh git worktree and branch.
3. **Verify:** the task's test command runs. Two local failures escalate the task.
4. **Escalate:** Pi runs once more on the `frontier` model, with the failing test output.
5. **Review:** the frontier model reviews the diff and returns a verdict.
6. **Report:** a Markdown report is written to `.sdlc/runs/`, and every call is logged to `.sdlc/calls.db`. With `--open-pr`, the branch is pushed and a draft pull request opened.

## Privacy gate

The gate is on by default and is set in the `privacy` section of `config/sdlc.yaml`.

- **Secret redaction:** anything sent to a frontier model (plan, agent prompt with test output, review diff) has secrets replaced with `[REDACTED:kind]`: private keys, AWS, GitHub, Google, Anthropic, OpenAI and Slack tokens, and `password = ...` style assignments. Local models see the original text.
- **Keep local:** a task stays on the local lane for every step when it is marked `private: true`, when one of its files matches a `private_paths` glob, or when a file in scope already contains a secret.
- **Report:** each run report says why a task was kept local and how many secrets were redacted.

The frontier coding agent reads the worktree itself, so redaction cannot reach files it opens. Private paths and the secret scan of files in scope are what keep those files off the frontier lane.

## Setup

1. **Local models.** Point `scripts/start-llama.sh` at two GGUF files and start it. It runs `llama-server` on port 8081 (`local-fast`) and 8082 (`local-code`).
   ```bash
   LOCAL_FAST_GGUF=~/models/gemma-4-e4b.gguf LOCAL_CODE_GGUF=~/models/gemma-4-26b-a4b.gguf scripts/start-llama.sh
   ```
2. **Gateway.** Set the Gemini model ID in `config/litellm.yaml`, sign in to Google Cloud, then start LiteLLM on port 4000.
   ```bash
   pip install 'litellm[proxy]'
   gcloud auth application-default login
   export VERTEX_PROJECT=your-project VERTEX_LOCATION=us-central1
   litellm --config config/litellm.yaml --port 4000
   ```
3. **Pi.** Merge `config/pi-models.example.json` into `~/.pi/agent/models.json`, so Pi can reach `litellm/local-code` and `litellm/frontier`. Check with `pi --list-models`.
4. **This package.**
   ```bash
   pip install -e '.[dev]'
   ```

## Use

```bash
# Run a task against a repo (add .sdlc/ to that repo's .gitignore first)
sdlc run examples/tasks/add-slugify.md --repo ~/code/some-repo --config config/sdlc.yaml

# Same, then push and open a draft pull request with the GitHub CLI
sdlc run path/to/task.md --repo ~/code/some-repo --config config/sdlc.yaml --open-pr

# How many runs passed, how many on the local lane, and logged frontier cost
sdlc report --repo ~/code/some-repo
```

## First real run

1. Check the setup. `--ping` sends a one-word request to each model, which proves llama-server and Vertex both answer.
   ```bash
   sdlc doctor --ping
   ```
2. Make a practice repo. It is a tiny package whose acceptance tests fail until each task is done.
   ```bash
   scripts/make-practice-repo.sh ~/code/textkit-practice
   ```
3. Run the five practice tasks and get a scorecard: pass or fail, lane, attempts, time and frontier cost per task. It is saved under `.sdlc/evals/` in the practice repo, so you can compare runs after changing a model or a route.
   ```bash
   sdlc eval practice/tasks --repo ~/code/textkit-practice --config config/sdlc.yaml
   ```

Milestone 1 is done when five tasks pass and the report shows the local share and cost.

## Spec stage

`sdlc spec` turns a rough idea into a spec, small task files and acceptance tests, so a feature can go straight into `sdlc eval`.

```bash
sdlc spec examples/ideas/textkit-csv.md --repo ~/code/textkit-practice --config config/sdlc.yaml
```

- **Idea file:** plain Markdown, with optional front matter for `title` and `private: true`.
- **Output:** `specs/<slug>/spec.md` with the summary, acceptance criteria and task list, plus `specs/<slug>/tasks/NN-*.md`, one task file per task.
- **Acceptance tests:** each task gets a test file, written into the repo at the path the task names. Existing files are never overwritten. Read the new tests and commit them before running the tasks, because every run starts from the last commit.
- **Safety checks:** a test command must start with an allowed prefix from `spec.allowed_test_prefixes`, can't chain or redirect commands, and must run its own test file. Paths must stay inside the repo. A bad reply gets one repair attempt, then the command stops.
- **Privacy:** a private idea, or `--local`, uses `local-code` and its task files are marked private. Otherwise secrets are redacted before the idea reaches the frontier model.

## Task file format

```markdown
---
title: Add a slugify helper
files: [src/textutils.py, tests/test_textutils.py]
test: pytest -q tests/test_textutils.py
private: false
---
What to build, in plain words. The test command must pass only when the work is done.
```

## Configuration

`config/sdlc.yaml` sets the model for each role, how many attempts each lane gets, and the executor command. The executor is any CLI that takes a prompt and edits the current folder, so Pi can be swapped for another agent by changing one line.

## Tests

```bash
pytest
```

GitHub Actions runs the tests on Python 3.11 and 3.13 for every pull request and every push to main.

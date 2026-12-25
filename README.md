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

A task marked `private: true` never leaves the local lane: planning, coding and review all use `local-code`, and there is no escalation.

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
3. Run the five practice tasks, then check how many passed on the local lane and what the frontier calls cost.
   ```bash
   for t in practice/tasks/*.md; do sdlc run "$t" --repo ~/code/textkit-practice --config config/sdlc.yaml; done
   sdlc report --repo ~/code/textkit-practice
   ```

Milestone 1 is done when five tasks pass and the report shows the local share and cost.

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

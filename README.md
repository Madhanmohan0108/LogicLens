# LogicLens

A local-first coding tutor CLI. It runs your Python or SQL code, and when something breaks — or even when it runs but the logic is wrong — a locally-hosted AI model (via [LM Studio](https://lmstudio.ai/)) explains *why*, not just *what*.

This is a basic MVP, mainly tested with sample Python and SQL code so far.

## Why local AI

Everything runs through LM Studio on your own machine. No API costs, no code leaving your laptop, works offline. Built and tested on a modest setup (RTX 3050, 4GB VRAM) using a small quantized model.

## What it does

- **Run & diagnose**: point it at a file, it runs it, and if there's an error, a local model explains the root cause and gives a Socratic hint — never the fixed code — so you have to think it through.
- **`watch`**: point it at a single file or an entire project folder, and it auto-diagnoses every time you save. No re-running commands by hand.
- **`review`**: catches logical mistakes even in code that runs fine (wrong approach, missed edge cases, inefficient logic). Explains the issue first; the corrected code is only shown if you explicitly ask for it.
- **`stats`**: tracks your recurring mistake patterns over time (off-by-one, wrong recursion base case, scope shadowing, etc.) so you can see what you actually struggle with.

## Setup

**Requirements**: Python 3.9+ and [LM Studio](https://lmstudio.ai/) with a model loaded and its local server running.

```bash
# Clone and enter the project
git clone https://github.com/Madhanmohan0108/LogicLens.git
cd LogicLens

# Create and activate a virtual environment
python -m venv venv
venv\Scripts\activate        # Windows
source venv/bin/activate     # macOS/Linux

# Install dependencies
pip install -r requirements.txt

# Configure your local model
copy .env.example .env       # Windows
cp .env.example .env         # macOS/Linux
```

Edit `.env` to match your LM Studio setup:

```
LM_STUDIO_BASE_URL=http://localhost:1234/v1
MODEL_NAME=qwen2.5-coder-3b-instruct
SANDBOX_TIMEOUT=5
```

In LM Studio: load a model, then start the local server (**Local Server** tab → **Start Server**).

## Usage

Run all commands from inside `src/`:

```bash
cd src

python cli.py                      # interactive session: pick a language, run files, get diagnoses
python cli.py watch <file>         # watch a single file, auto-diagnose on save
python cli.py watch <folder>       # watch an entire project, auto-diagnose whichever file changes
python cli.py review <file>        # deep review — catches logic issues even without a crash
python cli.py stats                # see your logged mistake patterns
```

Try it against the bundled examples:

```bash
python cli.py review ../examples/crash.py
python cli.py review ../examples/bad_join.sql
```

## Known limitations

- Diagnosis quality depends heavily on the local model's capability. Small models (1B–3B) are good at explaining crashes but can miss subtler logical mistakes (e.g. a `JOIN` that silently drops rows, an off-by-one that doesn't throw an error) — a false "no issues found" is possible.
- `watch` mode only triggers AI analysis on a crash (non-zero exit code or stderr). It won't catch a program that runs cleanly but returns the wrong answer — use `review`, or the interactive session's expected-output comparison, for that.
- Currently only works on files that already exist on disk (Python and SQL). Pasting code directly, and support for more languages, are on the roadmap.

## What's next

- Paste-your-own-code support, so you don't need an existing file to check something.
- Broader language support beyond Python/SQL.

## Tech stack

Python, [Click](https://click.palletsprojects.com/), [Rich](https://github.com/Textualize/rich), [watchdog](https://github.com/gorakhargosh/watchdog), [Pydantic](https://docs.pydantic.dev/), and LM Studio's OpenAI-compatible API.

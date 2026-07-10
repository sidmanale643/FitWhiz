# FitWhiz

Local-first personal-fitness API with a natural-language chat interface. It uses FastAPI, Pydantic contracts, SQLite, a bounded custom tool loop, and OpenRouter for language-model calls.

## Setup and run

```sh
uv sync
uv run uvicorn fitwhiz.main:app --reload
```

Then open `http://127.0.0.1:8000/health`.

Set these values for language-model features:

```sh
export OPEN_ROUTER_API_KEY="..."
export FITWHIZ_OPENROUTER_MODEL="deepseek/deepseek-v4-flash" # optional
export FITWHIZ_DATABASE_PATH="fitwhiz.db" # optional
export FITWHIZ_EXERCISE_DATABASE_PATH="dataset/data/exercises/exercises.sqlite3" # optional
export FITWHIZ_EXERCISE_MEDIA_PATH=".fitwhiz/exercises-media" # optional
export FITWHIZ_LOG_LEVEL="INFO" # optional: DEBUG, INFO, WARNING, ERROR
```

The app runs numbered SQLite migrations automatically at startup. Logs include safe operational metadata such as session IDs, tool names, counts, durations, and provider status codes. They do not include chat content, profile contents, tool arguments or results, or API keys. API errors never include the configured API key.

## API

```sh
curl http://127.0.0.1:8000/health
curl -X POST http://127.0.0.1:8000/v1/chat \
  -H 'content-type: application/json' \
  -d '{"message":"Log an apple"}'
```

`POST /v1/chat` creates or continues an optional `session_id`. Inspect or erase local conversation history with `GET` or `DELETE /v1/sessions/{session_id}`.

`PUT /v1/profile` saves the local profile and calculates BMI, resting and maintenance calories, a daily calorie target, and protein, carbohydrate, and fat targets. The weekly weight-change setting accepts values from `-0.5` to `0.5` kg per week in `0.25` kg steps. Negative values represent weight loss, zero maintains weight, and positive values represent weight gain. `GET /v1/profile` returns the saved profile and current estimates.

## Extending FitWhiz

Prompts are versioned under `src/fitwhiz/prompts/v1`; use `load_prompt` or `compose_prompt`, never runtime prompt edits. Register application tools explicitly with `ToolRegistry` and Pydantic input/output models. Food imports require a name, nutrition values (calories, protein, carbohydrates, fat), aliases, portions, and provenance; the catalog importer validates all of these fields.

Writes are drafts. Food, workout, profile, measurement, target, and plan changes become durable only after confirmation.

## Verify

```sh
uv run python smoke.py
uv build --wheel
```

## Indian nutrition agent tools

FitWhiz registers read-only nutrition and health tools from `tools/` when the application starts. The agent can search the persistent dataset, retrieve complete food and source records, calculate meals, compare foods, list categories, inspect dataset status, and calculate BMI, BMR, daily calorie targets, macro targets, and an adult healthy-weight reference range. The tools read `dataset/data/nutrition/indian_food_nutrition.sqlite3` without changing the canonical YAML data.

Set `FITWHIZ_NUTRITION_DATABASE_PATH` to use a different generated SQLite file.

## Exercise catalog

FitWhiz uses the [hasaneyldrm exercise dataset](https://github.com/hasaneyldrm/exercises-dataset) for workout and template suggestions. The local catalog is pinned to commit `118e4bd6b14da6df0e36605d7169b65db18389a4` and contains 1,324 exercise names, equipment types, body parts, target muscles, and English instructions.

Build the searchable SQLite catalog and populate the ignored local media cache with:

```sh
uv run python dataset/scripts/sync_exercise_dataset.py
```

The generated metadata database is written to `dataset/data/exercises/exercises.sqlite3`. Licensed thumbnails and GIFs are written to `.fitwhiz/exercises-media` so roughly 131 MB of media does not enter normal Git history. The application still supports search and custom exercise logging if individual media files are unavailable. To update the dataset, change the pinned commit deliberately and run the command again. FitWhiz never fetches exercise data at runtime.

The dataset structure, metadata, and instruction text are MIT licensed. Exercise images and GIFs are owned by Gym visual and are not covered by that MIT license. Distributing or displaying them requires separate written permission from Gym visual, they must remain at 180×180 resolution, and every display must retain `© Gym visual — https://gymvisual.com/` attribution. Running the sync command assumes you have those rights.

The complete upstream copyright, MIT terms, and media exception are retained in `dataset/data/exercises/THIRD_PARTY_LICENSE.txt`.

## Personal profile

Edit `profile.md` and fill in only the details you want FitWhiz to use. It provides optional context such as age, height, weight, goals, diet preferences, health considerations, and workout constraints. `profile.md` is ignored by Git because it can contain personal information. Set `FITWHIZ_PROFILE_PATH` to use a profile file in a different location.

---
name: deploy-cloudrun
description: Build and deploy the Biometric Security System to Cloud Run as the biometric-scout-gemini4 service.
disable-model-invocation: true
---

# Deploying to Cloud Run

Target service: `biometric-scout-gemini4`, image `gcr.io/${PROJECT_ID}/biometric-scout-gemini4`, `--allow-unauthenticated`.

$ARGUMENTS

## Confirm before you start

Deployment is outward-facing and billed. Confirm with the user which project and region you're deploying to before running anything, and echo back the resolved values.

## Where the values come from

Nothing needs to be exported for a default deploy.

**`PROJECT_ID` cannot be overridden from the shell.** `build.sh:12` and `deploy.sh:16` both do `PROJECT_ID=$(<"$PROJECT_ID_FILE")` unconditionally, so an exported `PROJECT_ID` is silently ignored and the deploy targets whatever `~/project_id.txt` names. This is a billed, `--allow-unauthenticated` deploy — **read that file and echo its contents to the user before running anything**, and never confirm a project the user named without checking it against the file. To actually retarget, edit `~/project_id.txt`.

The rest genuinely are `${VAR:-default}` and do respond to the shell: `SERVICE_NAME=biometric-scout-gemini4`, `REGION=us-central1`, `IMAGE_PATH=gcr.io/${PROJECT_ID}/${SERVICE_NAME}`, `SECRET_NAME=gemini-api-key`. `make endpoint` shares the `SERVICE_NAME`/`REGION` defaults.

## The API key never travels on a command line

`deploy.sh` syncs `~/gemini.key` into Secret Manager (creating the secret and adding a version only when the value actually changed), grants the Cloud Run runtime SA `roles/secretmanager.secretAccessor`, and wires it in with `--set-secrets`, mapping `GOOGLE_API_KEY`, `GEMINI_API_KEY`, and `GEMINI_KEY` to the same secret. **Never reintroduce the key as a `--set-env-vars` value or a build substitution** — both are readable after the fact, from the revision spec and from retained build history.

`--set-env-vars` replaces the entire environment, so all four plain variables go in one comma-separated flag. Repeating the flag keeps only the last occurrence.

## The image build depends on overrides.txt

`Dockerfile` installs with `uv pip install --system --override overrides.txt -r requirements.txt`. The `--override` is load-bearing, not decoration: `requirements.txt` pins `websockets==17.0.1` while `google-adk==2.16.0` declares `websockets>=15.0.1,<16`, so without it uv fails with *"No solution found … your requirements are unsatisfiable"* and the image never builds.

Two consequences when touching the build:

- `overrides.txt` must reach the build context. It is not listed in `.gcloudignore` or `.dockerignore`; keep it that way, or `COPY requirements.txt overrides.txt ./` fails.
- Don't "simplify" the install line back to a plain `-r requirements.txt`. That is the state this was in when both deploy paths were broken.

## Two paths

**Manual (`make build` + `make deploy`).** `build.sh` runs `gcloud builds submit . --tag "${IMAGE_PATH}"`. `Dockerfile` is checked in and is the source of truth — the script used to regenerate it from a heredoc and silently discard hand edits, but no longer does.

**Cloud Build (single step).**
```
gcloud builds submit --config cloudbuild.yaml
```
Defaults: `_SERVICE_NAME=biometric-scout-gemini4`, `_REGION=us-central1`, `_SECRET_NAME=gemini-api-key`, timeout 800s. It builds, pushes, and deploys with the same `--set-secrets` wiring. `deploy.sh` must have run at least once to create the secret and the IAM binding.

## Verify

1. `make endpoint` to get the URL (same `SERVICE_NAME`/`REGION` defaults as the deploy).
2. Fetch `/` and confirm the SPA is served — if the build stage didn't produce `frontend/dist`, the container starts healthy but serves no UI.
3. Open a WebSocket to `/ws/{user_id}/{session_id}` to confirm the Live connection works, not just that the container is up.

`main.py` hardcodes port 8080 and ignores Cloud Run's `$PORT`. This works only because 8080 is the default — if a revision is configured with a different container port, it will fail to become ready.

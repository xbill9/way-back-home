import os

from dotenv import load_dotenv
from google import genai

# Load environment variables. Searches the working directory upward, so this
# picks up the repo-root .env written by init.sh / set_env.sh.
load_dotenv()

api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
if not api_key:
    print("Error: GOOGLE_API_KEY or GEMINI_API_KEY not found in environment.")
    raise SystemExit(1)

# google-genai 3.x defaults to API version v1, whose model list carries no Live
# models at all (2026-12-06: 28 models, none Live). v1beta lists them.
client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})

live = sorted(
    (
        m
        for m in client.models.list()
        if "bidiGenerateContent" in (m.supported_actions or [])
    ),
    key=lambda m: m.name,
)
print(f"{'Model Name':<52} | Display name")
print("-" * 90)
for model in live:
    print(f"{model.name:<52} | {model.display_name}")
print(f"\n{len(live)} models support bidiGenerateContent (the Live API).")

#!/usr/bin/env bash
# Deploy or update the Docker Space for Advanced RAG (root Dockerfile).
#
# Prerequisites:
#   - HF_TOKEN: Hugging Face token with write access (Settings -> Access Tokens)
#   - GOOGLE_API_KEY: required locally so you do not deploy without a key handy;
#     the Space itself must also have secret GOOGLE_API_KEY set in
#     Space Settings -> Secrets (never commit this value).
#
# Optional:
#   HF_USER          Hugging Face username (auto-detected via whoami if omitted)
#   SPACE_NAME       Space repo name (default: advanced-rag-qa)
#   HF_SPACE_SDK     Space SDK (default: docker)
#
# Usage:
#   export HF_TOKEN=hf_...
#   export GOOGLE_API_KEY=...
#   ./scripts/deploy_hf_space.sh

set -euo pipefail

SPACE_NAME="${SPACE_NAME:-advanced-rag-qa}"
HF_SPACE_SDK="${HF_SPACE_SDK:-docker}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ -z "${HF_TOKEN:-}" ]]; then
  echo "ERROR: HF_TOKEN is required (Hugging Face write token)." >&2
  exit 1
fi

if [[ -z "${GOOGLE_API_KEY:-}" ]]; then
  echo "ERROR: GOOGLE_API_KEY is required in your shell for deploy checks." >&2
  echo "Also add GOOGLE_API_KEY as a Space secret after deploy." >&2
  exit 1
fi

export HUGGING_FACE_HUB_TOKEN="${HF_TOKEN}"

if ! command -v python3 >/dev/null 2>&1 && ! command -v python >/dev/null 2>&1; then
  echo "ERROR: python is required (huggingface_hub)." >&2
  exit 1
fi

PY="${PYTHON:-}"
if [[ -z "$PY" ]]; then
  if command -v python3 >/dev/null 2>&1; then PY=python3; else PY=python; fi
fi

HF_USER="${HF_USER:-}"
if [[ -z "$HF_USER" ]]; then
  HF_USER="$("$PY" - <<'PY'
from huggingface_hub import HfApi
import os
print(HfApi(token=os.environ["HF_TOKEN"]).whoami()["name"])
PY
)"
fi

REPO_ID="${HF_USER}/${SPACE_NAME}"
echo "[deploy] Target Space: https://huggingface.co/spaces/${REPO_ID}"

"$PY" - <<PY
from huggingface_hub import HfApi
import os

api = HfApi(token=os.environ["HF_TOKEN"])
repo_id = "${REPO_ID}"
sdk = "${HF_SPACE_SDK}"

try:
    api.repo_info(repo_id=repo_id, repo_type="space")
    print(f"[deploy] Space exists: {repo_id}")
except Exception:
    print(f"[deploy] Creating Docker Space: {repo_id}")
    api.create_repo(
        repo_id=repo_id,
        repo_type="space",
        space_sdk=sdk,
        private=False,
    )
PY

echo "[deploy] Uploading repository files to Space (this may take a few minutes)..."
cd "${ROOT_DIR}"

if command -v huggingface-cli >/dev/null 2>&1; then
  huggingface-cli upload "${REPO_ID}" . . \
    --repo-type space \
    --commit-message "Deploy Advanced RAG Space" \
    --exclude ".git/*" \
    --exclude "**/__pycache__/**" \
    --exclude "**/.next/**" \
    --exclude ".venv/**" \
    --exclude "qdrant_storage/**" \
    --exclude "uploaded_documents/**" \
    --exclude "*.db" \
    --exclude "frontend/node_modules/**"
elif command -v hf >/dev/null 2>&1; then
  hf upload "${REPO_ID}" . . \
    --repo-type space \
    --commit-message "Deploy Advanced RAG Space" \
    --exclude ".git/*" \
    --exclude "**/__pycache__/**" \
    --exclude "**/.next/**" \
    --exclude ".venv/**" \
    --exclude "qdrant_storage/**" \
    --exclude "uploaded_documents/**" \
    --exclude "*.db" \
    --exclude "frontend/node_modules/**"
else
  "$PY" - <<PY
from huggingface_hub import HfApi
import os

api = HfApi(token=os.environ["HF_TOKEN"])
api.upload_folder(
    folder_path=r"${ROOT_DIR}",
    repo_id="${REPO_ID}",
    repo_type="space",
    commit_message="Deploy Advanced RAG Space",
    ignore_patterns=[
        ".git/*", "**/__pycache__/**", "**/.next/**", ".venv/**",
        "qdrant_storage/**", "uploaded_documents/**", "*.db",
        "frontend/node_modules/**",
    ],
)
print("[deploy] Upload complete via huggingface_hub.")
PY
fi

cat <<EOF

[deploy] Done.

IMPORTANT — Space secrets (Hugging Face UI):
  1. Open https://huggingface.co/spaces/${REPO_ID}/settings
  2. Add secret: GOOGLE_API_KEY = your Google AI Studio key
  3. Restart the Space if the build already finished without the secret

Space URL: https://huggingface.co/spaces/${REPO_ID}

EOF
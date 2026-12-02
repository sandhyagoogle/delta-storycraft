#!/usr/bin/env bash
set -euo pipefail

# StoryCraft — Secure Studio Password Hash Provisioner (GCP Secret Manager)
# Hashes a chosen studio password with memory-hard scrypt + 16-byte CSPRNG salt and stores
# ONLY the salted hash in GCP Secret Manager (never stores or echoes plaintext passwords).
#
# Usage:
#   ./scripts/set_studio_password.sh <GCP_PROJECT_ID>

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <GCP_PROJECT_ID>" >&2
  exit 1
fi

PROJECT_ID="$1"
REGION="${2:-us-central1}"
SERVICE_NAME="storycraft"
SECRET_NAME="storycraft-studio-password-hash"
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON_BIN="${REPO_ROOT}/.venv/bin/python"
if [[ ! -x "$PYTHON_BIN" ]]; then
  PYTHON_BIN="python3"
fi

GCLOUD_BIN="${GCLOUD_BIN:-gcloud}"
if ! command -v "$GCLOUD_BIN" >/dev/null 2>&1; then
  if [[ -x "$HOME/google-cloud-sdk/bin/gcloud" ]]; then
    GCLOUD_BIN="$HOME/google-cloud-sdk/bin/gcloud"
  else
    echo "Error: gcloud CLI not found in PATH." >&2
    exit 1
  fi
fi

read -r -s -p "Enter new StoryCraft studio password (min 8 chars, 12+ recommended): " PWD_1
echo ""
read -r -s -p "Confirm studio password: " PWD_2
echo ""

if [[ "$PWD_1" != "$PWD_2" ]]; then
  echo "Error: Passwords do not match." >&2
  exit 1
fi

HASH_VAL="$(STUDIO_NEW_PWD="$PWD_1" PYTHONPATH="$REPO_ROOT" "$PYTHON_BIN" -c 'import os; from app.security import hash_studio_password; print(hash_studio_password(os.environ["STUDIO_NEW_PWD"]), end="")')"
unset PWD_1 PWD_2

if ! "$GCLOUD_BIN" secrets describe "$SECRET_NAME" --project="$PROJECT_ID" >/dev/null 2>&1; then
  "$GCLOUD_BIN" secrets create "$SECRET_NAME" --replication-policy="automatic" --project="$PROJECT_ID" >/dev/null
fi

printf '%s' "$HASH_VAL" | "$GCLOUD_BIN" secrets versions add "$SECRET_NAME" --data-file=- --project="$PROJECT_ID" >/dev/null
unset HASH_VAL

echo "Stored salted scrypt password hash in GCP Secret Manager (${PROJECT_ID}/${SECRET_NAME})."

if "$GCLOUD_BIN" run services describe "$SERVICE_NAME" --project="$PROJECT_ID" --region="$REGION" >/dev/null 2>&1; then
  echo "Rolling a fresh Cloud Run revision (${SERVICE_NAME} / ${REGION}) so the new password takes effect immediately..."
  "$GCLOUD_BIN" run services update "$SERVICE_NAME" \
    --quiet \
    --project="$PROJECT_ID" \
    --region="$REGION" \
    --update-env-vars="STUDIO_PASSWORD_ROTATED_AT=$(date +%s)" >/dev/null
  echo "Done! Your new password is now active on Cloud Run."
else
  echo "Cloud Run service '${SERVICE_NAME}' not yet deployed — deploy with ./scripts/deploy_cloudrun.sh ${PROJECT_ID}."
fi

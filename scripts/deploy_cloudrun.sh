#!/usr/bin/env bash
set -euo pipefail

# StoryCraft — Cloud Run Deployment Script (Google Cloud IAP or Password Screen + GCS Vault + SQLite Sync)
# Usage:
#   ./scripts/deploy_cloudrun.sh <GCP_PROJECT_ID> [REGION=us-central1] [GEMINI_AUTH_MODE=vertex|api_key] [ACCESS=iap|public|private]

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <GCP_PROJECT_ID> [REGION=us-central1] [GEMINI_AUTH_MODE=vertex|api_key] [ACCESS=iap|public|private]" >&2
  exit 1
fi

PROJECT_ID="$1"
REGION="${2:-us-central1}"
AUTH_MODE="${3:-vertex}"
ACCESS_MODE="${4:-iap}"
SERVICE_NAME="storycraft"
BUCKET_NAME="${PROJECT_ID}-storycraft-media"
SA_EMAIL="storycraft-runner@${PROJECT_ID}.iam.gserviceaccount.com"
PASSWORD_SECRET_NAME="storycraft-studio-password-hash"
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"

GCLOUD_BIN="${GCLOUD_BIN:-gcloud}"
if ! command -v "$GCLOUD_BIN" >/dev/null 2>&1; then
  if [[ -x "$HOME/google-cloud-sdk/bin/gcloud" ]]; then
    GCLOUD_BIN="$HOME/google-cloud-sdk/bin/gcloud"
  else
    echo "Error: gcloud CLI not found in PATH." >&2
    exit 1
  fi
fi

SECRETS_ARG="STUDIO_SESSION_SECRET=storycraft-session-secret:latest"
PW_REQUIRED="false"
AUTH_FLAG="--no-allow-unauthenticated"

if [[ "$ACCESS_MODE" != "iap" ]]; then
  if ! "$GCLOUD_BIN" secrets describe "$PASSWORD_SECRET_NAME" --project="$PROJECT_ID" >/dev/null 2>&1; then
    echo "Error: Secret '${PASSWORD_SECRET_NAME}' not found in project '${PROJECT_ID}'." >&2
    echo "Run ./scripts/set_studio_password.sh ${PROJECT_ID} first to store a salted scrypt password hash." >&2
    exit 1
  fi
  SECRETS_ARG="${SECRETS_ARG},STUDIO_PASSWORD_HASH=${PASSWORD_SECRET_NAME}:latest"
  PW_REQUIRED="true"
  if [[ "$ACCESS_MODE" == "public" ]]; then
    AUTH_FLAG="--allow-unauthenticated"
  fi
fi

USE_SM="false"
if [[ "$AUTH_MODE" == "api_key" ]]; then
  SECRETS_ARG="${SECRETS_ARG},GEMINI_API_KEY=storycraft-gemini-api-key:latest"
  USE_SM="true"
fi

echo "==> Deploying StoryCraft to Cloud Run (${PROJECT_ID} / ${REGION} / access=${ACCESS_MODE})..."
# Single instance (--max-instances=1) keeps in-memory sessions, SSE live job progress, and SQLite consistent.
"$GCLOUD_BIN" run deploy "$SERVICE_NAME" \
  --quiet \
  --project="$PROJECT_ID" \
  --region="$REGION" \
  --source="$REPO_ROOT" \
  --service-account="$SA_EMAIL" \
  --memory=2Gi \
  --cpu=2 \
  --timeout=900 \
  --concurrency=16 \
  --min-instances=0 \
  --max-instances=1 \
  "$AUTH_FLAG" \
  --set-env-vars="GCP_PROJECT_ID=${PROJECT_ID},GCP_LOCATION=global,GEMINI_AUTH_MODE=${AUTH_MODE},GCS_BUCKET_NAME=${BUCKET_NAME},STORAGE_BACKEND=gcs,GCP_USE_SECRET_MANAGER=${USE_SM},STUDIO_MOCK_MODE=false,STUDIO_HTTPS=true,STUDIO_PASSWORD_REQUIRED=${PW_REQUIRED},SYNC_DB_TO_GCS=true" \
  --set-secrets="$SECRETS_ARG"

SERVICE_URL="$("$GCLOUD_BIN" run services describe "$SERVICE_NAME" --project="$PROJECT_ID" --region="$REGION" --format='value(status.url)')"
echo ""
echo "StoryCraft deployed successfully!"
echo "  URL: ${SERVICE_URL}"
if [[ "$ACCESS_MODE" == "iap" ]]; then
  echo "  Protected by Google Cloud Identity-Aware Proxy (IAP) — no app password screen."
elif [[ "$ACCESS_MODE" == "private" ]]; then
  echo "  Private IAM mode — access via Cloud Run proxy:"
  echo "    $GCLOUD_BIN run services proxy ${SERVICE_NAME} --project=${PROJECT_ID} --region=${REGION} --port=8000"
else
  echo "  Protected by StoryCraft's server-side scrypt Password Lock Screen."
fi

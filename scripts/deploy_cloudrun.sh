#!/usr/bin/env bash
set -euo pipefail

# StoryCraft — Cloud Run Deployment Script
# Usage:
#   ./scripts/deploy_cloudrun.sh <GCP_PROJECT_ID> [REGION=us-central1] [GEMINI_AUTH_MODE=vertex|api_key]

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <GCP_PROJECT_ID> [REGION=us-central1] [GEMINI_AUTH_MODE=vertex|api_key]" >&2
  exit 1
fi

PROJECT_ID="$1"
REGION="${2:-us-central1}"
AUTH_MODE="${3:-vertex}"
SERVICE_NAME="storycraft"
BUCKET_NAME="${PROJECT_ID}-storycraft-media"
SA_EMAIL="storycraft-runner@${PROJECT_ID}.iam.gserviceaccount.com"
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
USE_SM="false"
if [[ "$AUTH_MODE" == "api_key" ]]; then
  SECRETS_ARG="${SECRETS_ARG},GEMINI_API_KEY=storycraft-gemini-api-key:latest"
  USE_SM="true"
fi

echo "==> Deploying StoryCraft to Cloud Run (${PROJECT_ID} / ${REGION})..."
"$GCLOUD_BIN" run deploy "$SERVICE_NAME" \
  --project="$PROJECT_ID" \
  --region="$REGION" \
  --source="$REPO_ROOT" \
  --service-account="$SA_EMAIL" \
  --memory=2Gi \
  --cpu=2 \
  --timeout=900 \
  --concurrency=8 \
  --min-instances=0 \
  --max-instances=3 \
  --no-allow-unauthenticated \
  --set-env-vars="GCP_PROJECT_ID=${PROJECT_ID},GCP_LOCATION=global,GEMINI_AUTH_MODE=${AUTH_MODE},GCS_BUCKET_NAME=${BUCKET_NAME},STORAGE_BACKEND=gcs,GCP_USE_SECRET_MANAGER=${USE_SM},STUDIO_MOCK_MODE=false,STUDIO_HTTPS=true" \
  --set-secrets="$SECRETS_ARG"

echo ""
echo "StoryCraft deployed privately (--no-allow-unauthenticated)."
echo "Access it securely via Cloud Run proxy:"
echo "  $GCLOUD_BIN run services proxy ${SERVICE_NAME} --project=${PROJECT_ID} --region=${REGION} --port=8000"

#!/usr/bin/env bash
# Deploy p01 to Cloud Run (private, scales to zero). Run from the repo root after `gcloud auth login`.
#   PROJECT_ID=<project> bash projects/p01-gcp-agentic-rag-security/deploy/deploy_cloud_run.sh
# Optional: REGION (Cloud Run, default asia-south1), LLM_MODEL, LLM_REGION (Vertex, default global),
#           QDRANT_URL (default ':memory:' = sample policies loaded at startup; set a Qdrant Cloud URL
#           and create the qdrant-api-key secret to use a real cluster).
set -euo pipefail
PROJECT_ID=${PROJECT_ID:?set PROJECT_ID}
REGION=${REGION:-asia-south1}
LLM_MODEL=${LLM_MODEL:-gemini-3-flash-preview}
LLM_REGION=${LLM_REGION:-global}
QDRANT_URL=${QDRANT_URL:-:memory:}
REPO=genai-projects
SERVICE=p01-secure-agentic-rag
IMAGE=$REGION-docker.pkg.dev/$PROJECT_ID/$REPO/$SERVICE:$(git rev-parse --short HEAD 2>/dev/null || date +%s)

gcloud config set project "$PROJECT_ID"
gcloud services enable run.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com \
  aiplatform.googleapis.com secretmanager.googleapis.com storage.googleapis.com

# 1. Artifact Registry repo (idempotent)
gcloud artifacts repositories describe $REPO --location "$REGION" >/dev/null 2>&1 || \
  gcloud artifacts repositories create $REPO --repository-format=docker --location "$REGION"

# 2. Service account with least privilege: Vertex AI user + read the ingest bucket + read secrets
SA=$SERVICE-sa@$PROJECT_ID.iam.gserviceaccount.com
gcloud iam service-accounts describe "$SA" >/dev/null 2>&1 || \
  gcloud iam service-accounts create $SERVICE-sa --display-name "$SERVICE runtime"
for role in roles/aiplatform.user roles/secretmanager.secretAccessor roles/storage.objectViewer; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$SA" --role $role \
    --condition=None --quiet >/dev/null
done

# 3. Build with Cloud Build and push to Artifact Registry (.gcloudignore keeps .env and .venv out).
#    A dedicated build service account: read the uploaded source, push the image, write build logs.
BUILD_SA=$SERVICE-build@$PROJECT_ID.iam.gserviceaccount.com
gcloud iam service-accounts describe "$BUILD_SA" >/dev/null 2>&1 || \
  gcloud iam service-accounts create $SERVICE-build --display-name "$SERVICE Cloud Build"
for role in roles/storage.objectViewer roles/artifactregistry.writer roles/logging.logWriter; do
  gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$BUILD_SA" --role $role \
    --condition=None --quiet >/dev/null
done
gcloud builds submit . --region "$REGION" \
  --service-account "projects/$PROJECT_ID/serviceAccounts/$BUILD_SA" \
  --config projects/p01-gcp-agentic-rag-security/deploy/cloudbuild.yaml --substitutions "_IMAGE=$IMAGE"

# 4. Deploy: private, min 0 instances (scales to zero), max 2
SECRETS=()
if [[ "$QDRANT_URL" != ":memory:" ]]; then SECRETS=(--set-secrets QDRANT_API_KEY=qdrant-api-key:latest); fi
gcloud run deploy $SERVICE --image "$IMAGE" --region "$REGION" --service-account "$SA" \
  --no-allow-unauthenticated --min-instances 0 --max-instances 2 --memory 2Gi --cpu 1 \
  --set-env-vars "^@^LLM_PROVIDER=vertex@LLM_MODEL=$LLM_MODEL@EMBEDDING_MODEL=text-embedding-005@GCP_PROJECT=$PROJECT_ID@GCP_REGION=$LLM_REGION@QDRANT_URL=$QDRANT_URL@QDRANT_COLLECTION=bank_policies@AUDIT_LOG_PATH=/tmp/audit.log.jsonl" \
  ${SECRETS[@]+"${SECRETS[@]}"}

URL=$(gcloud run services describe $SERVICE --region "$REGION" --format 'value(status.url)')
echo "Deployed: $URL"
echo "Test: curl -H \"Authorization: Bearer \$(gcloud auth print-identity-token)\" $URL/health"

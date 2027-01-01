#!/usr/bin/env bash
# Deploy p08 to Cloud Run as two private services from one image: the LegacyOMS simulator and the support agent.
# Run from the repo root after `gcloud auth login`:
#   PROJECT_ID=<project> bash projects/p08-fde-legacy-integration/deploy/deploy_cloud_run.sh
# Optional: REGION (default asia-south1), LLM_MODEL (default gemini-3-flash-preview), LLM_REGION (default global).
# Both services are private. The agent calls LegacyOMS with a Google ID token (run.invoker on that service only)
# plus the X-LEGACY-KEY from Secret Manager. Min 0 instances: no cost when idle.
set -euo pipefail
PROJECT_ID=${PROJECT_ID:?set PROJECT_ID}
REGION=${REGION:-asia-south1}
LLM_MODEL=${LLM_MODEL:-gemini-3-flash-preview}
LLM_REGION=${LLM_REGION:-global}
REPO=genai-projects
LEGACY=p08-legacy-oms
AGENT=p08-support-agent
SECRET=p08-legacy-key
IMAGE=$REGION-docker.pkg.dev/$PROJECT_ID/$REPO/p08:$(git rev-parse --short HEAD 2>/dev/null || date +%s)

gcloud config set project "$PROJECT_ID"
gcloud services enable run.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com \
  aiplatform.googleapis.com secretmanager.googleapis.com

gcloud artifacts repositories describe $REPO --location "$REGION" >/dev/null 2>&1 || \
  gcloud artifacts repositories create $REPO --repository-format=docker --location "$REGION"

# New service accounts take a few seconds to appear in IAM: retry bindings
retry() { for i in 1 2 3 4 5 6; do "$@" && return 0; echo "retrying in 10 s ($i)"; sleep 10; done; return 1; }

# 1. The legacy key: random value, stored only in Secret Manager
gcloud secrets describe $SECRET >/dev/null 2>&1 || \
  openssl rand -hex 24 | tr -d '\n' | gcloud secrets create $SECRET --data-file=- --replication-policy=automatic

# 2. One runtime service account per service; each may read only this secret
for svc in $LEGACY $AGENT; do
  gcloud iam service-accounts describe "$svc-sa@$PROJECT_ID.iam.gserviceaccount.com" >/dev/null 2>&1 || \
    gcloud iam service-accounts create "$svc-sa" --display-name "$svc runtime"
  retry gcloud secrets add-iam-policy-binding $SECRET --member "serviceAccount:$svc-sa@$PROJECT_ID.iam.gserviceaccount.com" \
    --role roles/secretmanager.secretAccessor --condition=None --quiet >/dev/null
done
retry gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$AGENT-sa@$PROJECT_ID.iam.gserviceaccount.com" \
  --role roles/aiplatform.user --condition=None --quiet >/dev/null

# 3. Build once with a dedicated build service account
BUILD_SA=p08-build@$PROJECT_ID.iam.gserviceaccount.com
gcloud iam service-accounts describe "$BUILD_SA" >/dev/null 2>&1 || \
  gcloud iam service-accounts create p08-build --display-name "p08 Cloud Build"
for role in roles/storage.objectViewer roles/artifactregistry.writer roles/logging.logWriter; do
  retry gcloud projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$BUILD_SA" --role $role \
    --condition=None --quiet >/dev/null
done
gcloud builds submit . --region "$REGION" --service-account "projects/$PROJECT_ID/serviceAccounts/$BUILD_SA" \
  --config projects/p08-fde-legacy-integration/deploy/cloudbuild.yaml --substitutions "_IMAGE=$IMAGE"

COMMON=(--image "$IMAGE" --region "$REGION" --no-allow-unauthenticated --min-instances 0 --max-instances 2
        --memory 1Gi --cpu 1 --set-secrets "LEGACY_KEY=$SECRET:latest")

# 4. LegacyOMS simulator (SQLite in /tmp: resets when the instance restarts)
gcloud run deploy $LEGACY "${COMMON[@]}" --service-account "$LEGACY-sa@$PROJECT_ID.iam.gserviceaccount.com" \
  --set-env-vars "SERVICE=legacy,LEGACY_DB=/tmp/legacy.db"
LEGACY_URL=$(gcloud run services describe $LEGACY --region "$REGION" --format 'value(status.url)')

# 5. Only the agent may call LegacyOMS
retry gcloud run services add-iam-policy-binding $LEGACY --region "$REGION" \
  --member "serviceAccount:$AGENT-sa@$PROJECT_ID.iam.gserviceaccount.com" --role roles/run.invoker --quiet >/dev/null

# 6. Support agent
gcloud run deploy $AGENT "${COMMON[@]}" --service-account "$AGENT-sa@$PROJECT_ID.iam.gserviceaccount.com" \
  --set-env-vars "^@^SERVICE=agent@LLM_PROVIDER=vertex@LLM_MODEL=$LLM_MODEL@GCP_PROJECT=$PROJECT_ID@GCP_REGION=$LLM_REGION@LEGACY_URL=$LEGACY_URL@LEGACY_AUDIENCE=$LEGACY_URL@TURN_LOG=/tmp/turns.jsonl"

AGENT_URL=$(gcloud run services describe $AGENT --region "$REGION" --format 'value(status.url)')
echo "LegacyOMS: $LEGACY_URL"
echo "Agent:     $AGENT_URL"
echo "Test: curl -H \"Authorization: Bearer \$(gcloud auth print-identity-token)\" $AGENT_URL/health"

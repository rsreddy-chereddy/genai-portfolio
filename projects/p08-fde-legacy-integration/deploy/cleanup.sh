#!/usr/bin/env bash
# Remove everything deploy_cloud_run.sh created for p08 (images in Artifact Registry are kept).
set -uo pipefail
PROJECT_ID=${PROJECT_ID:?set PROJECT_ID}; REGION=${REGION:-asia-south1}
for s in p08-support-agent p08-legacy-oms; do gcloud run services delete $s --region "$REGION" --quiet; done
gcloud secrets delete p08-legacy-key --quiet
for sa in p08-support-agent-sa p08-legacy-oms-sa p08-build; do
  gcloud iam service-accounts delete "$sa@$PROJECT_ID.iam.gserviceaccount.com" --quiet
done

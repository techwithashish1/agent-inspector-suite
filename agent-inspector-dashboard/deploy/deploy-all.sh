#!/usr/bin/env bash
# End-to-end deploy: backend SAM stack, then the frontend static site,
# wiring the backend's outputs into the frontend's runtime config.json.
# Creates no S3 buckets - the frontend bucket must already exist.
#
# Usage: ./deploy-all.sh <frontend-bucket> <allowed-origin> [environment] [raw-event-bucket] [cloudfront-dist-id] [aws-profile]
set -euo pipefail

FRONTEND_BUCKET="${1:?frontend bucket name required}"
ALLOWED_ORIGIN="${2:?allowed CORS origin required, e.g. https://your-bucket.s3-website-...amazonaws.com}"
ENVIRONMENT_NAME="${3:-dev}"
RAW_EVENT_BUCKET="${4:-}"
CLOUDFRONT_DIST_ID="${5:-}"
AWS_PROFILE_NAME="${6:-}"
STACK_NAME="agent-inspector-dashboard-api"
PROFILE_ARGS=()
if [ -n "$AWS_PROFILE_NAME" ]; then
  PROFILE_ARGS=(--profile "$AWS_PROFILE_NAME")
fi

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"

echo "== Deploying backend ($STACK_NAME, env=$ENVIRONMENT_NAME) =="
cd "$ROOT_DIR/backend"
sam build

PARAM_OVERRIDES="EnvironmentName=$ENVIRONMENT_NAME AllowedOrigin=$ALLOWED_ORIGIN"
if [ -n "$RAW_EVENT_BUCKET" ]; then
  PARAM_OVERRIDES="$PARAM_OVERRIDES RawEventBucketName=$RAW_EVENT_BUCKET"
fi

sam deploy \
  --stack-name "$STACK_NAME" \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides $PARAM_OVERRIDES \
  --no-confirm-changeset \
  --resolve-s3 \
  "${PROFILE_ARGS[@]}"

API_ENDPOINT=$(aws cloudformation describe-stacks --stack-name "$STACK_NAME" --query "Stacks[0].Outputs[?OutputKey=='ApiEndpoint'].OutputValue" --output text "${PROFILE_ARGS[@]}")
API_KEY_ID=$(aws cloudformation describe-stacks --stack-name "$STACK_NAME" --query "Stacks[0].Outputs[?OutputKey=='ApiKeyResourceId'].OutputValue" --output text "${PROFILE_ARGS[@]}")
API_KEY_VALUE=$(aws apigateway get-api-key --api-key "$API_KEY_ID" --include-value --query value --output text "${PROFILE_ARGS[@]}")

echo "Backend deployed: $API_ENDPOINT"

echo "== Deploying frontend =="
CONFIG_PATH="$ROOT_DIR/frontend/.generated-config.$ENVIRONMENT_NAME.json"
cat > "$CONFIG_PATH" <<EOF
{
  "apiBaseUrl": "$API_ENDPOINT",
  "apiKey": "$API_KEY_VALUE",
  "environmentLabel": "$ENVIRONMENT_NAME"
}
EOF

"$ROOT_DIR/frontend/scripts/deploy.sh" "$FRONTEND_BUCKET" "$CONFIG_PATH" "$CLOUDFRONT_DIST_ID" "$AWS_PROFILE_NAME"

echo "== Done =="
echo "API endpoint: $API_ENDPOINT"
echo "Frontend bucket: $FRONTEND_BUCKET"

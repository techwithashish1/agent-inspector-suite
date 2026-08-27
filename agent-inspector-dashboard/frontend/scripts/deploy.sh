#!/usr/bin/env bash
# Builds the React app and syncs the static output (plus the environment's
# config.json) to an S3 bucket that already exists. Does not create any AWS
# resources itself.
#
# Usage: ./deploy.sh <bucket-name> <path-to-config.json> [cloudfront-dist-id] [aws-profile]
set -euo pipefail

BUCKET_NAME="${1:?bucket name required}"
CONFIG_JSON_PATH="${2:?path to a filled-in config.json required (see public/config.sample.json)}"
CLOUDFRONT_DIST_ID="${3:-}"
AWS_PROFILE_NAME="${4:-}"
PROFILE_ARGS=()
if [ -n "$AWS_PROFILE_NAME" ]; then
  PROFILE_ARGS=(--profile "$AWS_PROFILE_NAME")
fi

cd "$(dirname "$0")/.."

echo "Installing dependencies..."
npm install

echo "Building..."
npm run build

if [ ! -f "$CONFIG_JSON_PATH" ]; then
  echo "Config file not found: $CONFIG_JSON_PATH" >&2
  exit 1
fi
cp "$CONFIG_JSON_PATH" dist/config.json

echo "Syncing dist/ to s3://$BUCKET_NAME ..."
aws s3 sync dist "s3://$BUCKET_NAME" --delete "${PROFILE_ARGS[@]}"

if [ -n "$CLOUDFRONT_DIST_ID" ]; then
  echo "Invalidating CloudFront distribution $CLOUDFRONT_DIST_ID ..."
  aws cloudfront create-invalidation --distribution-id "$CLOUDFRONT_DIST_ID" --paths "/*" "${PROFILE_ARGS[@]}"
fi

echo "Done."

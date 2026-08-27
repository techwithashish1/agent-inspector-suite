# Agent Inspector Dashboard (frontend)

React + TypeScript (Vite) single-page app. Search traces by org/team/agent/
session, drill into one trace and see its full end-to-end flow (sequence of
spans, decisions, chain-integrity flags, violations), and browse governance
violations.

Talks only to the dashboard backend in `../backend` - independent of
`agent-inspector-external-api`.

## Runtime configuration (deploy-time parameters)

The app fetches `/config.json` at startup instead of baking the API endpoint
into the build, so **one build works across dev/staging/prod** - only
`config.json` changes per environment:

```json
{
  "apiBaseUrl": "https://xxxx.execute-api.us-east-1.amazonaws.com/dev",
  "apiKey": "the API Gateway key value",
  "environmentLabel": "dev"
}
```

For local dev: `cp public/config.sample.json public/config.json` and fill it
in (gitignored). For a deployed environment: the deploy script copies a
chosen `config.json` into `dist/` before uploading, so it ends up served
from the bucket root next to `index.html`.

⚠️ This is a public static site — anything in `config.json`, including the
API key, is visible to anyone who loads the page. Treat the key as a light
gate (matches the pattern `agent-inspector-external-api` already uses), not
a secret. If you need real access control, put CloudFront + a WAF rule or an
auth layer in front of the bucket, or switch the backend to Cognito auth.

## Local development

```bash
npm install
cp public/config.sample.json public/config.json   # then edit it
npm run dev
```

## Build

```bash
npm run build   # outputs to dist/
```

## Deploy to S3

The bucket must already exist (this project does not create it). From
PowerShell:

```powershell
./scripts/deploy.ps1 -BucketName my-dashboard-bucket -ConfigJsonPath ./config.dev.json
```

or bash:

```bash
./scripts/deploy.sh my-dashboard-bucket ./config.dev.json
```

Both build the app, copy the given `config.json` into `dist/`, and
`aws s3 sync` the result to the bucket. Pass a third argument (CloudFront
distribution id) to also invalidate the cache after upload.

### Routing note

The app uses `HashRouter` (URLs like `#/traces/org/trace-id`) specifically
so it works on plain S3 static hosting with zero extra configuration - no
need for an S3 "error document" redirect or a CloudFront custom error
response. If you later put CloudFront in front with a 403/404 → `/index.html`
custom error response, you can switch to `BrowserRouter` in `src/main.tsx`
for cleaner URLs.

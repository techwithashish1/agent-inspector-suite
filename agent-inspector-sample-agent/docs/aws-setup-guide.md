# AWS Setup Guide for agent-inspector-sample-agent

This guide starts from zero AWS infrastructure and takes you through everything you need to test the sample agent with a real Bedrock LLM and a real S3 audit bucket.

---

## What You Already Have (Zero Cost, No AWS Needed)

- agent-inspector-sdk installed locally
- sample agent running in dry-run mode
- all 39 tests passing

You do not need to set up AWS infrastructure until you want the agent to:

- use a real LLM for routing (instead of mock keyword matching)
- persist decision events to S3 for audit

---

## What You Need on AWS

| Resource | Purpose | Cost model |
|---|---|---|
| **S3 bucket** | Stores governance events as JSON | Pay per GB stored + requests |
| **KMS key** | Encrypts events at rest in S3 | $1/month per key + $0.03/10,000 API calls |
| **IAM role/user** | Credentials for the SDK to write to S3 | Free |
| **Bedrock model access** | LLM routing via `ChatBedrockConverse` | Pay per 1k input/output tokens |
| **SSM Parameter Store** *(optional)* | Store bucket name, region for AgentCore | Free (standard tier) |

### Not needed for the sample agent
- DynamoDB (required for Agent Inspector pipeline, not the SDK itself)
- SQS, SNS, EventBridge (required for the governance pipeline, not the SDK)
- Lambda (only needed if you deploy to AgentCore)
- AgentCore runtime (only needed for container deployment)

---

## Step 1 — Create an S3 Audit Bucket

Go to the AWS S3 Console and create a bucket with:

| Setting | Value |
|---|---|
| Bucket name | `agent-inspector-audit-dev` (or any name) |
| Region | Your preferred region, e.g. `us-east-1` |
| Block all public access | enabled |
| Versioning | enabled (recommended) |
| Default encryption | SSE-KMS |
| Object ownership | Bucket owner enforced |

If you want WORM protection (required by the full platform architecture), also enable:

| Setting | Value |
|---|---|
| Object Lock | enabled |
| Retention mode | COMPLIANCE |
| Retention period | 365 days |

> You can skip Object Lock for initial development and enable it when you move to production.

### CLI equivalent

```powershell
aws s3api create-bucket --bucket agent-inspector-audit-dev --region us-east-1 --create-bucket-configuration LocationConstraint=us-east-1
aws s3api put-bucket-versioning --bucket agent-inspector-audit-dev --versioning-configuration Status=Enabled
aws s3api put-bucket-encryption --bucket agent-inspector-audit-dev --server-side-encryption-configuration '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"aws:kms"}}]}'
```

---

## Step 2 — Create a KMS Key

Go to AWS KMS Console > Customer managed keys > Create key.

| Setting | Value |
|---|---|
| Key type | Symmetric |
| Key usage | Encrypt and decrypt |
| Alias | `alias/agent-inspector-dev` |
| Key administrators | your admin IAM user/role |
| Key users | the IAM user or role your SDK will use |

### CLI equivalent

```powershell
aws kms create-key --description "Agent Inspector dev key" --query "KeyMetadata.KeyId" --output text
# save the Key ID returned, then create alias:
aws kms create-alias --alias-name alias/agent-inspector-dev --target-key-id <KEY_ID>
```

---

## Step 3 — Create an IAM Policy and Attach It to Your Credentials

The SDK needs these permissions:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "S3AuditWrite",
      "Effect": "Allow",
      "Action": [
        "s3:PutObject",
        "s3:HeadBucket"
      ],
      "Resource": [
        "arn:aws:s3:::agent-inspector-audit-dev",
        "arn:aws:s3:::agent-inspector-audit-dev/*"
      ]
    },
    {
      "Sid": "KMSEncrypt",
      "Effect": "Allow",
      "Action": [
        "kms:GenerateDataKey",
        "kms:Decrypt"
      ],
      "Resource": "arn:aws:kms:us-east-1:<ACCOUNT_ID>:key/<KEY_ID>"
    }
  ]
}
```

Save that as `agent-inspector-policy.json` and attach it:

```powershell
aws iam create-policy --policy-name AgentInspectorSDKWrite --policy-document file://agent-inspector-policy.json
aws iam attach-user-policy --user-name <YOUR_IAM_USER> --policy-arn arn:aws:iam::<ACCOUNT_ID>:policy/AgentInspectorSDKWrite
```

Or if you are using an IAM role (e.g. for AgentCore):

```powershell
aws iam attach-role-policy --role-name <YOUR_ROLE_NAME> --policy-arn arn:aws:iam::<ACCOUNT_ID>:policy/AgentInspectorSDKWrite
```

---

## Step 4 — Configure AWS CLI Credentials Locally

```powershell
aws configure
# AWS Access Key ID: <your key>
# AWS Secret Access Key: <your secret>
# Default region name: us-east-1
# Default output format: json
```

Or export directly:

```powershell
$env:AWS_ACCESS_KEY_ID     = "<your key>"
$env:AWS_SECRET_ACCESS_KEY = "<your secret>"
$env:AWS_DEFAULT_REGION    = "us-east-1"
```

---

## Step 5 — Enable Amazon Bedrock Model Access

Go to the AWS Console > Amazon Bedrock > Model access.

Request access to:

| Model | Model ID |
|---|---|
| Amazon Nova Lite | `amazon.nova-lite-v1:0` |

This is free to request and activates in a few minutes.

If you prefer Anthropic Claude:

| Model | Model ID |
|---|---|
| Claude 3 Haiku | `anthropic.claude-3-haiku-20240307-v1:0` |

---

## Step 6 — Set Environment Variables and Run With Bedrock + S3

Once Steps 1–5 are done, run the sample agent in live mode:

```powershell
$env:PYTHONPATH = "c:\my-git\ai-governance-model\agent-inspector-sdk\src;c:\my-git\ai-governance-model\agent-inspector-sample-agent\src"

# SDK config
$env:AGENT_INSPECTOR_S3_BUCKET       = "agent-inspector-audit-dev"
$env:AGENT_INSPECTOR_ORG_ID          = "org-demo"
$env:AGENT_INSPECTOR_TEAM_ID         = "platform"
$env:AGENT_INSPECTOR_AGENT_ID        = "langgraph-support-agent"
$env:AGENT_INSPECTOR_ENV             = "dev"
$env:AGENT_INSPECTOR_DRY_RUN         = "false"
$env:AGENT_INSPECTOR_COMPLIANCE_MODE = "best_effort"

# Bedrock config
$env:BEDROCK_MODEL_ID = "amazon.nova-lite-v1:0"
$env:AWS_REGION       = "us-east-1"

c:/my-git/ai-governance-model/.venv/Scripts/python.exe `
  c:\my-git\ai-governance-model\agent-inspector-sample-agent\src\agent_inspector_sample_agent\langgraph_bedrock_agent.py `
  --input "I was billed twice for the same invoice" `
  --use-bedrock
```

### What you expect to see

The agent will:
1. call Bedrock to classify the input
2. emit two `sdk.decision()` events
3. flush them to S3 as `events/org-demo/dev/2026/06/16/<agent_id>/<event_id>.json`

### Verify the events landed in S3

```powershell
aws s3 ls s3://agent-inspector-audit-dev/events/org-demo/dev/ --recursive
```

---

## Step 7 — (Optional) Store Config in SSM Parameter Store

If you want to deploy to AgentCore later, store the bucket name so the container reads it automatically:

```powershell
aws ssm put-parameter --name "/agent-inspector/dev/s3-bucket" --value "agent-inspector-audit-dev" --type "String"
aws ssm put-parameter --name "/agent-inspector/dev/region"    --value "us-east-1"                  --type "String"
```

Then update `configure_sdk()` in `langgraph_bedrock_agent.py` to read from SSM instead of env vars if `ssm://` prefix is detected.

---

## Summary: What Does What

| Component | Where It Lives | What It Needs On AWS |
|---|---|---|
| `sdk.configure()` | your agent code | S3 bucket name, IAM credentials |
| `sdk.decision()` | your agent code at each decision point | nothing at call time |
| `sdk.flush()` | your agent code before shutdown | S3 + KMS write access |
| `_bedrock_route()` | sample agent classify node | Bedrock model access |
| DynamoDB tables | **not needed for the SDK** | needed later for the full Agent Inspector platform pipeline |
| SQS / SNS / EventBridge | **not needed for the SDK** | needed later for the governance pipeline |

The SDK only needs S3 and KMS. Bedrock is needed only when `use_bedrock=True`.

---

## Cost Estimate for Development

| Resource | Estimate |
|---|---|
| S3 storage (100 test events, ~2KB each) | < $0.01 |
| KMS key | $1.00/month |
| Bedrock Nova Lite (100 classifications) | ~$0.01 |
| IAM, SSM | free |
| **Total for development testing** | **~$1.01/month** |

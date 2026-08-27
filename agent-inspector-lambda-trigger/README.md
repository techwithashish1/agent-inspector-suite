# agent-inspector-lambda-trigger

A single AWS Lambda function that routes requests to one of several
**AWS Bedrock AgentCore** agent runtimes, selected by an `agent` key in
the input JSON.

## How it works

- The Lambda's `AGENTS_CONFIG` environment variable (set in [template.yaml](template.yaml))
  holds a JSON map of `agent key -> { arn, qualifier }`.
- On invoke, the caller passes `{"agent": "<key>", "input": {...}}` (or `"prompt": "..."`
  as shorthand for `{"input": {"prompt": "..."}}`).
- The Lambda looks up the ARN, calls `bedrock-agentcore:InvokeAgentRuntime`, buffers the
  (possibly streaming) response body, and returns it as a single JSON object.
- Sessions: if you don't pass `sessionId`, one is auto-generated (UUID4) per invocation,
  so each call is stateless by default. Pass your own `sessionId` if you want to continue
  a multi-turn conversation with an agent across separate invocations.

Currently configured agents:

| key | AgentCore Runtime ARN |
|---|---|
| `resource_utilization_agent` | `arn:aws:bedrock-agentcore:us-east-1:<YOUR_AWS_ACCOUNT_ID>:runtime/resource_utilization_agent-dxnhkf5ppz` |
| `supportagent_langgraph_support_agent` | `arn:aws:bedrock-agentcore:us-east-1:<YOUR_AWS_ACCOUNT_ID>:runtime/supportagent_langgraph_support_agent-1XZ2EZDZi0` |
| `agsupportagent_langgraph_support_agent` | `arn:aws:bedrock-agentcore:us-east-1:<YOUR_AWS_ACCOUNT_ID>:runtime/agsupportagent_langgraph_support_agent-YegdqAAASE` |

To add/remove/change an agent, edit both the `AGENTS_CONFIG` env var and the IAM
`Resource` list in [template.yaml](template.yaml), then redeploy.

## Prerequisites

- [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html)
- Python 3.13
- AWS credentials for your target account with permission to deploy Lambda/IAM
  resources via CloudFormation

## Build & deploy

```bash
sam build
sam deploy --guided
```

`--guided` will prompt for a stack name (e.g. `agent-inspector-lambda-trigger`),
region (`us-east-1`), and will save the answers to `samconfig.toml` for future
`sam deploy` runs.

## Invoke manually

Using the AWS CLI against the deployed function:

```bash
aws lambda invoke \
  --function-name agent-inspector-agentcore-router \
  --cli-binary-format raw-in-base64-out \
  --payload file://events/resource_utilization_agent.json \
  out.json
cat out.json
```

Sample events for each configured agent (and one for an unknown-agent error case)
are in [events/](events/).

You can also invoke it locally (still calls the real AWS AgentCore API — this only
runs the Lambda handler itself locally):

```bash
sam local invoke AgentRouterFunction -e events/resource_utilization_agent.json
```

## Input / output shape

Request:

```json
{
  "agent": "resource_utilization_agent",
  "input": { "prompt": "What is the current resource utilization?" },
  "sessionId": "optional-existing-session-id"
}
```

Success response:

```json
{
  "statusCode": 200,
  "agent": "resource_utilization_agent",
  "sessionId": "auto-generated-or-provided-uuid",
  "contentType": "application/json",
  "response": { "...": "whatever the agent returned" }
}
```

Error response (unknown agent key, or the AgentCore call failing):

```json
{
  "statusCode": 400,
  "error": "Unknown agent 'foo'. Available agents: [...]"
}
```

## IAM

The Lambda's execution role is scoped to `bedrock-agentcore:InvokeAgentRuntime` on
exactly the three runtime ARNs listed above (plus the standard CloudWatch Logs
permissions SAM attaches automatically). No other Bedrock/AgentCore permissions are
granted.

Note: AgentCore authorizes `InvokeAgentRuntime` against the **runtime-endpoint**
sub-resource (`.../runtime/<id>/runtime-endpoint/<qualifier>`), not just the base
runtime ARN. The policy in [template.yaml](template.yaml) grants both the base ARN
and `.../runtime-endpoint/*` for each agent so any qualifier works.

FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /workspace

# Install build tooling from PyPI
RUN python -m pip install --no-cache-dir --upgrade pip setuptools wheel hatchling \
    --index-url https://pypi.org/simple --trusted-host pypi.org

# Copy only the sample agent package (build context = agent-inspector-sample-agent/)
COPY src/ /workspace/agent-inspector-sample-agent/src/
COPY pyproject.toml /workspace/agent-inspector-sample-agent/pyproject.toml

# Install SDK from PyPI and the sample agent from local source
RUN python -m pip install --no-cache-dir \
    --index-url https://pypi.org/simple --trusted-host pypi.org \
    "agent-inspector-sdk>=0.1" \
    "bedrock-agentcore>=1.14.1" \
    "langgraph>=0.2" \
    "langchain-core>=0.3" \
    "langchain-aws>=0.2" \
    "python-dotenv>=1.0" && \
    python -m pip install --no-cache-dir \
    --index-url https://pypi.org/simple --trusted-host pypi.org \
    -e /workspace/agent-inspector-sample-agent

WORKDIR /workspace/agent-inspector-sample-agent

# AgentCore Runtime calls POST /invocations on port 8080.
EXPOSE 8080

ENTRYPOINT ["python", "-m", "agent_inspector_sample_agent.agentcore_runtime"]
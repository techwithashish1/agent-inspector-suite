from __future__ import annotations

import sys
from pathlib import Path


WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
SDK_SRC = WORKSPACE_ROOT / "agent-inspector-sdk" / "src"
SAMPLE_SRC = WORKSPACE_ROOT / "agent-inspector-sample-agent" / "src"

for candidate in (SAMPLE_SRC, SDK_SRC):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))
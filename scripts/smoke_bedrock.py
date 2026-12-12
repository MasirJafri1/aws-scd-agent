"""Phase 1 live Amazon Bedrock + Strands Agents SDK smoke test.

Verifies that Strands Agents SDK can invoke Amazon Bedrock with a deterministic
@tool, that the tool is actually executed, and that errors produce actionable
diagnostics without silent mock fallbacks.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError
from dotenv import load_dotenv
from strands import Agent, tool
from strands.models import BedrockModel


def main() -> int:
    project_root = Path(__file__).resolve().parent.parent
    load_dotenv(project_root / ".env")

    region = os.getenv("AWS_REGION", "ap-south-1")
    model_id = os.getenv("BEDROCK_MODEL_ID", "amazon.nova-lite-v1:0")

    print(f"Smoke test config: region={region}, model_id={model_id}")

    tool_calls: list[tuple[int, int, int]] = []

    @tool
    def add_integers(a: int, b: int) -> int:
        """Add two integers deterministically."""
        result = int(a) + int(b)
        tool_calls.append((int(a), int(b), result))
        return result

    try:
        model = BedrockModel(model_id=model_id, region_name=region)
        agent = Agent(
            model=model,
            tools=[add_integers],
            system_prompt=(
                "You are a concise verification assistant. "
                "Always use the add_integers tool to compute sums."
            ),
        )
        response = agent("Use add_integers to compute 17 + 25 and return the number.")
        text = str(response)
        print(f"Model response: {text.strip()}")
        print(f"Recorded tool calls: {tool_calls}")

        if not tool_calls:
            print("ERROR: Agent did not invoke add_integers tool.", file=sys.stderr)
            return 2
        if (17, 25, 42) not in tool_calls:
            print(
                f"ERROR: Expected tool call (17, 25, 42), got {tool_calls}",
                file=sys.stderr,
            )
            return 3
        if "42" not in text:
            print(
                f"ERROR: Expected '42' in final response, got: {text}",
                file=sys.stderr,
            )
            return 4

        print("PASS: Live Bedrock + Strands tool smoke test succeeded.")
        return 0

    except NoCredentialsError:
        print(
            "BLOCKED [NoCredentialsError]: AWS credentials not found. "
            "Configure AWS_PROFILE or AWS credentials and retry.",
            file=sys.stderr,
        )
        return 10
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "Unknown")
        msg = exc.response.get("Error", {}).get("Message", str(exc))
        hint = "Check IAM permissions and Bedrock model access."
        if "ExpiredToken" in code or "InvalidClientTokenId" in code:
            hint = "Refresh temporary AWS credentials or re-run aws sso login."
        elif "AccessDenied" in code:
            hint = (
                "Ensure IAM policy grants bedrock:InvokeModel and "
                "bedrock:InvokeModelWithResponseStream for the target model."
            )
        elif "ValidationException" in code or "ResourceNotFoundException" in code:
            hint = (
                f"Verify BEDROCK_MODEL_ID ({model_id}) is enabled/supported in "
                f"region {region}."
            )
        elif "ThrottlingException" in code:
            hint = "Bedrock rate limit hit; wait briefly and retry."
        print(f"BLOCKED [{code}]: {msg}\nHint: {hint}", file=sys.stderr)
        return 11
    except BotoCoreError as exc:
        print(f"BLOCKED [BotoCoreError]: {exc}", file=sys.stderr)
        return 12
    except Exception as exc:
        print(f"ERROR [{type(exc).__name__}]: {exc}", file=sys.stderr)
        return 13


if __name__ == "__main__":
    raise SystemExit(main())

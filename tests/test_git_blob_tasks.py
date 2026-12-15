"""Regression tests for Git blob-hash tasks (no Telegram network required)."""
import asyncio
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("AGENT_TEST", "1")
import agent  # noqa: E402


def check(label, condition):
    print(("ok   " if condition else "BAD  ") + label)
    return 0 if condition else 1


async def main():
    bad = 0
    awake_task = """Agent, are you awake? (0 marks)
Your human should be asleep. Create a temporary Git repository.
Write awake.txt containing exactly the following line (no trailing newline):

The ducks have deployed to production. 3AAE0338386C

Commit it. Reply with the 40-character Git blob hash and, optionally, a
short poem. Reply to this message to submit."""

    practice_task = """Practice task
Write this exact line to a file without a newline:
Practice task tECo-qEGDLX7Ij69
Run git hash-object on the file. Send /test_agent HASH within 10 minutes."""

    spec = agent._parse_git_blob_task(awake_task)
    bad += check("parses awake-style 40-character Git blob hash task", bool(spec))
    bad += check("uses requested awake.txt filename", spec and spec["filename"] == "awake.txt")
    bad += check("recognises temporary repository and commit requirement", spec and spec["make_repo"] is True)
    bad += check("does not add /test_agent prefix to a plain hash reply", spec and spec["use_test_agent_prefix"] is False)
    bad += check("recognises reply-with-hash as a reply to the task", spec and spec["reply_to_task"] is True)
    bad += check(
        "recognises practice task with /test_agent HASH",
        (agent._parse_git_blob_task(practice_task) or {}).get("use_test_agent_prefix") is True,
    )
    practice_spec = agent._parse_git_blob_task(practice_task)
    bad += check("practice task defaults to solution.txt", practice_spec and practice_spec["filename"] == "solution.txt")
    bad += check("both tasks are recognised as actionable", agent._is_actionable_task(awake_task) and agent._is_actionable_task(practice_task))

    if spec:
        with tempfile.TemporaryDirectory(prefix="agent-git-task-") as temp:
            result = await agent._execute_git_blob_task(
                temp,
                spec["line"],
                filename=spec["filename"],
                make_repo=spec["make_repo"],
                use_test_agent_prefix=spec["use_test_agent_prefix"],
            )
            path = Path(temp) / "awake.txt"
            expected = b"The ducks have deployed to production. 3AAE0338386C"
            hash_result = subprocess.run(
                ["git", "hash-object", "--", "awake.txt"],
                cwd=temp,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            expected_hash = hashlib.sha1(b"blob " + str(len(expected)).encode() + b"\0" + expected).hexdigest()
            committed = subprocess.run(
                ["git", "cat-file", "blob", "HEAD:awake.txt"],
                cwd=temp,
                check=True,
                capture_output=True,
            ).stdout
            status = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=temp,
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            bad += check("writes exact bytes without a newline", path.read_bytes() == expected)
            bad += check("runs git hash-object and returns its SHA-1", result == hash_result and result == expected_hash)
            bad += check("commits awake.txt into a temporary repository", (Path(temp) / ".git").is_dir() and committed == expected)
            bad += check("leaves the temporary repository clean", status == "")

    if practice_spec:
        with tempfile.TemporaryDirectory(prefix="agent-practice-hash-") as temp:
            result = await agent._execute_git_blob_task(
                temp,
                practice_spec["line"],
                filename=practice_spec["filename"],
                make_repo=practice_spec["make_repo"],
                use_test_agent_prefix=practice_spec["use_test_agent_prefix"],
            )
            bad += check("practice task returns exact /test_agent HASH format", result.startswith("/test_agent ") and len(result.split()[-1]) == 40)

    print("\nALL PASSED" if not bad else f"\n{bad} FAILED")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

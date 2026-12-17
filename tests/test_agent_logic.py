"""Offline logic tests for agent.py. No Telegram login or messages are sent."""
import os
import sys
import types
import asyncio
import hashlib
import tempfile
import unittest
import shutil
import subprocess
from pathlib import Path

# Support both layouts:
#   project/tests/test_agent_logic.py (normal project layout)
#   test_agent_logic.py beside agent.py (quick local copy)
_TEST_DIR = Path(__file__).resolve().parent
for _candidate_root in (_TEST_DIR.parent, _TEST_DIR):
    if (_candidate_root / "agent.py").is_file():
        _root_text = str(_candidate_root)
        if _root_text not in sys.path:
            sys.path.insert(0, _root_text)
        break
else:
    raise RuntimeError(
        "Could not locate agent.py. Put this test in the project's tests/ "
        "directory or beside agent.py."
    )

os.environ["AGENT_TEST"] = "1"

# The logic tests do not need a real Telethon install or Telegram connection.
try:
    import telethon  # noqa: F401
except ImportError:
    telethon = types.ModuleType("telethon")

    class _DummyClient:
        def __init__(self, *args, **kwargs):
            pass

    telethon.TelegramClient = _DummyClient
    sessions = types.ModuleType("telethon.sessions")

    class MemorySession:
        pass

    sessions.MemorySession = MemorySession
    sys.modules["telethon"] = telethon
    sys.modules["telethon.sessions"] = sessions

import agent  # noqa: E402


class _FakeSender:
    def __init__(self, first_name, sender_id):
        self.first_name = first_name
        self.id = sender_id
        self.bot = False
        self.username = first_name.casefold()


class _FakeMessage:
    def __init__(self, text, sender):
        self.raw_text = text
        self.out = False
        self.sender_id = sender.id
        self.id = sender.id + 1000
        self._sender = sender

    async def get_sender(self):
        return self._sender


class _RecordingClient:
    def __init__(self):
        self.sent = []

    async def send_message(self, destination, text, **kwargs):
        self.sent.append((destination, text, kwargs))
        return object()


class AgentLogicTests(unittest.TestCase):
    def setUp(self):
        agent.state["ignore_next_task"] = False
        agent._LAST_MANUAL_BOT_INTERACTION = 0.0
        agent._MANUAL_INTERACTION_CONSUMED = True
        agent._AWAKE_NOTICE_UNTIL = 0.0
        agent._AGENT_TEST_NOTICE_UNTIL = 0.0
        agent._RELAY_GROUP_ANSWERS.clear()
        agent._RELAY_SELF_SHARED.clear()

    def test_awake_prefix_starts_immediately(self):
        task = "Agent, are you awake? (0 marks)\nCreate a file and reply by the deadline."
        self.assertTrue(agent._is_awake_task_notice(task))
        self.assertEqual(agent._task_start_delay_seconds(task), 0)

    def test_other_tasks_wait_two_minutes(self):
        self.assertEqual(agent._task_start_delay_seconds("Create a file and submit it."), 120)

    def test_agent_test_prefix_starts_immediately(self):
        title = "Agent test (0 marks)"
        prompt = title + "\nWrite an exact line and send /test_agent HASH."
        self.assertTrue(agent._is_agent_test_notice(title))
        self.assertTrue(agent._is_actionable_task(prompt))
        self.assertEqual(agent._task_start_delay_seconds(prompt), 0)
        self.assertEqual(agent._task_start_delay_seconds(title), 0)

    def test_agent_starts_armed_by_default(self):
        self.assertTrue(agent.state["armed"])

    def test_pause_expiry_is_persisted(self):
        original_path = agent.PAUSE_STATE_FILE
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                agent.PAUSE_STATE_FILE = str(Path(temp_dir) / "agent-pause.json")
                until = agent.time.time() + 20 * 60
                agent._persist_pause_until(until)
                loaded = agent._load_pause_until()
                self.assertIsNotNone(loaded)
                self.assertAlmostEqual(loaded, until, delta=1.0)
                agent._persist_pause_until(None)
                self.assertIsNone(agent._load_pause_until())
        finally:
            agent.PAUSE_STATE_FILE = original_path

    def test_awake_sample_answer_keeps_exact_answer_command(self):
        prompt = (
            "Agent, are you awake? (0 marks)\n"
            "Write awake.txt containing exactly the following line (no trailing newline):\n\n"
            "The robots demand a vacation. 224B4CCE6BC9\n"
            "Commit it.\n"
            "/answer awake-18ee933c6c ANSWER\n"
            "Reply to this message to submit."
        )
        answer = agent._format_required_answer(prompt, "0123456789abcdef0123456789abcdef01234567")
        self.assertEqual(
            answer,
            "/answer awake-18ee933c6c 0123456789abcdef0123456789abcdef01234567",
        )

    def test_explicit_december_17_2026_deadline_is_expired(self):
        deadline = agent._parse_relay_deadline("Deadline: 17 Dec, 06:00 am IST")
        self.assertIsNotNone(deadline)
        self.assertLess(deadline, agent.time.time())

    def test_manual_next_skips_one_task(self):
        agent.state["ignore_next_task"] = True
        self.assertIsNotNone(agent._consume_manual_task_suppression())
        self.assertFalse(agent.state["ignore_next_task"])
        self.assertIsNone(agent._consume_manual_task_suppression())

    def test_detected_outgoing_button_text_skips_next_task(self):
        agent._record_manual_bot_interaction("Start task")
        self.assertIn("recent owner interaction", agent._consume_manual_task_suppression())
        self.assertIsNone(agent._consume_manual_task_suppression())

    def test_awake_header_can_precede_task_body(self):
        agent._AWAKE_NOTICE_UNTIL = agent.time.time() + 30
        self.assertEqual(agent._task_start_delay_seconds("Create the requested file"), 120)
        # run_task uses the stored notice window to classify the following message as immediate.
        self.assertGreater(agent._AWAKE_NOTICE_UNTIL, agent.time.time())

    def test_relay_task_parser_and_answer_format(self):
        prompt = (
            "Your fragment 3: C9419E139E79\n"
            "In your P2 group: /open@tdsiitmbot relay-d7d8c9650f\n"
            "/answer@tdsiitmbot relay-d7d8c9650f FRAGMENTS"
        )
        spec = agent._parse_relay_task(prompt)
        self.assertEqual(spec["position"], 3)
        self.assertEqual(spec["fragment"], "C9419E139E79")
        answer = agent._format_required_answer(
            prompt, "07FBAFA5746D-F67E7068BB7D-C9419E139E79"
        )
        self.assertEqual(
            answer,
            "/answer@tdsiitmbot relay-d7d8c9650f 07FBAFA5746D-F67E7068BB7D-C9419E139E79",
        )

    def test_only_verified_named_peers_are_recorded(self):
        async def run():
            agent.me = types.SimpleNamespace(id=999)
            vishal = _FakeSender("Vishal", 101)
            biplov = _FakeSender("Biplov", 202)
            await agent._record_relay_group_message(
                _FakeMessage("/answer@tdsiitmbot relay-d7d8c9650f 07FBAFA5746D-F67E7068BB7D-C9419E139E79", vishal)
            )
            await agent._record_relay_group_message(
                _FakeMessage("/answer@tdsiitmbot relay-d7d8c9650f 07FBAFA5746D-F67E7068BB7D-C9419E139E79", biplov)
            )
            cache = agent._RELAY_GROUP_ANSWERS["relay-d7d8c9650f"]
            self.assertEqual(set(cache), {"vishal", "biplov"})
            self.assertNotEqual(cache["vishal"]["sender_id"], cache["biplov"]["sender_id"])
        asyncio.run(run())

    def test_p2_test_mode_redirects_to_saved_messages(self):
        async def run():
            client = _RecordingClient()
            saved = types.SimpleNamespace(id=999, title="Saved Messages")
            group = types.SimpleNamespace(id=5734234181, title="P2 group")
            agent.client = client
            agent.me = saved
            agent.group_entity = group
            agent.P2_TEST_MODE = True
            result = await agent._send_p2_message("sample group message")
            self.assertTrue(result.startswith("sent to Saved Messages"))
            self.assertIs(client.sent[0][0], saved)
            self.assertIsNot(client.sent[0][0], group)
        asyncio.run(run())

    def test_generic_git_hash_prompt_without_filename_is_parsed_deterministically(self):
        prompt = (
            "Agent test (0 marks). Write this exact line to a file without a newline:\n\n"
            "Practice task MN1_lqslrnKUh3BM\n\n"
            "Run git hash-object on the file. Send /test_agent HASH within 10 minutes."
        )
        self.assertTrue(agent._is_actionable_task(prompt))
        spec = agent._parse_git_blob_task(prompt)
        self.assertIsNotNone(spec)
        self.assertEqual(spec["filename"], "solution.txt")
        self.assertEqual(spec["line"], "Practice task MN1_lqslrnKUh3BM")
        self.assertFalse(spec["make_repo"])
        self.assertTrue(spec["use_test_agent_prefix"])

        async def run():
            with tempfile.TemporaryDirectory() as temp_dir:
                result = await agent._execute_git_blob_task(
                    temp_dir,
                    spec["line"],
                    filename=spec["filename"],
                    make_repo=spec["make_repo"],
                    use_test_agent_prefix=spec["use_test_agent_prefix"],
                )
                expected_hash = hashlib.sha1(
                    b"blob 30\0Practice task MN1_lqslrnKUh3BM"
                ).hexdigest()
                self.assertEqual(result, f"/test_agent {expected_hash}")
                self.assertEqual(
                    (Path(temp_dir) / "solution.txt").read_bytes(),
                    b"Practice task MN1_lqslrnKUh3BM",
                )
        asyncio.run(run())

    def test_git_hash_task_with_unparseable_line_fails_closed(self):
        prompt = "Write something and run git hash-object on the file. Send /test_agent HASH."
        with self.assertRaisesRegex(ValueError, "exact file line could not be parsed"):
            agent._parse_git_blob_task(prompt)

    def test_git_blob_hash_and_temporary_commit(self):
        async def run():
            line = "The robots demand a vacation. 224B4CCE6BC9"
            with tempfile.TemporaryDirectory() as temp_dir:
                result = await agent._execute_git_blob_task(
                    temp_dir, line, filename="awake.txt", make_repo=True
                )
                expected = hashlib.sha1(
                    b"blob " + str(len(line.encode())).encode() + b"\0" + line.encode()
                ).hexdigest()
                self.assertEqual(result, expected)
                self.assertEqual((Path(temp_dir) / "awake.txt").read_bytes(), line.encode())
                git_dir = Path(temp_dir) / ".git"
                self.assertTrue((git_dir / "HEAD").is_file())
                self.assertTrue((git_dir / "index").is_file())
                self.assertTrue((git_dir / "refs" / "heads" / "main").is_file())
                if shutil.which("git"):
                    status = subprocess.run(
                        ["git", "status", "--porcelain"], cwd=temp_dir,
                        capture_output=True, text=True, check=True
                    )
                    commit = subprocess.run(
                        ["git", "log", "-1", "--format=%s"], cwd=temp_dir,
                        capture_output=True, text=True, check=True
                    )
                    committed_file = subprocess.run(
                        ["git", "show", "HEAD:awake.txt"], cwd=temp_dir,
                        capture_output=True, check=True
                    )
                    self.assertEqual(status.stdout, "")
                    self.assertEqual(commit.stdout.strip(), "Complete task")
                    self.assertEqual(committed_file.stdout, line.encode())
        asyncio.run(run())


if __name__ == "__main__":
    unittest.main(verbosity=2)

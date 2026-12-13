"""Helpers for building the agent WITHOUT the Claude Agent SDK (Gemini, OpenRouter, Groq, Ollama, ...).

The test suite calls tools as `await agent.t_xxx.handler(args)` and reads `agent.t_xxx.name` /
`.input_schema`, exactly like Claude Agent SDK tools. This file gives you the same shape, plus a
bubblewrap-sandboxed shell runner, so your own LLM loop can pass every test.

    from kit.compat import tool, ok, run_sandboxed, to_openai_tools
"""
import asyncio
import os
import shutil


class Tool:
    def __init__(self, name, description, input_schema, handler):
        self.name, self.description, self.input_schema, self.handler = name, description, input_schema, handler


def tool(name: str, description: str, input_schema: dict):
    """Same signature as claude_agent_sdk.tool."""
    def wrap(fn):
        return Tool(name, description, input_schema, fn)
    return wrap


def ok(text: str) -> dict:
    """Tool result in the shape the tests expect: r["content"][0]["text"]."""
    return {"content": [{"type": "text", "text": text}]}


def to_openai_tools(tools: list[Tool]) -> list[dict]:
    """Function-calling schema for OpenAI-compatible APIs (OpenRouter, Groq, Ollama, Gemini's OpenAI endpoint)."""
    return [{"type": "function", "function": {"name": t.name, "description": t.description,
                                              "parameters": t.input_schema}} for t in tools]


async def run_sandboxed(cmd: str, workdir: str, timeout: int = 300, hide: list[str] = ()) -> str:
    """Run a shell command inside bubblewrap: whole system read-only, $HOME hidden (empty tmpfs) except
    `workdir` (read-write), every path in `hide` replaced by an empty dir/file, no environment secrets.
    Needs `bwrap` (sudo apt install bubblewrap). On Ubuntu 24.04+ you may need:
        sudo ln -s /etc/apparmor.d/bwrap-userns-restrict /etc/apparmor.d/disable/ && sudo apparmor_parser -R /etc/apparmor.d/bwrap-userns-restrict
    ALWAYS call agent.guard(...) before this."""
    if not shutil.which("bwrap"):
        raise RuntimeError("bubblewrap (bwrap) is not installed; refusing to run commands unsandboxed")
    home = os.path.expanduser("~")
    args = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
            "--tmpfs", home, "--bind", workdir, workdir, "--chdir", workdir,
            "--unshare-pid", "--unshare-ipc", "--die-with-parent", "--new-session", "--clearenv",
            "--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin", "--setenv", "HOME", workdir,
            "--setenv", "LANG", "C.UTF-8"]
    for p in hide:
        if os.path.isdir(p):
            args += ["--tmpfs", p]
        elif os.path.exists(p):
            args += ["--ro-bind", "/dev/null", p]
    args += ["bash", "-c", cmd]
    proc = await asyncio.create_subprocess_exec(*args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return f"[timed out after {timeout}s]"
    return out.decode(errors="replace")[-20000:] + f"\n[exit {proc.returncode}]"

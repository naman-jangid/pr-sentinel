import json
import os
import sys

from app.scanners.runner import build_scrubbed_env, run_command


async def test_child_does_not_inherit_application_secrets(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("GEMINI_API_KEY", "should-not-leak")
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@h/db")
    script = "import json, os; print(json.dumps(sorted(os.environ)))"
    result = await run_command([sys.executable, "-c", script], timeout_s=20)
    assert result.ran and result.exit_code == 0
    keys = set(json.loads(result.stdout))
    assert "GEMINI_API_KEY" not in keys
    assert "DATABASE_URL" not in keys
    # Only the scrubbed variables (macOS may inject its own __CF_* variable into any process).
    allowed = set(build_scrubbed_env(home=os.path.realpath(".")))  # type: ignore[arg-type]
    assert {k for k in keys if not k.startswith("__CF_")} <= allowed


async def test_env_extra_is_passed() -> None:
    script = "import os; print(os.environ['SEMGREP_SEND_METRICS'])"
    result = await run_command(
        [sys.executable, "-c", script], timeout_s=20, env_extra={"SEMGREP_SEND_METRICS": "off"}
    )
    assert result.stdout.strip() == b"off"


async def test_timeout_kills_process() -> None:
    result = await run_command([sys.executable, "-c", "import time; time.sleep(30)"], timeout_s=1)
    assert result.timed_out
    assert result.exit_code is not None and result.exit_code != 0
    assert result.duration_ms < 10_000


async def test_missing_program_is_reported_not_raised() -> None:
    result = await run_command(["definitely-not-a-real-scanner-xyz"], timeout_s=5)
    assert not result.ran
    assert result.error == "not_found"
    assert result.exit_code is None


async def test_nonzero_exit_code_is_preserved() -> None:
    result = await run_command([sys.executable, "-c", "import sys; sys.exit(3)"], timeout_s=20)
    assert result.ran and result.exit_code == 3


async def test_stdout_is_capped_and_child_not_blocked() -> None:
    script = "import sys; sys.stdout.write('x' * 500_000)"
    result = await run_command([sys.executable, "-c", script], timeout_s=20, max_stdout=1000)
    assert result.exit_code == 0
    assert len(result.stdout) == 1000
    assert result.stdout_truncated


async def test_no_shell_interpretation() -> None:
    result = await run_command(
        [sys.executable, "-c", "import sys; print(sys.argv[1])", "$(whoami); ls"], timeout_s=20
    )
    assert result.stdout.strip() == b"$(whoami); ls"

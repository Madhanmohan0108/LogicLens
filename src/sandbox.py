import sqlite3
import subprocess
import time
from dataclasses import dataclass

from languages import LANGUAGE_CONFIG


@dataclass
class ExecutionResult:
    stdout: str
    stderr: str
    exit_code: int
    timed_out: bool
    duration_ms: float


def _run_subprocess(cmd: list[str], timeout: int) -> ExecutionResult:
    start = time.time()
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        duration = (time.time() - start) * 1000
        return ExecutionResult(
            stdout=result.stdout,
            stderr=result.stderr,
            exit_code=result.returncode,
            timed_out=False,
            duration_ms=round(duration, 2),
        )
    except subprocess.TimeoutExpired as e:
        duration = (time.time() - start) * 1000
        return ExecutionResult(
            stdout=e.stdout or "",
            stderr=f"Execution timed out after {timeout}s",
            exit_code=-1,
            timed_out=True,
            duration_ms=round(duration, 2),
        )
    except FileNotFoundError as e:
        duration = (time.time() - start) * 1000
        return ExecutionResult(
            stdout="",
            stderr=f"Runtime not found: {e}. Is it installed and on PATH?",
            exit_code=-1,
            timed_out=False,
            duration_ms=round(duration, 2),
        )


def _run_sql(filepath: str) -> ExecutionResult:
    with open(filepath, "r") as f:
        sql_script = f.read()

    start = time.time()
    conn = sqlite3.connect(":memory:")
    cursor = conn.cursor()
    output_lines = []
    error_msg = ""
    exit_code = 0

    try:
        statements = [s.strip() for s in sql_script.split(";") if s.strip()]
        for stmt in statements:
            cursor.execute(stmt)
            if stmt.strip().lower().startswith("select"):
                rows = cursor.fetchall()
                col_names = [desc[0] for desc in cursor.description]
                output_lines.append(str(col_names))
                for row in rows:
                    output_lines.append(str(row))
        conn.commit()
    except sqlite3.Error as e:
        error_msg = str(e)
        exit_code = 1
    finally:
        conn.close()

    duration = (time.time() - start) * 1000
    return ExecutionResult(
        stdout="\n".join(output_lines),
        stderr=error_msg,
        exit_code=exit_code,
        timed_out=False,
        duration_ms=round(duration, 2),
    )


def run_code(filepath: str, language: str, timeout: int = 5) -> ExecutionResult:
    cfg = LANGUAGE_CONFIG[language]

    if cfg["executor"] == "sqlite_inmemory":
        return _run_sql(filepath)

    cmd = cfg["run_cmd"](filepath)
    return _run_subprocess(cmd, timeout)
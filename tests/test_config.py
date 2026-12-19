import subprocess
import sys


def test_missing_database_url_gives_clear_error():
    r = subprocess.run(
        [sys.executable, "-c", "import app.config"],
        env={"PATH": "/usr/bin"}, capture_output=True, text=True,
    )
    assert r.returncode != 0 and "DATABASE_URL is not set" in r.stderr

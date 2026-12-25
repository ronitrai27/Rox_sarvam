# /// script
# requires-python = ">=3.12"
# dependencies = ["e2b>=2.0"]
# ///
"""Builds ROX's own computer on E2B: a screen, Chrome and our hands, all running. Needed once, and again after a change in this folder:

uv run --env-file .env infra/computer/build.py
"""

from pathlib import Path

from e2b import Template, default_build_logger, wait_for_url

NAME = "rox-computer"
FILES = ["hands.py", "page.js", "start.sh"]

computer = (
    Template(file_context_path=Path(__file__).parent)
    .from_template("desktop")
    .set_user("root")
    .run_cmd("python3 -m pip install -q playwright==1.66.1 && python3 -c 'import playwright.sync_api'")
    .copy("live.html", "/opt/noVNC/live.html")
    .copy(FILES, "/home/user/")
    .run_cmd("sed -i 's/\\r$//' /home/user/start.sh && chmod -R a+rX /opt/noVNC /home/user && chmod +x /home/user/start.sh")
    .set_user("user")
    .set_workdir("/home/user")
    .set_start_cmd("/home/user/start.sh", wait_for_url("http://localhost:7000/ok"))
)

if __name__ == "__main__":
    Template.build(computer, NAME, cpu_count=4, memory_mb=4096, on_build_logs=default_build_logger())

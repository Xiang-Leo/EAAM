"""Exercise the built backend image with synthetic data only, on loopback ports."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

REPO = Path(__file__).resolve().parents[1]


def run(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT).strip()


def smoke(image):
    owner = f"{os.getuid()}:{os.getgid()}"
    active = set()
    with tempfile.TemporaryDirectory(prefix="eaam-container-schema-") as folder:
        root = Path(folder)
        for name in ("legacy", "missing", "migrated", "restore"):
            (root / name).mkdir(mode=0o700)

        def task(*args):
            return run("docker", "run", "--rm", "--network", "none", "--user", owner,
                       "--mount", f"type=bind,source={REPO},target=/workspace,readonly",
                       "--mount", f"type=bind,source={root},target=/test", image, *args)

        def start(directory):
            cid = run("docker", "run", "--detach", "--user", owner,
                      "--publish", "127.0.0.1::8000",
                      "--mount", f"type=bind,source={directory},target=/state",
                      "--env", "APP_ENV=production",
                      "--env", "DATABASE_URL=sqlite:////state/ancient_calculus.db",
                      "--env", "ADMIN_PASSWORD=isolated-ci-only-not-a-real-secret",
                      "--env", "ADMIN_UPLOAD_DIR=/tmp/uploads",
                      "--env", "CORS_ORIGINS=[]", image)
            active.add(cid)
            return cid

        def remove(cid):
            run("docker", "rm", "--force", cid)
            active.discard(cid)

        def assert_rejected(directory):
            cid = start(directory)
            for _ in range(30):
                if run("docker", "inspect", "--format", "{{.State.Running}}", cid) == "false":
                    break
                time.sleep(0.5)
            assert run("docker", "inspect", "--format", "{{.State.ExitCode}}", cid) != "0"
            assert run("docker", "inspect", "--format", "{{.State.Running}}", cid) == "false"
            remove(cid)

        def assert_ready(directory):
            cid = start(directory)
            address = run("docker", "port", cid, "8000/tcp")
            assert address.startswith("127.0.0.1:"), address
            base = "http://" + address
            for _ in range(40):
                try:
                    with urllib.request.urlopen(base + "/health/ready", timeout=2) as response:
                        assert json.load(response)["status"] == "ready"
                    break
                # Docker may accept the TCP connection before Uvicorn listens.
                except (urllib.error.URLError, OSError):
                    time.sleep(0.5)
            else:
                raise AssertionError("Migrated image never became ready: " + run("docker", "logs", cid))
            with urllib.request.urlopen(base + "/api/summary", timeout=5) as response:
                summary = json.load(response)
            assert (summary["sample_count"], summary["taxon_count"], summary["abundance_count"]) == (1, 0, 0)
            remove(cid)

        try:
            task("python", "-c", "from sqlalchemy import create_engine; from app.base import Base; "
                 "import app.models; e=create_engine('sqlite:////test/legacy/ancient_calculus.db'); "
                 "Base.metadata.create_all(e); "
                 "c=e.connect(); c.exec_driver_sql(\"INSERT INTO samples(sample_id) VALUES ('CI_ONLY')\"); "
                 "c.commit(); c.close(); e.dispose()")
            # Negative startup may set WAL pragmas but must not stamp or create tables.
            assert_rejected(root / "legacy")
            assert_rejected(root / "missing")
            assert not (root / "missing/ancient_calculus.db").exists()
            source = root / "legacy/ancient_calculus.db"
            original = hashlib.sha256(source.read_bytes()).hexdigest()
            result = json.loads(task("python", "/workspace/scripts/stage_schema_migration.py",
                                     "--source-db", "/test/legacy/ancient_calculus.db",
                                     "--output-db", "/test/migrated/ancient_calculus.db"))
            assert result["counts"]["samples"] == 1
            assert hashlib.sha256(source.read_bytes()).hexdigest() == original
            assert_ready(root / "migrated")
            before = json.loads(task("python", "/workspace/scripts/backup_sqlite.py",
                                     "--source", "/test/migrated/ancient_calculus.db",
                                     "--destination", "/test/before-recreate.db"))
            assert_ready(root / "migrated")
            restored = json.loads(task("python", "/workspace/scripts/backup_sqlite.py",
                                       "--source", "/test/migrated/ancient_calculus.db",
                                       "--destination", "/test/restore/ancient_calculus.db"))
            assert before["logical_sha256"] == restored["logical_sha256"]
            assert before["schema_revisions"] == ["20261202_01"]
            assert_ready(root / "restore")
            print("PASS: missing/legacy rejection, migration, readiness, recreate, verified restore")
        finally:
            for cid in list(active):
                remove(cid)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, help="Locally built backend image; never a production container")
    smoke(parser.parse_args().image)

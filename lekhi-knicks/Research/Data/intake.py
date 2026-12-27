"""Foreground intake for authorized files only. No network, model or playback control."""

import argparse
import fcntl
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from local_film import INBOX
from study000 import OUT, SOURCE, read, verify


def eligible(folder):
    if folder.is_symlink():
        raise ValueError("Linked inbox")
    return sorted(
        p
        for p in folder.iterdir()
        if p.suffix in {".mov", ".m4v", ".mp4"} and p.stem.isdecimal()
    )


def tick(state, folder, approved, run, free=None):
    paths = eligible(folder)

    def end(label):
        state["status"] = label
        return label

    if not paths:
        state.clear()
        return end("waiting")
    if any(p.stem not in approved or p.is_symlink() or not p.is_file() for p in paths):
        return end("unverified game")
    if len(set(p.stem for p in paths)) != len(paths):
        return end("duplicate")
    files = {}
    for p in paths:
        info = p.stat()
        files[p.name] = [info.st_size, info.st_mtime_ns, info.st_ctime_ns]
    if files != state.get("files"):
        state.clear()
        state.update(files=files, failures=0)
        return end("settling")
    if not all(a[0] for a in files.values()):
        return end("settling")
    if state.get("done"):
        return end("complete")
    if state["failures"] >= 2:
        return end("blocked")
    if free is None:
        free = shutil.disk_usage(folder).free
    if free < 5 * 1024**3:
        return end("low disk")
    try:
        run()
    except (OSError, subprocess.SubprocessError):
        state["failures"] += 1
        return end("retry" if state["failures"] == 1 else "blocked")
    if paths != eligible(folder) or any(
        p.stat().st_ctime_ns != files[p.name][2] for p in paths
    ):
        state.clear()
        return end("settling")
    state["done"] = True
    return end("complete")


def notify(state, status, emit):
    if status in {"unverified game", "duplicate", "low disk", "blocked", "complete"}:
        if state.get("announced") != status:
            emit("Knicks film intake · " + status)
            state["announced"] = status
    else:
        state.pop("announced", None)


def desktop(message):
    # Only fixed status labels, no user text, paths or game IDs.
    result = subprocess.run(
        [
            "/usr/bin/osascript",
            "-e",
            f'display notification "{message}" with title "Knicks"',
        ],
        check=False,
        timeout=10,
    )
    if result.returncode:
        print("Check terminal for intake status.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--approved",
        nargs="+",
        required=True,
        help="IDs of verified games cleared for analysis and local clipping",
    )
    parser.add_argument("--once", action="store_true")
    parser.add_argument(
        "--notify",
        action="store_true",
        help="Bundle status changes into local notifications",
    )
    args = parser.parse_args()
    os.umask(0o077)
    verify()
    if not set(args.approved) <= {x["game_id"] for x in read(SOURCE / "index.csv")}:
        parser.error("Outside frozen snapshot")
    statefile = OUT / "intake.json"
    with (OUT / "intake.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = json.loads(statefile.read_text()) if statefile.exists() else {}
        old = None
        print("Local files only. Ctrl-C stops this session.", flush=True)

        def run():
            print("Processing stable sources", flush=True)
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(Path(__file__).with_name("film_pairs.py")),
                    "--locked",
                    "--export",
                    "--stable-sources",
                    json.dumps(state["files"]),
                ],
                check=True,
            )

        while True:
            status = tick(state, INBOX, set(args.approved), run)
            if status != old:
                print("Film intake · " + status, flush=True)
            if args.notify:
                try:
                    notify(state, status, desktop)
                except (OSError, subprocess.SubprocessError):
                    print("Desktop notification unavailable", flush=True)
            old = status
            state["heartbeat"] = int(time.time())
            tmp = statefile.with_suffix(".tmp")
            tmp.write_text(json.dumps(state))
            tmp.replace(statefile)
            if args.once:
                break
            time.sleep(20)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Intake stopped.")

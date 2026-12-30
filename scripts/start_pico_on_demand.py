#!/usr/bin/env python3
# Copyright (C) 2026 SpacemiT (Hangzhou) Technology Co. Ltd.
# SPDX-License-Identifier: Apache-2.0
"""Start pico_runtime once the operator starts the PICO planner.

It keeps running afterwards, so the headset stays connected for the next run. It ends with this process.
A pico_runtime that was started by hand is left alone. This process only reads the status.
"""
import argparse
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import time

BIN = Path(__file__).resolve().parent
# It is WARMING until the first pose arrives. READY means that a run has ended.
WAITING = re.compile(r" planner=pico_teleop:(LOADING|WARMING|GENERATING|RUNNING)(\s|$)")
RETRY_S = 5.0


def started_by_hand():
    return subprocess.run(["pgrep", "-x", "pico_main|pico_runtime"],  # noqa: S603, S607
                          stdout=subprocess.DEVNULL, check=False).returncode == 0


def selected(connection):
    try:
        status = subprocess.run([str(BIN / "hmi_tui"), "--connection", connection, "--status"],  # noqa: S603
                                capture_output=True, check=False, text=True, timeout=3)
    except subprocess.TimeoutExpired:
        return False
    return status.returncode == 0 and WAITING.search(status.stdout) is not None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--connection", required=True)
    connection = parser.parse_args().connection
    arguments = shlex.split(os.environ.get("G1_PICO_ARGS", ""))
    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, lambda *_: sys.exit(0))
    os.nice(10)
    pico = None
    retry_at = 0.0
    try:
        while True:
            if pico is not None and pico.poll() is not None:
                print(f"pico_runtime 已退出（{pico.returncode}）", flush=True)
                pico = None
                retry_at = time.monotonic() + RETRY_S
            if pico is None and time.monotonic() >= retry_at and selected(connection) and not started_by_hand():
                print("已选择遥操，启动 pico_runtime", flush=True)
                pico = subprocess.Popen([str(BIN / "run_pico_g1.sh"), *arguments],  # noqa: S603
                                        stdin=subprocess.DEVNULL)
            time.sleep(0.5)
    finally:
        if pico is not None and pico.poll() is None:
            pico.send_signal(signal.SIGINT)
            try:
                pico.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pico.kill()


if __name__ == "__main__":
    main()

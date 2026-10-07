#!/usr/bin/env python3
"""Go1 mode + wirelessRemote watch tool.

Shows only changing HighState/LowState fields that are useful for
mode-transition debugging:
- HighState.mode / gaitType / progress / bodyHeight
- HighState.wirelessRemote (raw bytes, and change notice)
- LowState.tick / footForce / imu rpy

Defaults are based on the Unitree Go1 Python SDK layout used in this session.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from typing import Iterable, Sequence

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SDK_PY = os.path.join(SCRIPT_DIR, "third_party", "unitree_legged_sdk", "lib", "python", "amd64")
# Fallback to sibling SDK path if the script is placed inside the SDK tree.
SDK_PY_ALT = os.path.join(SCRIPT_DIR, "..", "lib", "python", "amd64")

for p in (SDK_PY, SDK_PY_ALT):
    if os.path.isdir(p) and p not in sys.path:
        sys.path.append(p)

try:
    import robot_interface as sdk
except Exception as exc:  # pragma: no cover
    raise SystemExit(
        "Failed to import robot_interface. Check that the SDK .so exists and Python path is correct.\n"
        f"Details: {exc}"
    )


LOWLEVEL = 0xFF
HIGHLEVEL = 0xEE

MODE_NAME = {
    0: "Idle",
    1: "ForceStand",
    2: "VelocityWalk",
    3: "PositionWalk",
    4: "PathWalk",
    5: "StandDownOrRecovery",
    6: "StandUp",
    7: "Damping",
    8: "RecoveryStand",
    9: "Backflip",
    10: "JumpYaw",
    11: "StraightHand",
}

GAIT_NAME = {
    0: "Idle",
    1: "Trot",
    2: "TrotRunning",
    3: "ClimbStair",
    4: "TrotObstacle",
}


def fmt_bytes(data: Sequence[int]) -> str:
    return "[" + ",".join(f"{int(x):02X}" for x in data) + "]"


def changed(a: Sequence[int], b: Sequence[int]) -> bool:
    if len(a) != len(b):
        return True
    return any(int(x) != int(y) for x, y in zip(a, b))


def as_float_list(seq: Iterable[float]) -> list[float]:
    return [float(x) for x in seq]


def build_udp(level: int, local_port: int, robot_ip: str, robot_port: int):
    udp = sdk.UDP(level, local_port, robot_ip, robot_port)
    return udp


def main() -> int:
    parser = argparse.ArgumentParser(description="Watch Go1 mode and wirelessRemote changes")
    parser.add_argument("--robot-ip-low", default="192.168.123.10", help="Low-level robot IP (default: 192.168.123.10)")
    parser.add_argument("--robot-ip-high", default="192.168.123.161", help="High-level robot IP (default: 192.168.123.161)")
    parser.add_argument("--low-port", type=int, default=8080, help="Low-level local port (default: 8080)")
    parser.add_argument("--high-port", type=int, default=8080, help="High-level local port (default: 8080)")
    parser.add_argument("--low-robot-port", type=int, default=8007, help="Low-level robot port (default: 8007)")
    parser.add_argument("--high-robot-port", type=int, default=8082, help="High-level robot port (default: 8082)")
    parser.add_argument("--interval", type=float, default=0.2, help="Seconds between samples (default: 0.2)")
    parser.add_argument("--every", type=int, default=1, help="Print every N samples even when unchanged (default: 1)")
    parser.add_argument("--cycles", type=int, default=0, help="Number of cycles, 0 means forever")
    parser.add_argument("--show-low", action="store_true", help="Also print compact low-state values")
    args = parser.parse_args()

    low_udp = build_udp(LOWLEVEL, args.low_port, args.robot_ip_low, args.low_robot_port)
    high_udp = build_udp(HIGHLEVEL, args.high_port, args.robot_ip_high, args.high_robot_port)

    low_state = sdk.LowState()
    high_state = sdk.HighState()
    low_cmd = sdk.LowCmd()
    high_cmd = sdk.HighCmd()
    low_udp.InitCmdData(low_cmd)
    high_udp.InitCmdData(high_cmd)

    prev_mode = None
    prev_gait = None
    prev_remote = None
    prev_tick = None
    prev_print_sample = -1

    sample = 0
    print("Go1 mode + remote watch started. Ctrl+C to exit.")
    while True:
        # Keep both channels active; some SDK builds expect a send/recv exchange.
        low_udp.SetSend(low_cmd)
        low_udp.Send()
        low_udp.Recv()
        low_udp.GetRecv(low_state)

        high_udp.SetSend(high_cmd)
        high_udp.Send()
        high_udp.Recv()
        high_udp.GetRecv(high_state)

        mode = int(high_state.mode)
        gait = int(high_state.gaitType)
        remote = [int(x) for x in high_state.wirelessRemote]
        tick = int(getattr(low_state, "tick", 0))

        mode_changed = (mode != prev_mode)
        gait_changed = (gait != prev_gait)
        remote_changed = (prev_remote is None) or changed(remote, prev_remote)
        tick_changed = (tick != prev_tick)

        should_print = mode_changed or gait_changed or remote_changed or tick_changed
        if args.every > 0 and (sample - prev_print_sample) >= args.every:
            should_print = True

        if should_print:
            print("=" * 78)
            print(f"sample={sample} tick={tick} high_mode={mode} ({MODE_NAME.get(mode, 'Unknown')}) gait={gait} ({GAIT_NAME.get(gait, 'Unknown')})")
            print(f"progress={float(high_state.progress):.3f} bodyHeight={float(high_state.bodyHeight):.3f} yawSpeed={float(high_state.yawSpeed):.3f}")
            print(f"wirelessRemote={fmt_bytes(remote)}")
            if prev_remote is not None and remote_changed:
                diffs = [i for i, (a, b) in enumerate(zip(remote, prev_remote)) if int(a) != int(b)]
                print(f"remote_changed_bytes={diffs}")

            if args.show_low:
                rpy = as_float_list(low_state.imu.rpy)
                ff = [int(x) for x in low_state.footForce]
                print(f"low_rpy_deg=({rpy[0]*57.2958:+7.2f}, {rpy[1]*57.2958:+7.2f}, {rpy[2]*57.2958:+7.2f})")
                print(f"low_footForce={ff}")

            prev_print_sample = sample

        prev_mode = mode
        prev_gait = gait
        prev_remote = remote
        prev_tick = tick
        sample += 1

        if args.cycles and sample >= args.cycles:
            break
        time.sleep(args.interval)

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("Interrupted.")

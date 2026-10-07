#!/usr/bin/env python3
"""
Go1 low-level state diagnostic reader.

- Reads LowState from the robot.
- Uses the Go1 main controller IP by default: 192.168.123.10
- Tries to send a passive low-level packet first, because some Go1 setups
  only reply reliably after a low-level exchange starts.
- Prints a clear warning if the received state looks stale/zero.

Run from anywhere:
    python get_state_fixed.py
Optional:
    python get_state_fixed.py --robot-ip 192.168.123.10 --cycles 10
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from typing import Any


def _add_sdk_path() -> None:
    script_dir = os.path.dirname(os.path.abspath(__file__))
    sdk_py = os.path.join(script_dir, "..", "lib", "python", "amd64")
    if sdk_py not in sys.path:
        sys.path.append(sdk_py)


_add_sdk_path()

try:
    import robot_interface as sdk
except ModuleNotFoundError as exc:
    raise SystemExit(
        "Could not import robot_interface. "
        "Check that unitree_legged_sdk/lib/python/amd64 exists and matches your Python version."
    ) from exc


LOWLEVEL = 0xFF
DEFAULT_ROBOT_IP = "192.168.123.10"
DEFAULT_LOCAL_IP = "192.168.123.161"
DEFAULT_CMD_PORT = 8080
DEFAULT_STATE_PORT = 8007


def _make_low_cmd() -> Any | None:
    """Create and initialize LowCmd if the SDK exposes it."""
    if not hasattr(sdk, "LowCmd"):
        return None

    cmd = sdk.LowCmd()

    # Some SDK builds expose InitCmdData(cmd), others rely on zero-initialized cmd.
    try:
        udp_tmp = getattr(_make_low_cmd, "_udp_tmp", None)
        if udp_tmp is not None and hasattr(udp_tmp, "InitCmdData"):
            udp_tmp.InitCmdData(cmd)
    except Exception:
        pass

    return cmd


def _fmt_rpy_deg(state: Any) -> str:
    try:
        roll = state.imu.rpy[0] * 57.2958
        pitch = state.imu.rpy[1] * 57.2958
        yaw = state.imu.rpy[2] * 57.2958
        return f"{roll:7.2f}, {pitch:7.2f}, {yaw:7.2f}"
    except Exception:
        return "   n/a,    n/a,    n/a"


def _is_stale_state(state: Any) -> bool:
    """Heuristic for a completely empty / uninitialized state."""
    try:
        tick = int(getattr(state, "tick", 0))
    except Exception:
        tick = 0

    try:
        rpy = list(state.imu.rpy)
        foot_force = list(state.footForce)
        motor_modes = [int(state.motorState[i].mode) for i in range(12)]
    except Exception:
        return False

    all_zero_rpy = all(abs(float(x)) < 1e-9 for x in rpy)
    all_zero_foot = all(int(x) == 0 for x in foot_force)
    all_zero_motors = all(int(m) == 0 for m in motor_modes)

    return tick == 0 and all_zero_rpy and all_zero_foot and all_zero_motors


def main() -> int:
    parser = argparse.ArgumentParser(description="Go1 low-level state diagnostic reader")
    parser.add_argument("--robot-ip", default=DEFAULT_ROBOT_IP, help="Go1 main controller IP")
    parser.add_argument("--local-ip", default=DEFAULT_LOCAL_IP, help="Local NIC IP used for UDP bind")
    parser.add_argument("--cmd-port", type=int, default=DEFAULT_CMD_PORT, help="Local command port")
    parser.add_argument("--state-port", type=int, default=DEFAULT_STATE_PORT, help="Robot state port")
    parser.add_argument("--interval", type=float, default=1.0, help="Print interval in seconds")
    parser.add_argument("--cycles", type=int, default=0, help="Number of samples to print (0 = infinite)")
    args = parser.parse_args()

    udp = sdk.UDP(LOWLEVEL, args.cmd_port, args.robot_ip, args.state_port)
    _make_low_cmd._udp_tmp = udp  # type: ignore[attr-defined]

    state = sdk.LowState()
    cmd = _make_low_cmd()

    print(f"UDP Initialized. socketfd: {getattr(udp, 'sockfd', 'n/a')}   Port: {args.cmd_port}")
    print(f"[status] robot_ip={args.robot_ip} local_ip={args.local_ip} state_port={args.state_port}")
    print("[status] If tick stays 0, the robot may not be replying on the low-level endpoint.")
    print("[status] Ctrl+C to exit")

    sample = 0
    stale_count = 0

    try:
        while True:
            # Passive low-level exchange when cmd is available.
            if cmd is not None:
                try:
                    if hasattr(udp, "SetSend"):
                        udp.SetSend(cmd)
                    if hasattr(udp, "Send"):
                        udp.Send()
                except Exception as exc:
                    print(f"[warn] Send failed: {exc}")

            try:
                udp.Recv()
                udp.GetRecv(state)
            except Exception as exc:
                print(f"[warn] Recv/GetRecv failed: {exc}")
                time.sleep(args.interval)
                continue

            if _is_stale_state(state):
                stale_count += 1
            else:
                stale_count = 0

            print("=" * 60)
            tick = int(getattr(state, "tick", 0))
            print(f"[status] sample={sample} stale_count={stale_count}")
            print(f"tick={tick}  rpy_deg=({_fmt_rpy_deg(state)})")

            try:
                print(f"FootForce : {list(state.footForce)}")
            except Exception:
                print("FootForce : n/a")

            for i in range(12):
                try:
                    m = state.motorState[i]
                    print(
                        f"  {i:02d} "
                        f"mode={int(m.mode):3d} "
                        f"q={float(m.q):+8.3f} "
                        f"dq={float(m.dq):+8.3f} "
                        f"tau={float(m.tauEst):+8.3f}"
                    )
                except Exception as exc:
                    print(f"  {i:02d} n/a ({exc})")

            if stale_count >= 3:
                print("[warn] State looks stale. Check the robot IP and low-level communication path.")
                print(f"[warn] Expected robot IP is usually {DEFAULT_ROBOT_IP}; your Pi SSH IP is different.")

            sample += 1
            if args.cycles and sample >= args.cycles:
                break

            time.sleep(args.interval)

    except KeyboardInterrupt:
        print("\n[status] Interrupted by user.")
    finally:
        print("Closing UDP.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

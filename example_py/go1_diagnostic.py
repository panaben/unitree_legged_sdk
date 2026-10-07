#!/usr/bin/env python3

import os
import sys
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SDK_PY = os.path.join(SCRIPT_DIR, "..", "lib", "python", "amd64")
sys.path.append(SDK_PY)

import robot_interface as sdk

LOWLEVEL = 0xff
HIGHLEVEL = 0xee

ROBOT_IP = "192.168.123.10"

# --------------------------
# Low
# --------------------------

low_udp = sdk.UDP(LOWLEVEL, 8080, "192.168.123.10", 8007)
low_state = sdk.LowState()
low_cmd = sdk.LowCmd()

low_udp.InitCmdData(low_cmd)

# --------------------------
# High
# --------------------------

high_udp = sdk.UDP(HIGHLEVEL, 8080, "192.168.123.161", 8082)
high_state = sdk.HighState()
high_cmd = sdk.HighCmd()

high_udp.InitCmdData(high_cmd)


MODE_NAME = {
    0: "Idle",
    1: "Force Stand",
    2: "Walk",
    3: "Run",
    4: "Damping",
    5: "Recovery",
    6: "Stand",
}

GAIT_NAME = {
    0: "Idle",
    1: "Trot",
    2: "Trot Running",
    3: "Climb",
}


def exchange(udp, cmd, state):
    udp.SetSend(cmd)
    udp.Send()
    udp.Recv()
    udp.GetRecv(state)


while True:

    exchange(low_udp, low_cmd, low_state)
    exchange(high_udp, high_cmd, high_state)

    print("\033[2J\033[H")

    print("=" * 70)
    print("Go1 Diagnostic")
    print("=" * 70)

    print("\nHighState")
    print("--------------------------------")

    print(f"Mode         : {high_state.mode} ({MODE_NAME.get(high_state.mode,'Unknown')})")
    print(f"Gait         : {high_state.gaitType} ({GAIT_NAME.get(high_state.gaitType,'Unknown')})")
    print(f"Progress     : {high_state.progress}")
    print(f"Body Height  : {high_state.bodyHeight:.3f}")

    print(
        f"Position     : "
        f"{high_state.position[0]:.3f}, "
        f"{high_state.position[1]:.3f}, "
        f"{high_state.position[2]:.3f}"
    )

    print(
        f"Velocity     : "
        f"{high_state.velocity[0]:.3f}, "
        f"{high_state.velocity[1]:.3f}, "
        f"{high_state.velocity[2]:.3f}"
    )

    print(f"Yaw Speed    : {high_state.yawSpeed:.3f}")
    print(list(high_state.wirelessRemote))

    print("\nLowState")
    print("--------------------------------")

    print(
        "RPY(deg)     : "
        f"{low_state.imu.rpy[0]*57.2958:7.2f}, "
        f"{low_state.imu.rpy[1]*57.2958:7.2f}, "
        f"{low_state.imu.rpy[2]*57.2958:7.2f}"
    )

    print("FootForce    :", list(low_state.footForce))

    print("\nMotors")
    print("--------------------------------")

    for i in range(12):
        m = low_state.motorState[i]
        print(
            f"{i:02d} "
            f"mode={m.mode:2d} "
            f"q={m.q:+7.3f} "
            f"dq={m.dq:+7.3f} "
            f"tau={m.tauEst:+7.3f}"
        )

    print("\nDiagnosis")
    print("--------------------------------")

    if high_state.mode == 5:
        print("Recovery Mode")

    if high_state.mode == 6:
        print("Standing")

    if high_state.gaitType == 0:
        print("Robot not walking")

    if sum(low_state.footForce) == 0:
        print("FootForce ERROR")

    time.sleep(0.5)
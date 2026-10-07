import os
import sys

sys.path.append("third_party/unitree_legged_sdk/lib/python/amd64")
import robot_interface as sdk

print(dir(sdk.HighState()))
print(dir(sdk.HighCmd()))
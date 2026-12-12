"""VRRP failover test: shut R2 e0/0 and R3 must become Master; open it again and R2 must take the role back."""
import time

import evelib
from vpcs import vpcs_run

LAB = "/BGP/VRRP3.unl"
nodes = {n["name"]: n for n in evelib.lab_nodes(LAB)}


def open_router(name):
    conn = evelib.console(nodes[name]["port"])
    conn.enable()
    return conn


def show(conn, *cmds):
    return "\n".join(conn.send_command(c, read_timeout=60) for c in cmds)


r2, r3 = open_router("R2"), open_router("R3")
pc = nodes["VPC5"]["port"]

print("===== BEFORE")
print("R2: " + show(r2, "show vrrp brief | include Et"))
print("R3: " + show(r3, "show vrrp brief | include Et"))

print("\n===== R2 e0/0 (link to R1) shut down")
r2.send_config_set(["interface Ethernet0/0", "shutdown"])
time.sleep(8)
print("R2: " + show(r2, "show vrrp brief | include Et", "show track brief | include interface"))
print("R3: " + show(r3, "show vrrp brief | include Et"))
print("VPC5 -> R1 loopback:\n" + vpcs_run(pc, ["ping 100.100.100.1 -c 3", "trace 100.100.100.1 -m 3"]))

print("\n===== R2 e0/0 opened again (no shutdown)")
r2.send_config_set(["interface Ethernet0/0", "no shutdown"])
time.sleep(15)
print("R2: " + show(r2, "show vrrp brief | include Et", "show track brief | include interface"))
print("R3: " + show(r3, "show vrrp brief | include Et"))
print("VPC5 -> R1 loopback:\n" + vpcs_run(pc, ["ping 100.100.100.1 -c 3"]))

r2.disconnect()
r3.disconnect()

"""
VRRP lab on EVE-NG: object tracking on R2, DHCP on both R2 and R3 with a split range.
It copies the base lab, starts it, configures and saves every device, then checks the result.
The failover test itself is in failover_test.py.
"""
import base64
import time
import uuid
import xml.etree.ElementTree as ET

import evelib
from vpcs import vpcs_run

SRC = "/BGP/VRRP2.unl"
NEW = "/BGP/VRRP3.unl"
OFFSET = 10  # node/network IDs 11-18, so it can run beside VRRP2 (IDs 1-8)

DHCP = ["ip dhcp pool 10",
        " network 192.168.1.0 255.255.255.0",
        " default-router 192.168.1.1",
        " dns-server 8.8.8.8"]

CONFIGS = {
    "R1": ["hostname R1",
           "interface Loopback1", " ip address 100.100.100.1 255.255.255.255",
           "interface Ethernet0/0", " ip address 10.1.1.1 255.255.255.0", " no shutdown",
           "interface Ethernet0/1", " ip address 20.1.1.1 255.255.255.0", " no shutdown",
           "router ospf 1",
           " network 10.0.0.0 0.255.255.255 area 0",
           " network 20.0.0.0 0.255.255.255 area 0",
           " network 100.100.100.1 0.0.0.0 area 0",
           "line con 0", " logging synchronous"],
    "R2": ["hostname R2",
           "track 1 interface Ethernet0/0 line-protocol",
           "interface Ethernet0/0", " ip address 10.1.1.2 255.255.255.0", " no shutdown",
           "interface Ethernet0/1", " ip address 192.168.1.2 255.255.255.0",
           " vrrp 1 ip 192.168.1.1", " vrrp 1 priority 160", " vrrp 1 preempt",
           " vrrp 1 track 1 decrement 20", " no shutdown",
           "router ospf 1",
           " network 10.0.0.0 0.255.255.255 area 0",
           " network 192.0.0.0 0.255.255.255 area 0",
           "ip dhcp excluded-address 192.168.1.1 192.168.1.10",
           "ip dhcp excluded-address 192.168.1.131 192.168.1.254",
           *DHCP,
           "line con 0", " logging synchronous"],
    "R3": ["hostname R3",
           "interface Ethernet0/0", " ip address 192.168.1.3 255.255.255.0",
           " vrrp 1 ip 192.168.1.1", " vrrp 1 priority 150", " vrrp 1 preempt", " no shutdown",
           "interface Ethernet0/1", " ip address 20.1.1.2 255.255.255.0", " no shutdown",
           "router ospf 1",
           " network 20.0.0.0 0.255.255.255 area 0",
           " network 192.0.0.0 0.255.255.255 area 0",
           "ip dhcp excluded-address 192.168.1.1 192.168.1.130",
           "ip dhcp excluded-address 192.168.1.251 192.168.1.254",
           *DHCP,
           "line con 0", " logging synchronous"],
    "SW": ["hostname SW",
           "interface Ethernet0/0", " switchport trunk encapsulation dot1q", " switchport mode trunk",
           "interface Ethernet0/1", " switchport trunk encapsulation dot1q", " switchport mode trunk",
           "line con 0", " logging synchronous"],
}

# Notes shown on the EVE-NG canvas (prompt + command)
NOTES = [
    (10, 110, ["R2(config)#track 1 interface e0/0 line-protocol",
               "R2(config)#interface e0/1",
               "R2(config-if)#ip address 192.168.1.2 255.255.255.0",
               "R2(config-if)#vrrp 1 ip 192.168.1.1",
               "R2(config-if)#vrrp 1 priority 160",
               "R2(config-if)#vrrp 1 preempt",
               "R2(config-if)#vrrp 1 track 1 decrement 20",
               "R2(config-if)#exit",
               "R2(config)#ip dhcp excluded-address 192.168.1.1 192.168.1.10",
               "R2(config)#ip dhcp excluded-address 192.168.1.131 192.168.1.254",
               "R2(config)#ip dhcp pool 10",
               "R2(dhcp-config)#network 192.168.1.0 255.255.255.0",
               "R2(dhcp-config)#default-router 192.168.1.1",
               "R2(dhcp-config)#dns-server 8.8.8.8"]),
    (954, 150, ["R3(config)#interface e0/0",
                "R3(config-if)#ip address 192.168.1.3 255.255.255.0",
                "R3(config-if)#vrrp 1 ip 192.168.1.1",
                "R3(config-if)#vrrp 1 priority 150",
                "R3(config-if)#vrrp 1 preempt",
                "R3(config-if)#exit",
                "R3(config)#ip dhcp excluded-address 192.168.1.1 192.168.1.130",
                "R3(config)#ip dhcp excluded-address 192.168.1.251 192.168.1.254",
                "R3(config)#ip dhcp pool 10",
                "R3(dhcp-config)#network 192.168.1.0 255.255.255.0",
                "R3(dhcp-config)#default-router 192.168.1.1",
                "R3(dhcp-config)#dns-server 8.8.8.8"]),
]


def note_html(n, left, top, lines):
    return (f'<div id="customText{n}" class="customShape customText context-menu ui-resizable jtk-draggable '
            f'dragstopped" data-path="{n}" style="display: inline; position: absolute; left: {left}px; '
            f'top: {top}px; cursor: move; z-index: 1001;"><p align="center" style="vertical-align:top;'
            f'color:#000000;background-color:#ffffff;font-size:12px;font-weight: normal;">'
            + "<br>".join(lines) +
            '</p><div class="ui-resizable-handle ui-resizable-e" style="z-index: 90;"></div>'
            '<div class="ui-resizable-handle ui-resizable-s" style="z-index: 90;"></div>'
            '<div class="ui-resizable-handle ui-resizable-se ui-icon ui-icon-gripsmall-diagonal-se" '
            'style="z-index: 90;"></div></div>')


def build_lab_xml():
    with evelib.eve_ssh() as c, c.open_sftp() as sftp, sftp.open(evelib.LABS_DIR + SRC) as f:
        root = ET.fromstring(f.read())
    root.set("name", "VRRP3")
    root.set("id", str(uuid.uuid4()))
    for node in root.iter("node"):
        node.set("id", str(int(node.get("id")) + OFFSET))
        for intf in node.iter("interface"):
            intf.set("network_id", str(int(intf.get("network_id")) + OFFSET))
    for net in root.iter("network"):
        net.set("id", str(int(net.get("id")) + OFFSET))
    texts = root.find("objects/textobjects")
    for t in list(texts):
        texts.remove(t)
    for n, (left, top, lines) in enumerate(NOTES, start=1):
        t = ET.SubElement(texts, "textobject", id=str(n), name=f"txt {n}", type="text")
        ET.SubElement(t, "data").text = base64.b64encode(note_html(n, left, top, lines).encode()).decode()
    return ET.tostring(root, encoding="unicode", xml_declaration=False)


def console_ready(port, timeout=300):
    end = time.time() + timeout
    while time.time() < end:
        try:
            return evelib.console(port)
        except Exception:
            time.sleep(10)
    raise TimeoutError(f"device on port {port} did not get ready")


def run(conn, *cmds):
    return "\n".join(conn.send_command(c, read_timeout=60) for c in cmds)


# ---------- 1) lab file ----------
if NEW in evelib.labs():
    print(f"Lab already exists: {NEW} - using it")
else:
    xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + build_lab_xml() + "\n"
    with evelib.eve_ssh() as c, c.open_sftp() as sftp:
        with sftp.open(evelib.LABS_DIR + NEW, "w") as f:
            f.write(xml)
    evelib.eve_run("/opt/unetlab/wrappers/unl_wrapper -a fixpermissions")
    print(f"Lab created: {NEW}")

# ---------- 2) start the stopped devices, one by one ----------
evelib.start(NEW)
time.sleep(15)
nodes = {n["name"]: n for n in evelib.lab_nodes(NEW)}
for n in nodes.values():
    print(f"  {n['name']:<6} id {n['id']}  {n['status']}  port {n['port']}")

# ---------- 3) configure routers and switch ----------
for name, lines in CONFIGS.items():
    conn = console_ready(nodes[name]["port"])
    conn.enable()
    conn.send_config_set(lines[:1], read_timeout=60)  # hostname first, because it changes the prompt
    conn.set_base_prompt()
    conn.send_config_set(lines[1:], read_timeout=60)
    conn.save_config()
    print(f"{name}: configured and saved ({conn.find_prompt()})")
    conn.disconnect()

print("Waiting for OSPF and VRRP to settle (45s)...")
time.sleep(45)

# ---------- 4) PCs: get an address by DHCP and save ----------
for pc in ["VPC5", "VPC6", "VPC7", "VPC8"]:
    out = vpcs_run(nodes[pc]["port"], ["ip dhcp", "save"])
    ip_line = [l for l in out.splitlines() if "IP" in l and "GW" in l]
    print(f"{pc}: {ip_line[0].strip() if ip_line else out.strip()[-200:]}")

# ---------- 5) test ----------
r2 = console_ready(nodes["R2"]["port"])
r3 = console_ready(nodes["R3"]["port"])
r2.enable()
r3.enable()
for name, conn in (("R2", r2), ("R3", r3)):
    print(f"\n--- {name}\n" + run(conn, "show vrrp brief", "show track brief", "show ip dhcp binding"))
print("\n--- VPC5 ping R1 loopback\n" + vpcs_run(nodes["VPC5"]["port"], ["ping 100.100.100.1 -c 3"]))

r2.disconnect()
r3.disconnect()

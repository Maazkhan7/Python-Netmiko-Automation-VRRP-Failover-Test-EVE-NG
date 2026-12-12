"""
evelib.py - helper functions to reach an EVE-NG server and its lab devices.
Only SSH access to the EVE-NG server is needed. Logins are read from settings.json.

  eve_run("command")      -> run a command on the EVE-NG Linux server
  labs()                  -> all labs, for example '/BGP/MST.unl'
  lab_nodes(lab)          -> devices of a lab: name, image, running/stopped, console port
  start(lab) / stop(lab)  -> start/stop the whole lab (or one device with node_id)
  connect("R1")           -> Netmiko connection to the console of the running device R1
  ssh_device("10.1.1.1")  -> direct SSH to a device (when it has an IP and SSH)
"""
import json
import re
import shlex
import socket
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import paramiko
from netmiko import ConnectHandler

BASE = Path(__file__).resolve().parent
SETTINGS = json.loads((BASE / "settings.json").read_text(encoding="utf-8"))
EVE = SETTINGS["eve_host"]
LABS_DIR = "/opt/unetlab/labs"
TENANT = 0  # EVE-NG Community: admin user = tenant 0


# ---------------- EVE-NG server (Linux) via SSH ----------------
def eve_ssh():
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(EVE, username=SETTINGS["eve_ssh_user"], password=SETTINGS["eve_ssh_password"],
                   timeout=10, look_for_keys=False, allow_agent=False)
    return client


def _run(client, command, timeout=120):
    _, out, err = client.exec_command(command, timeout=timeout)
    return (out.read() + err.read()).decode(errors="ignore").strip()


def eve_run(command, timeout=120):
    with eve_ssh() as client:
        return _run(client, command, timeout)


# ---------------- Labs and devices ----------------
def labs():
    out = eve_run(f"find {LABS_DIR} -name '*.unl' | sort")
    return [line[len(LABS_DIR):] for line in out.splitlines() if line.endswith(".unl")]


def _running_ports(client):
    """{(lab_uuid, node_id): console_port} for the devices that are running now."""
    out = _run(client, "for p in $(pgrep -f '_wrapper|i86bi|qemu-system|dynamips|vpcs'); "
                       "do readlink /proc/$p/cwd; done")
    running = {}
    for m in re.finditer(r"/opt/unetlab/tmp/(\d+)/([0-9a-f-]+)/(\d+)", out):
        tenant, lab_id, node_id = int(m[1]), m[2], int(m[3])
        running[(lab_id, node_id)] = 32768 + 128 * tenant + node_id
    return running


def lab_nodes(lab=None):
    """List the devices of one lab (or of all labs when lab=None)."""
    result = []
    with eve_ssh() as client:
        running = _running_ports(client)
        with client.open_sftp() as sftp:
            for path in ([lab] if lab else labs()):
                with sftp.open(LABS_DIR + path) as f:
                    root = ET.fromstring(f.read())
                lab_id = root.get("id")
                for n in root.iter("node"):
                    nid = int(n.get("id"))
                    port = running.get((lab_id, nid))
                    result.append({
                        "lab": path, "id": nid, "name": n.get("name"),
                        "type": n.get("type"), "image": n.get("image"),
                        "status": "running" if port else "stopped",
                        "port": port or 32768 + 128 * TENANT + nid,
                    })
    return result


def _wrapper(action, lab, node_id=None):
    cmd = f"/opt/unetlab/wrappers/unl_wrapper -a {action} -T {TENANT} -F {shlex.quote(LABS_DIR + lab)}"
    if node_id is not None:
        cmd += f" -D {int(node_id)}"
    return eve_run(cmd)


def start(lab, node_id=None):
    """One device, or the whole lab. A whole lab is started one device at a time:
    when all start together, EVE-NG sometimes fails to create a TAP interface."""
    if node_id is not None:
        return _wrapper("start", lab, node_id)
    out = []
    for n in lab_nodes(lab):
        if n["status"] != "running":
            out.append(_wrapper("start", lab, n["id"]))
            time.sleep(1)
    return "\n".join(out)


def stop(lab, node_id=None):
    return _wrapper("stop", lab, node_id)


def find_node(name):
    """Find a device by name. A running one wins; if settings has 'lab', only that lab is searched."""
    nodes = lab_nodes(SETTINGS.get("lab") or None)
    matches = [n for n in nodes if (n["name"] or "").lower() == name.lower()]
    running = [n for n in matches if n["status"] == "running"]
    if len(running) == 1:
        return running[0]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise LookupError(f"Device '{name}' was not found in any lab")
    raise LookupError(f"Device '{name}' is in several labs: {[n['lab'] for n in matches]} - "
                      f"start the lab you want to work on")


# ---------------- Device connection ----------------
def _wake_console(port, attempts=30):
    """Press Enter on the console and answer the first-boot questions of a new Cisco device."""
    with socket.create_connection((EVE, port), timeout=10) as s:
        s.settimeout(2)
        for _ in range(attempts):
            s.sendall(b"\r\n")
            time.sleep(2)
            try:
                text = s.recv(65535).decode(errors="ignore")
            except socket.timeout:
                text = ""
            if "initial configuration dialog" in text or "[yes/no]" in text:
                s.sendall(b"no\r\n")
                time.sleep(5)
            elif "terminate autoinstall" in text:
                s.sendall(b"yes\r\n")
                time.sleep(5)
            elif re.search(r"[>#]\s*$", text) or re.search(r"(?i)(username|login|password)\s*:\s*$", text):
                return True
    return False


def console(port, device_type="cisco_ios_telnet"):
    """Netmiko connection to a device through its EVE-NG console port (telnet)."""
    _wake_console(port)
    return ConnectHandler(
        device_type=device_type, host=EVE, port=port,
        username=SETTINGS["device_username"], password=SETTINGS["device_password"],
        secret=SETTINGS["device_enable_secret"], timeout=30, global_delay_factor=2,
    )


def connect(name, device_type="cisco_ios_telnet"):
    """Connect to a lab device by name, for example connect('R1')."""
    node = find_node(name)
    if node["status"] != "running":
        raise RuntimeError(f"{name} ({node['lab']}) is stopped - start it first")
    return console(node["port"], device_type)


def ssh_device(ip, device_type="cisco_ios"):
    """Direct SSH to a device (when a management IP and SSH are configured on it)."""
    return ConnectHandler(
        device_type=device_type, host=ip,
        username=SETTINGS["device_username"], password=SETTINGS["device_password"],
        secret=SETTINGS["device_enable_secret"], timeout=30,
    )

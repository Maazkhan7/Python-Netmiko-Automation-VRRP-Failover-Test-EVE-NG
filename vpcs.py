"""
Run commands on VPCS (the small PCs of EVE-NG).
Use:  python vpcs.py VPC5 VPC6 "show ip" "ping 192.168.1.1 -c 3"
"""
import socket
import sys
import time

from evelib import EVE, find_node


def vpcs_run(port, commands, wait=8):
    out = []
    with socket.create_connection((EVE, port), timeout=10) as s:
        s.settimeout(1)

        def read(seconds):
            end, buf = time.time() + seconds, b""
            while time.time() < end:
                try:
                    chunk = s.recv(65535)
                    if not chunk:
                        break
                    buf += chunk
                except socket.timeout:
                    if buf.rstrip().endswith(b">"):
                        break
            return buf.decode(errors="ignore")

        s.sendall(b"\r\n")
        read(2)
        for cmd in commands:
            s.sendall(cmd.encode() + b"\r\n")
            out.append(read(wait if cmd.startswith(("ping", "trace", "ip dhcp")) else 3))
    return "".join(out)


if __name__ == "__main__":
    args = sys.argv[1:]
    pcs = [a for a in args if a.upper().startswith("VPC")]
    commands = [a for a in args if not a.upper().startswith("VPC")] or ["show ip"]
    for name in pcs:
        print(f"\n{'#' * 15} {name} {'#' * 15}")
        print(vpcs_run(find_node(name)["port"], commands))

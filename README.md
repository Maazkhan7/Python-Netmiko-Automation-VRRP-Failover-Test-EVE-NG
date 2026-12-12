<div align="center">

# Python Automation on EVE-NG: VRRP Failover Test with Netmiko

![Lab](https://img.shields.io/badge/Lab-EVE--NG-0A66C2) ![Language](https://img.shields.io/badge/Python-Netmiko-1f6feb) ![Topic](https://img.shields.io/badge/Topic-VRRP-2ea44f)

</div>

---

## Overview

Two Python scripts build and test a redundant gateway on EVE-NG. The first configures three routers and a switch with VRRP, object tracking, OSPF and DHCP on both gateways. The second shuts the uplink of the master router, checks that the backup takes over, then restores the link and checks that the master takes the role back.

| Item | Detail |
|---|---|
| **Lab date** | 13 December 2026 |
| **Platform** | EVE-NG Community, Cisco IOL routers and switch |
| **Virtual gateway** | 192.168.1.1, VRRP group 1 |
| **R2** | 192.168.1.2, priority 160, tracks its uplink e0/0 (decrement 20) |
| **R3** | 192.168.1.3, priority 150 |
| **DHCP** | R2 gives .11 to .130, R3 gives .131 to .250 |

## Topology

<p align="center">
  <img src="topology.png" alt="VRRP topology" width="900">
</p>

> 📝 **Note:** this is the drawing of the base lab. The scripts set R2 to 192.168.1.2 and R3 to 192.168.1.3, and the notes on the right side belong to R3.

## How the Failover Works

R2 watches its link to R1 with object tracking. When that link goes down, its priority drops from 160 to 140. R3 has 150, so R3 becomes the master. The PCs keep 192.168.1.1 as their gateway and notice nothing.

```cisco
track 1 interface Ethernet0/0 line-protocol
interface Ethernet0/1
 vrrp 1 ip 192.168.1.1
 vrrp 1 priority 160
 vrrp 1 preempt
 vrrp 1 track 1 decrement 20
```

## Verification

### 1. Before the test: R2 is master

```text
R2: Et0/1              1   160 3375       Y  Master  192.168.1.2     192.168.1.1
R3: Et0/0              1   150 3414       Y  Backup  192.168.1.2     192.168.1.1
```

### 2. R2 uplink shut down: R3 takes over

The PC still reaches 100.100.100.1, and the trace shows the traffic going through R3 (192.168.1.3).

```text
R2: Et0/1              1   140 3375       Y  Backup  192.168.1.3     192.168.1.1
1     interface   Ethernet0/0                line-protocol    Down  00:00:09
R3: Et0/0              1   150 3414       Y  Master  192.168.1.3     192.168.1.1
VPC5 -> R1 loopback:
ping 100.100.100.1 -c 3
84 bytes from 100.100.100.1 icmp_seq=1 ttl=254 time=6.147 ms
84 bytes from 100.100.100.1 icmp_seq=2 ttl=254 time=1.616 ms
84 bytes from 100.100.100.1 icmp_seq=3 ttl=254 time=2.215 ms
VPCS> trace 100.100.100.1 -m 3
trace to 100.100.100.1, 3 hops max, press Ctrl+C to stop
 1   192.168.1.3   1.283 ms  0.900 ms  0.835 ms
 2   *20.1.1.1   2.406 ms (ICMP type:3, code:3, Destination port unreachable)  *
```

### 3. Link restored: R2 is master again

```text
R2: Et0/1              1   160 3375       Y  Master  192.168.1.2     192.168.1.1
1     interface   Ethernet0/0                line-protocol    Up    00:00:16
R3: Et0/0              1   150 3414       Y  Backup  192.168.1.2     192.168.1.1
VPC5 -> R1 loopback:
ping 100.100.100.1 -c 3
84 bytes from 100.100.100.1 icmp_seq=1 ttl=254 time=1.959 ms
84 bytes from 100.100.100.1 icmp_seq=2 ttl=254 time=2.312 ms
84 bytes from 100.100.100.1 icmp_seq=3 ttl=254 time=1.820 ms
```

The complete output is in `failover_output.txt`.

## How to Run

1. `pip install netmiko paramiko`
2. Copy `settings.example.json` to `settings.json` and fill in your own EVE-NG and device logins. `settings.json` is in `.gitignore`, so it is never uploaded.
3. Run `python build_lab.py`, then `python failover_test.py`. `build_lab.py` copies an existing EVE-NG lab with the same topology, so change `SRC` to your own lab file.

## Key Takeaways

- VRRP alone only notices a dead router. Object tracking also covers a dead uplink.
- The decrement must bring the master below the backup: 160 - 20 = 140, and 140 < 150.
- Two DHCP servers can share one subnet when their ranges do not overlap.
- A script repeats the same failover test in the same way every time.

## Files

| File | Description |
|---|---|
| `build_lab.py` | Builds, starts and configures the lab |
| `failover_test.py` | The failover test |
| `failover_output.txt` | Real output of the test |
| `evelib.py`, `vpcs.py` | Helpers for the EVE-NG server, device consoles and PCs |
| `settings.example.json` | Template for the logins |
| `topology.png` | Network diagram |

*Lab completed on 13 December 2026. Uploaded to GitHub in December 2026.*

---

<div align="center">

**Maaz Khan** · CCNA-Certified Network & NOC Engineer

[Portfolio](https://maazkhan7.github.io) · [More automation labs](https://github.com/Maazkhan7/Network-Automation-Labs)

</div>

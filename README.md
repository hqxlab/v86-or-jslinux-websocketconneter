# v86-or-jslinux-websocketconneter

Reverse-bridge a browser-specific WebSocket Ethernet relay (e.g., relay.widgetry.org) into a usable virtual network interface (TAP) for physical machines or local environments.

---

Project Introduction

Typically, browser-based emulators like v86 or JSLinux rely on WebSocket relay services (Because the browser does not allow direct transmission of TCP packets ; such as websockproxy) to gain network access. These relays operate at the Data Link Layer (Layer 2) of the OSI model, directly encapsulating and forwarding raw Ethernet frames.

This project features a hand-crafted asynchronous client that leverages Linux TUN/TAP technology to successfully "camouflage" a remote WebSocket relay as a local physical network card. This allows local physical machines, QEMU virtual machines, or even browsers to access the real Internet directly through this WebSocket tunnel, bypassing the network restrictions of the browser sandbox.

---

Core Features

· Layer 2 Frame Tunneling: Perfectly parses and encapsulates raw Ethernet frames.
· Deadlock Prevention: Utilizes local_addr to bind to the physical network card, ensuring the script's own WebSocket traffic never falls into the tap0 black hole it created.
· Fully Automated Network Configuration: One-click setup for the TAP device, DHCP registration, and policy routing for a plug-and-play experience.

Note: Due to project characteristics, it only binds to IPv4; IPv6 will still use the local fe80:: link-local address.

---

Architecture & Principles

1. TAP Device (tap0): Created by pytun, it receives Ethernet frames from the local system.
2. WebSocket Client: Listens on tap0 and sends read frames to the remote relay via wss://.
3. Return Path Forwarding: Receives WebSocket messages from the relay, unpacks them into Ethernet frames, and injects them back into tap0.
4. Policy Routing: Forces traffic originating from the tap0 IP address to go through the WebSocket tunnel, without affecting the physical machine's other networks.

---

Installation & Dependencies

This project requires a Linux environment and root privileges. Ensure your system has python3, pip, and network management tools installed.

```bash
# Debian / Ubuntu systems
sudo apt update
sudo apt install python3 python3-pip iproute2 dhclient dnsutils tcpdump

# Install Python dependencies (Using uv is recommended)
pip3 install websockets scapy pytun 
```

---

Quick Start

The project consists of two core files:

1. start.py: Python asynchronous forwarding client.
2. start_tunnel.sh: Bash one-click configuration script.

Place both files in the same directory and ensure they have execution permissions:

```bash
chmod +x start_tunnel.sh
```

1. Modify Configuration

Open start_tunnel.sh and modify the configuration section at the top according to your actual setup:

```bash
PHYS_IFACE="eno1"               # Your physical network interface name (check with 'ip link')
PHYS_IP="192.168.2.144"         # Your physical network interface IP (check with 'ip addr')
WS_URL="wss://relay.widgetry.org/"
```

2. Start the Tunnel

```bash
sudo ./start_tunnel.sh
```

3. Test Connectivity

After the script is running, open a new terminal and test using the assigned TAP IP (the script will print it out, e.g., 10.5.x.x):

```bash
# Test HTTPS access to Google
curl -v --interface 10.5.x.x https://www.google.com
```

---

Notes & Troubleshooting Guide

During our exploration, we encountered and resolved the following pitfalls. Keep these in mind when using the project:

1. Network Deadlock: If you manually change the system's default route to tap0, the script's own WebSocket connection might break. start.py uses local_addr to bind to the physical NIC, ensuring the script's traffic always goes through the physical NIC.
2. Device Reclaimed by Kernel: If a TAP device is in NO-CARRIER and DOWN state, executing ip link set up might cause the kernel to destroy it. Ensure start.py is running and let pytun manage the device lifecycle.
3. MAC Address Registration: The relay service relies on macmap to route unicast return packets. After the script starts, it must complete a standard DHCP handshake via dhclient tap0 so the relay remembers your MAC address; otherwise, public internet return packets will be dropped.
4. DNS Issues: Modern browsers (like Chrome) enable DoH (DNS over HTTPS) by default. If web pages don't load but curl works, disable "Secure DNS" in your browser settings, or point /etc/resolv.conf to the relay gateway (10.5.0.1).

---

Disclaimer & Practical Considerations

· Educational Purpose Only: This project is intended solely for learning low-level network protocol principles (WebSocket, Ethernet frames, TUN/TAP, Policy Routing). Do not use it for any illegal network activities. <br>
· Permissions: Creating TAP devices, modifying routing tables, and **sending raw Ethernet frames require root privileges**. <br>
· Performance & Latency: Public relay nodes are located overseas, resulting in high latency (several hundred milliseconds) and possible rate-limiting. It is suitable only for technical verification or as a temporary backup channel, not as a daily primary network. Public relays (like relay.widgetry.org) may be unstable; it is recommended to host your own local websockproxy service for a better experience.

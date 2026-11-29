import asyncio
import socket
import logging
import random
import websockets
from pytun import TunTapDevice, IFF_TAP, IFF_NO_PI
from scapy.all import Ether, IP, UDP, BOOTP, DHCP, raw

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
logger = logging.getLogger(__name__)

TAP_NAME = "tap0"
WS_URL = "wss://relay.widgetry.org/"
MTU = 1500
PHYS_IP = "192.168.2.144"   # 你的物理网卡 IP（eno1）

DHCP_OFFER, DHCP_ACK, DHCP_NAK = 2, 5, 6
BROADCAST_MAC = "ff:ff:ff:ff:ff:ff"

async def dhcp_acquire(ws, tap_mac):
    """完整执行 DHCP Discover -> Offer -> Request -> ACK，让中继注册 MAC。"""
    chaddr = bytes.fromhex(tap_mac.replace(":", ""))
    xid = random.randint(0, 0xFFFFFFFF)

    # 1. Discover
    discover = (
        Ether(src=tap_mac, dst=BROADCAST_MAC)
        / IP(src="0.0.0.0", dst="255.255.255.255")
        / UDP(sport=68, dport=67)
        / BOOTP(chaddr=chaddr, xid=xid, flags=0x8000)
        / DHCP(options=[("message-type", "discover"), "end"])
    )
    logger.info("DHCP: Sending Discover...")
    await ws.send(raw(discover))

    offer = await wait_for_dhcp(ws, xid, chaddr, DHCP_OFFER)
    offered_ip = offer[BOOTP].yiaddr
    logger.info(f"DHCP: Offer received: {offered_ip}")

    # 2. Request
    server_id = offered_ip
    request = (
        Ether(src=tap_mac, dst=BROADCAST_MAC)
        / IP(src="0.0.0.0", dst="255.255.255.255")
        / UDP(sport=68, dport=67)
        / BOOTP(chaddr=chaddr, xid=xid, flags=0x8000)
        / DHCP(options=[("message-type", "request"),
                        ("requested_addr", offered_ip),
                        ("server_id", server_id), "end"])
    )
    logger.info("DHCP: Sending Request...")
    await ws.send(raw(request))

    ack = await wait_for_dhcp(ws, xid, chaddr, DHCP_ACK)
    logger.info(f"DHCP: ACK received. IP = {ack[BOOTP].yiaddr}")
    return str(ack[BOOTP].yiaddr)

async def wait_for_dhcp(ws, xid, chaddr, msg_type, timeout=10):
    """从 WebSocket 读帧，直到收到匹配的 DHCP 响应。

    放宽了匹配条件：只检查 message-type，不严格比对 xid 和 chaddr，
    以兼容某些 DHCP 服务器重新生成 xid 的行为。
    """
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while loop.time() < end:
        try:
            frame = await asyncio.wait_for(ws.recv(), timeout=end - loop.time())
        except asyncio.TimeoutError:
            break
        if not isinstance(frame, bytes):
            continue
        try:
            pkt = Ether(frame)
        except Exception:
            continue
        if pkt.haslayer(BOOTP) and pkt[BOOTP].op == 2:
            opts = {opt[0]: opt[1] for opt in pkt[DHCP].options
                    if isinstance(opt, tuple) and len(opt) >= 2}
            if opts.get("message-type") == msg_type:
                return pkt
    raise RuntimeError(f"DHCP response (type {msg_type}) not received")

async def main():
    # 1. 打开 TAP 设备
    tap = TunTapDevice(name=TAP_NAME, flags=(IFF_TAP | IFF_NO_PI))
    tap.mtu = MTU
    tap_mac = ":".join(f"{b:02x}" for b in tap.hwaddr)
    logger.info(f"tap0 MAC: {tap_mac}")

    loop = asyncio.get_running_loop()

    # 2. 用 local_addr 绑定物理网卡 IP
    logger.info(f"Connecting to {WS_URL} via {PHYS_IP} ...")
    async with websockets.connect(
        WS_URL,
        max_size=None,
        local_addr=(PHYS_IP, 0),
        ping_interval=30,
        ping_timeout=60,
    ) as ws:
        logger.info("Connected. Starting DHCP registration...")

        # 3. 主动完成 DHCP
        # ip = await dhcp_acquire(ws, tap_mac)
        # logger.info(f"DHCP registration done. Assigned IP: {ip}")
        logger.info("Starting bidirectional relay.")

        # 4. 双向转发
        async def tap_to_ws():
            count = 0
            while True:
                frame = await loop.run_in_executor(None, tap.read, MTU + 18)
                if frame:
                    count += 1
                    if count % 10 == 0:
                        logger.info(f"TAP -> WS: {count} frames, last {len(frame)} bytes")
                    await ws.send(frame)

        async def ws_to_tap():
            count = 0
            async for message in ws:
                if isinstance(message, bytes):
                    count += 1
                    if count % 10 == 0:
                        logger.info(f"WS -> TAP: {count} frames, last {len(message)} bytes")
                    tap.write(message)

        await asyncio.gather(tap_to_ws(), ws_to_tap())

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Stopped by user.")
import asyncio
import websockets
from pytun import TunTapDevice, IFF_TAP, IFF_NO_PI
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
logger = logging.getLogger(__name__)

TAP_NAME = "tap0"
WS_URL = "wss://relay.widgetry.org/"
MTU = 1500

async def main():
    # 1. 打开已配置好的 TAP 设备
    # 注意：IFF_NO_PI 表示不包含 4 字节的 packet information 头，保持纯以太网帧
    tap = TunTapDevice(name=TAP_NAME, flags=(IFF_TAP | IFF_NO_PI))
    tap.mtu = MTU
    # 不要在此处 tap.up() 或配 IP，我们假设你已经用 ip 命令配好了

    loop = asyncio.get_running_loop()

    # 2. 连接中继
    logger.info(f"Connecting to {WS_URL} ...")
    async with websockets.connect(WS_URL, max_size=None) as ws:
        logger.info("Connected. Starting bidirectional relay.")

        # 3. 从 TAP 读帧 -> 发往 WebSocket
        async def tap_to_ws():
            while True:
                # pytun 的 read 是阻塞的，放入 executor 避免阻塞事件循环
                frame = await loop.run_in_executor(None, tap.read, MTU + 18)
                if frame:
                    await ws.send(frame)

        # 4. 从 WebSocket 收帧 -> 写入 TAP
        async def ws_to_tap():
            async for message in ws:
                if isinstance(message, bytes):
                    tap.write(message)

        # 5. 并发运行，任一方向出错则整体退出
        await asyncio.gather(tap_to_ws(), ws_to_tap())

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Stopped by user.")
# v86-or-jslinux-websocketconneter

将浏览器专用的 WebSocket 以太网中继（如 relay.widgetry.org）反向桥接为物理机/本地环境可用的虚拟网卡（TAP）。

---

 项目简介

通常，像 v86 或 JSLinux 这样的基于浏览器的虚拟机要想内访问外界网络，需要借助 WebSocket 中继服务（因为浏览器不容许直接发送 tcp 包；如 websockproxy）来获取网络访问能力。这些中继服务工作在 OSI 模型的数据链路层（二层），直接封装和转发原始以太网帧。

本项目通过手搓一个异步客户端，利用 Linux TUN/TAP 技术，成功将远端的 WebSocket 中继“伪装”成了一块本地物理网卡。这使得本地物理机、QEMU 虚拟机甚至浏览器，能够直接通过这个 WebSocket 隧道访问真实互联网，打破了浏览器沙箱的网络限制。

---

 核心特性

· 二层帧透传：完美解析和封装原始以太网帧。
· 防死锁设计：利用 local_addr 绑定物理网卡，确保脚本自身的 WebSocket 流量永远不会掉进自己创建的 tap0 黑洞中。
· 全自动网络配置：一键拉起 TAP 设备、完成 DHCP 注册、配置策略路由，实现开箱即用。
> 这里由于项目特性会仅绑定 ipv4 ， ipv6仍然使用本地ip

---

 架构原理

1. TAP 设备 (tap0)：由 pytun 创建，接收本地系统发出的以太网帧。
2. WebSocket 客户端：监听 tap0，将读到的帧通过 wss:// 发送给远程中继。
3. 回程转发：接收中继返回的 WebSocket 消息，解包为以太网帧并注入 tap0。
4. 策略路由：将源地址为 tap0 IP 的流量强制导向 WebSocket 隧道，而不影响物理机的其他网络。

---

 安装依赖

本项目需要 Linux 环境，并具备 root 权限。请确保系统已安装 python3、pip 以及网络管理工具。

```bash
# Debian / Ubuntu 系统
sudo apt update
sudo apt install python3 python3-pip iproute2 dhclient dnsutils tcpdump

# 安装 Python 依赖
pip3 install websockets scapy pytun # 这里建议使用uv
```

---

 一键运行

项目包含两个核心文件：

1. start.py: Python 异步转发客户端。
2. start_tunnel.sh: Bash 一键配置脚本。

请将这两个文件放在同一目录下，并确保它们具有执行权限：

```bash
chmod +x start_tunnel.sh
```

1. 修改配置
打开 start_tunnel.sh，根据你的实际情况修改顶部的配置区：

```bash
PHYS_IFACE="eno1"               # 你的物理网卡名称 (使用 ip link 查看)
PHYS_IP="192.168.2.144"         # 你的物理网卡 IP (使用 ip addr 查看)
WS_URL="wss://relay.widgetry.org/"
```

2. 启动隧道：

```bash
sudo ./start_tunnel.sh
```

3. 测试连通性：

在脚本运行后，打开一个新的终端，使用分配到的 TAP IP（脚本会打印出来，如 10.5.x.x）进行测试：

```bash
# 测试 HTTPS 访问百度
curl -v --interface 10.5.x.x https://www.baidu.com
```

---

 注意事项与排坑指南

在探索过程中，我们踩平了以下坑，你在使用时需要注意：

1. 网络死锁（Deadlock）：如果你手动将系统默认路由切到 tap0，脚本自身的 WebSocket 连接可能会断开。start.py 中已强制使用 local_addr 绑定物理网卡，确保脚本流量走物理网卡。
2. 设备被内核回收：TAP 设备如果处于 NO-CARRIER 且 DOWN 状态，执行 ip link set up 可能会被内核销毁。请确保 start.py 正在运行，由 pytun 来管理设备生命周期。
3. MAC 地址注册：中继服务依赖 macmap 来路由单播回包。脚本启动后，必须通过 dhclient tap0 完成一次标准的 DHCP 握手，让中继记住你的 MAC 地址，否则公网回包会被丢弃。
4. DNS 问题：现代浏览器（如 Chrome）默认开启了 DoH（DNS over HTTPS）。如果网页打不开但 curl 正常，请在浏览器设置中关闭“安全 DNS”功能，或在系统中将 /etc/resolv.conf 指向中继网关 10.5.0.1。

---

 免责声明

本项目仅供学习网络协议底层原理（WebSocket、以太网帧、TUN/TAP、路由策略）使用。**请勿用于任何违反当地法律法规的网络活动**。公共中继服务（如 relay.widgetry.org）可能不稳定，建议自行搭建本地 websockproxy 服务以获得更好的体验。<br>
权限要求：创建 TAP 设备、修改路由表和发送原始以太网帧均**需要 root 权限**。
性能与延迟：公共中继服务节点在海外，延迟较高（几百毫秒），且可能存在限流，仅适合作为技术验证或临时备用通道，不适合作为日常主力网络。公共中继服务（如 relay.widgetry.org）可能不稳定，建议自行搭建本地 websockproxy 服务以获得更好的体验。
#!/bin/bash

# ==========================================
# WSS 以太网中继转本地网卡 一键启动脚本
# 需要 root 权限运行 (sudo ./start_tunnel.sh)
# ==========================================

set -e

# --- 配置区 ---
PHYS_IFACE="eno1"               # 物理网卡名称
PHYS_IP="192.168.2.144"         # 物理网卡 IP
WS_URL="wss://relay.widgetry.org/"
TAP_DEV="tap0"
TABLE_NAME="tap0table"
TABLE_ID=100

echo "=== 1. 清理旧环境 ==="
pkill -f start.py 2>/dev/null || true
ip link delete $TAP_DEV 2>/dev/null || true
ip rule del lookup $TABLE_NAME 2>/dev/null || true
ip route flush table $TABLE_NAME 2>/dev/null || true
# 删除 /etc/iproute2/rt_tables 中的旧记录
sed -i "/^$TABLE_ID $TABLE_NAME$/d" /etc/iproute2/rt_tables 2>/dev/null || true

echo "=== 2. 获取中继 IP 和物理网关 ==="
RELAY_IP=$(dig +short relay.widgetry.org | head -1)
PHYS_GW=$(ip route | awk '/default/ && /'"$PHYS_IFACE"'/ {print $3; exit}')
echo "中继 IP: $RELAY_IP | 物理网关: $PHYS_GW"

echo "=== 3. 配置基础网络结构 ==="
# 注册策略路由表
echo "$TABLE_ID $TABLE_NAME" >> /etc/iproute2/rt_tables

# 确保物理网卡到中继的逃生路由永远存在（防止死锁）
ip route add $RELAY_IP/32 via $PHYS_GW dev $PHYS_IFACE 2>/dev/null || true

# 创建 TAP 设备并激活
ip tuntap add dev $TAP_DEV mode tap
ip link set $TAP_DEV up

echo "=== 4. 启动 WebSocket 客户端 ==="
# 在后台运行 Python 脚本，并将日志重定向到文件
python3 start.py > tunnel.log 2>&1 &
CLIENT_PID=$!
echo "客户端已启动 (PID: $CLIENT_PID)，等待 DHCP 获取 IP..."

# 轮询等待 TAP 设备被客户端完全初始化
sleep 3
if ! ip link show $TAP_DEV | grep -q "UP"; then
    echo "错误: TAP 设备未能正确启动，请查看 tunnel.log"
    exit 1
fi

echo "=== 5. 通过 DHCP 获取 IP 并注册 MAC ==="
dhclient -v $TAP_DEV > /dev/null 2>&1 || true
# 提取 DHCP 分配的 IP
TAP_IP=$(ip -4 addr show $TAP_DEV | grep -oP '(?<=inet\s)\d+(\.\d+){3}' | head -1)

if [ -z "$TAP_IP" ]; then
    echo "错误: 无法获取 TAP IP 地址，DHCP 失败。"
    kill $CLIENT_PID 2>/dev/null
    exit 1
fi
echo "获取到 TAP IP: $TAP_IP"

echo "=== 6. 配置策略路由 ==="
# 在专用表中添加默认路由
ip route add default via 10.5.0.1 dev $TAP_DEV table $TABLE_NAME
# 添加规则：源地址为 TAP_IP 的流量走专用表
ip rule add from $TAP_IP lookup $TABLE_NAME priority 100

echo "=== 7. 连通性测试 ==="
# 强制加上中继的默认路由（可选，为了 Chrome 全局测试）
echo "正在将系统默认路由切至 $TAP_DEV..."
ip route replace default via 10.5.0.1 dev $TAP_DEV

echo "=========================================="
echo "   环境已就绪！"
echo "现在可以直接打开 Chrome 或 Firefox 访问网络了。"
echo "如果不需要了，请按 Ctrl+C 停止脚本，并手动恢复默认路由："
echo "sudo ip route replace default via $PHYS_GW dev $PHYS_IFACE"
echo "=========================================="

# 捕获退出信号，清理环境
trap 'echo -e "\n正在清理..."; kill $CLIENT_PID 2>/dev/null; ip route replace default via '"$PHYS_GW"' dev '"$PHYS_IFACE"'; dhclient -r '"$TAP_DEV"' 2>/dev/null; echo "恢复完成。"' SIGINT SIGTERM

# 保持脚本运行并追踪日志
tail -f tunnel.log

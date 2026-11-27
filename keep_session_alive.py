"""Gateway 会话保活 - 每5分钟检查一次"""
from hermes_tools import terminal

# 检查 Gateway 是否在运行
r = terminal("hermes gateway status 2>&1", timeout=10)
if "process running" not in r["output"]:
    print("⚠️ Gateway 不在运行，尝试恢复...")
    terminal("hermes gateway run", background=True, timeout=10)
    print("✅ Gateway 已重新启动")

# 检查是否有多个活跃会话（飞书相关）
r = terminal('hermes sessions list 2>&1 | grep -c "just now"', timeout=10)
try:
    n_active = int(r["output"].strip())
    if n_active > 1:
        print(f"⚠️ 有 {n_active} 个活跃会话 - 可能存在分裂")
        # 获取最新会话 ID
        r2 = terminal("hermes sessions list 2>&1 | head -2 | tail -1 | awk '{print $NF}'", timeout=10)
        latest = r2["output"].strip()
        print(f"最新会话: {latest}")
        # 这里可以尝试 resume
except:
    print("会话检查跳过")

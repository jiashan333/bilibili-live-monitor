"""
远程访问启动器
用法: python remote_access.py
- 启动状态页面 (端口 8888)
- 通过SSH隧道暴露到公网
- 显示公网访问地址
"""
import subprocess, threading, time, socket, os, signal, sys
from pathlib import Path

BASE = Path(__file__).parent
os.chdir(BASE)

def get_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('8.8.8.8', 80))
        return s.getsockname()[0]
    except:
        return '未知'
    finally:
        s.close()

def start_status_server():
    """启动状态页面"""
    return subprocess.Popen(
        [sys.executable, 'status_server.py'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )

def start_ssh_tunnel():
    """通过SSH隧道暴露到公网"""
    services = [
        # try localhost.run first
        ['ssh', '-o', 'StrictHostKeyChecking=no', '-o', 'ServerAliveInterval=30',
         '-R', '80:localhost:8888', 'nokey@localhost.run'],
    ]
    for cmd in services:
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1
            )
            return proc
        except FileNotFoundError:
            continue
    return None

def main():
    print('=' * 60)
    print('B站工具 - 远程访问启动器')
    print('=' * 60)

    # 启动状态页面
    print('\n[1/2] 启动状态页面...')
    status_proc = start_status_server()
    time.sleep(2)
    print(f'  本地地址: http://localhost:8888')
    print(f'  局域网地址: http://{get_ip()}:8888')

    # 启动SSH隧道
    print('\n[2/2] 创建公网隧道...')
    print('  正在连接 localhost.run ...')
    tunnel_proc = start_ssh_tunnel()

    if tunnel_proc:
        # 读取输出获取公网URL
        start_time = time.time()
        url_found = None
        while time.time() - start_time < 15:
            line = tunnel_proc.stdout.readline()
            if line:
                print(f'  {line.strip()}')
                if 'https://' in line and '.localhost.run' in line:
                    url_found = line.strip()
                    break
            time.sleep(0.1)

        if url_found:
            print(f'\n{"="*60}')
            print(f'✅ 公网访问地址: {url_found}')
            print(f'{"="*60}')
            print(f'手机在任何网络打开此地址即可查看进度')
            print(f'按 Ctrl+C 停止所有服务')
        else:
            print('\n⚠️  未获取到公网地址')
            print(f'请手动检查以上输出中的 https://xxx.localhost.run 地址')
    else:
        print('\n⚠️  未找到SSH客户端，无法创建公网隧道')
        print('请手动安装SSH或使用其他远程方案')

    # 等待
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print('\n正在停止服务...')
        status_proc.terminate()
        if tunnel_proc:
            tunnel_proc.terminate()
        print('已停止')

if __name__ == '__main__':
    main()

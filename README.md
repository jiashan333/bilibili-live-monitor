# bilibili-live-monitor

B 站 UP 主直播监控与直播内容结构化工具：自动发现目标 UP 主的开播动态，进入直播间采集音频流，本地 ASR 实时转写成文字，经 LLM 同音错字纠错后，通过飞书 / Telegram / 邮件多渠道推送转写结果，并支持远程指令控制。

## 功能特性

- **动态监控**：轮询 B 站动态/空间接口，发现目标 UP 主开播后自动触发录制与转写流程
- **直播采集**：获取直播间推流地址，采集音频（m4a / pcm），支持最长时长限制与自动停止
- **本地 ASR 转写**：接入阿里云智能语音交互（SenseVoice / 实时语音识别），支持中英混合
- **LLM 纠错**：调用 DeepSeek / GPT 类模型修正语音转写中的同音错字（舰长、提督等直播场景词）
- **多渠道通知**：飞书群机器人（Webhook / WebSocket 长连接两种模式）、Telegram Bot（支持语音/文字远程指令）、邮件双向桥梁
- **远程控制**：通过飞书或 Telegram 发送指令，远程执行录制、转写、状态查询等任务
- **服务化部署**：Windows 服务安装脚本（PowerShell），含进程看门狗与保活

## 架构流程

```
动态监控(dyn_transcribe/live_monitor) → 开播检测 → 音频采集
      → 本地 ASR(SenseVoice/阿里云) → LLM 同音错字纠错(deepseek_corrector)
      → 质量过滤(quality_filter) → 转写合并(merge_transcript)
      → 多渠道推送(飞书/Telegram/邮件) → 数据落库(SQLite)
```

## 项目结构

```
├── dyn_transcribe.py      # UP 主动态监控入口
├── live_monitor.py        # 直播间监控与采集主逻辑
├── batch_transcribe.py    # 批量转写已录制音频
├── merge_transcript.py    # 分段转写结果合并
├── vad_processor.py       # VAD 语音活动检测预处理
├── quality_filter.py      # 转写文本质量过滤
├── manage.py              # 任务管理
├── watchdog.py            # 进程看门狗
├── status_server.py       # 运行状态查询服务
├── src/
│   ├── main.py
│   ├── monitor/           # 动态/直播间监控、UP 主管理
│   ├── asr/               # ASR 服务封装（SenseVoice）
│   ├── correct/           # LLM 同音错字纠错（DeepSeek/GPT）
│   ├── transcribe/        # 视频转写
│   └── storage/           # SQLite 存储、文件管理
├── feishu_bot.py          # 飞书群消息推送
├── feishu_ws.py           # 飞书 WebSocket 长连接
├── telegram_bot.py        # Telegram 远程控制 Bot
├── email_bridge.py        # 邮件 + 飞书双向桥梁
└── config.example.yaml    # 配置模板（复制为 config/config.yaml 并填入凭据）
```

## 快速开始

```bash
pip install -r requirements.txt
# 复制配置模板并填入你的 B 站 Cookie、阿里云 ASR Key、飞书/Telegram 凭据
cp config.example.yaml config/config.yaml
python dyn_transcribe.py    # 启动动态监控
python telegram_bot.py      # 启动 Telegram 远程控制（可选）
```

## 安全说明

仓库中所有凭据均已替换为占位符，`config/`、`cookie.txt`、数据与日志目录已加入 `.gitignore`。使用前在 `config/config.yaml` 与各机器人脚本中填入自己的凭据。

## 工具

项目由 AI 辅助编码工具（TRAE / Claude Code）协作开发，本人负责需求设计、架构拆分、调试与部署。

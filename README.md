# 本地语音工作站

Windows 上的 Voicebox + Qwen3-TTS 本地桥接。通过 Python CLI、Codex stdio MCP 或环回 HTTP 调用，按需启动 CPU 后端并输出 WAV。原始工程部署于 2026 年 11 月，仓库提供可移植的桥接源码、版本锁和模型清单。

## 功能

- 0.6B 固定音色和参考音频克隆。
- 1.7B 预设语气控制和文字设计音色。
- 多角色对白合并、可选语速，以及单模型驻留和定时卸载。
- MCP 提供 list_voices、synthesize、clone_voice、design_voice 和 dialogue。

克隆模型没有原生指令情绪控制。只使用获得许可的录音，并在本机管理音色和输出。模型权重、个人配置和任何录音由使用者自行管理。

## 安装与运行

需要 Windows、Python 3.12、Git；FFmpeg 用于变速。安装过程会下载多 GiB 模型文件。进入仓库根目录，用 PowerShell 执行：

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements-windows-cpu.txt
    git clone https://github.com/jamiepine/voicebox.git voicebox-source
    git -C voicebox-source checkout 8af7efe62fab8d33e2a5dfbedabaa45f68a5184f
    git -C voicebox-source apply --check ../patches/voicebox-cpu.patch
    git -C voicebox-source apply ../patches/voicebox-cpu.patch
    .\.venv\Scripts\python.exe scripts/download_models.py
    .\.venv\Scripts\python.exe scripts/voice.py seed-presets
    .\.venv\Scripts\python.exe scripts/voice.py speak --voice 温柔女声 --text "你好，这是本机生成的语音。"

默认模型下载器校验两个 0.6B 官方快照。若要用情绪与文字造声，可在下载命令后分别添加 Qwen3-TTS-12Hz-1.7B-CustomVoice 和 Qwen3-TTS-12Hz-1.7B-VoiceDesign。

CLI 支持 voices、start、stop、speak、clone、design 和 dialogue。运行 voice.py --help 查看参数，examples/dialogue.json 演示两角色输入。MCP 配置参见 [示例](examples/codex-mcp.toml)，请用当前安装的绝对路径替换占位。

### 运行边界

HTTP 仅监听 127.0.0.1:17493，兼容音频基址为 http://127.0.0.1:17493/v1。环回服务不提供对外认证，请让端口留在本机。需要另设端口时使用 LOCAL_VOICE_PORT。LOCAL_VOICE_UPSTREAM、LOCAL_VOICE_MODELS、LOCAL_VOICE_PYTHON 和 LOCAL_VOICE_FFMPEG 可指定其他本机位置。

原部署已经做过预设、克隆、文字造声、情绪、两角色对白和 REST/MCP 路径实测。优先按本机负载测量延迟，冷启动和 1.7B CPU 生成需要较长时间，实时通话与真人音色相似度需要另行验证。

本次发布包的实际验证见 [验证记录](docs/validation.md)。

## 许可

桥接源码采用 [MIT](LICENSE)。[Voicebox](https://github.com/jamiepine/voicebox) 按其原 MIT 许可分发，固定版本的 CPU 补丁附带[原许可](patches/VOICEBOX-LICENSE)。[Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) 代码与所列官方权重依据上游许可证获取。

## 使用与边界 · 离线检查

`python scripts/readiness.py`。先补 Python、FFmpeg 和后端入口，再查看目标模型 missing 与 wrong_size。逐版本检查文件大小，不下载、不读取音频、不加载模型，不保证哈希或推理可用。

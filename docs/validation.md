# 发布核验

2026-11-25，Windows / Python 3.12，使用固定 Voicebox 源码、CPU 补丁和已校验的官方权重。隔离的测试实例创建了 9 个内置音色，stdio MCP 枚举并核对 5 个工具，实际调用 list_voices。CLI 使用 Serena 生成 2.64 秒、24 kHz、单声道的 WAV，并核对文件头和采样帧数。

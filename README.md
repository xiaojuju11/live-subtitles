# Live Subtitles（静默实时字幕与双 Markdown 课堂笔记）

面向 Windows 轻薄本（无需独立显卡、无需安装虚拟声卡驱动）的桌面悬浮字幕与自动笔记工具。

打开任意网课、直播、会议或本地视频软件，**无需外放声音、无需佩戴耳机**，即可在屏幕下方实时滚动查看中英文双语字幕，并自动生成：
1. **原始逐字稿（`*_raw.md`）**：带 `[HH:MM:SS]` 时间戳，每识别完一句立即刷盘，断电/闪退不丢记录。
2. **结构化总结（`*_summary.md`）**：课后一键调用兼容 OpenAI 格式的大模型 API（如 DeepSeek、通义千问等），自动整理核心大纲、重点概念、时间线索引与待复习项（长视频自动分段汇总）。

---

## 核心特性

- **免驱动单应用静音抓音**：基于 Windows 原生 `Process Loopback`（`proc-tap`）+ `pycaw` 会话控制，点选目标软件后可**仅让该软件静音**，不影响电脑其他声音，后台依然获取清晰音频流（同时提供全局扬声器内录兜底模式）。
- **纯 CPU 零成本实时识别**：内置 `sherpa-onnx` 流式中英双语 `Paraformer (int8)` + `Silero VAD` 静音门控 + `CT-Transformer` 标点恢复，无独显轻薄本即可流畅运行，识别全程离线免费。
- **半透明置顶悬浮字幕条**：`PySide6` 无边框圆角悬浮窗，支持拖动、缩放、调字号与透明度，内置实时音量跳动条（静音状态下也能直观确认音频已捕获）。

---

## 快速开始

### 1. 环境准备（使用 `uv` + Python 3.12）

```powershell
cd D:\live-subtitles
uv venv --python 3.12
uv pip install -e ".[dev]"
```

### 2. 启动程序

双击项目根目录下的 **`run.bat`**（无黑框后台启动），或在终端运行：

```powershell
$env:PYTHONPATH="src"
.\.venv\Scripts\python.exe -m live_subtitles
```

### 3. 使用步骤

1. **打开视频并播放**：先在视频软件/浏览器/会议客户端里正常播放视频（**注意：不要点击视频播放器自带的静音按钮**，交给本软件的「静音目标」按钮即可）。
2. **下载本地识别模型（仅首次）**：首次点击「开始识别」或进入「设置」点击「一键下载/补全模型」（约 230MB，下载到 `models/` 后永久离线可用）。
3. **选择目标软件并开始**：在悬浮窗左上角下拉框选择带 `[正在播放]` 标记的应用，点击 **「开始识别」**（默认自动将该应用静音，只看实时字幕）。
4. **下课归档总结**：点击 **「结束并总结」**，自动恢复应用音量，关闭并保存 `notes/YYYY-MM-DD/HHMMSS_标题_raw.md`，若已在「设置」填写 API Key 则同步生成对应的 `*_summary.md`。

---

## 大模型总结配置示例（可选）

在悬浮窗点击 **「设置」** 即可填入任意 OpenAI 兼容接口（1 小时网课总结成本通常仅约 0.01~0.05 元）：

| 服务商 | Base URL | 常用模型名 |
| :--- | :--- | :--- |
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` |
| 阿里云百炼（通义千问） | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` / `qwen-flash` |
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |

即使不填 API Key，实时字幕和 `*_raw.md` 原始记录也完全免费离线可用，日后可随时在「设置」中选择历史 `*_raw.md` 补生成总结。

---

## 运行测试

```powershell
.\.venv\Scripts\pytest -v
```

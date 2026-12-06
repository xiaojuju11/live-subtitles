<h1 align="center">Live Subtitles</h1>

<p align="center">
  <img src="https://img.shields.io/badge/release-v0.2.0-f59e0b?style=flat-square" alt="Release" />
  <a href="https://github.com/xiaojuju11/live-subtitles/actions/workflows/ci.yml"><img src="https://github.com/xiaojuju11/live-subtitles/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2563eb?style=flat-square" alt="License" /></a>
  <a href="https://github.com/xiaojuju11/live-subtitles/stargazers"><img src="https://img.shields.io/github/stars/xiaojuju11/live-subtitles?style=flat-square&color=0ea5e9" alt="Stars" /></a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078d4?style=flat-square" alt="Windows" />
  <img src="https://img.shields.io/badge/python-3.12-3776ab?style=flat-square" alt="Python 3.12" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/显卡要求-0%20独显%20(纯%20CPU)-16a34a?style=flat-square" alt="CPU Only" />
  <img src="https://img.shields.io/badge/抓音隔离-免虚拟声卡进程内录-8b5cf6?style=flat-square" alt="Process Loopback" />
  <img src="https://img.shields.io/badge/离线模型-~227MB%20国内极速镜像-d97706?style=flat-square" alt="Offline Model" />
  <img src="https://img.shields.io/badge/鼠标穿透-无闪烁纯净字幕-0d9488?style=flat-square" alt="Click Through" />
  <img src="https://img.shields.io/badge/笔记归档-干净截图%20%2B%20双%20Markdown-ea580c?style=flat-square" alt="Dual Markdown" />
</p>

<p align="center">
  <strong>简体中文</strong> |
  <a href="docs/i18n/README.en.md">English</a> |
  <a href="docs/i18n/README.ja.md">日本語</a> |
  <a href="docs/i18n/README.ko.md">한국어</a> |
  <a href="docs/i18n/README.es.md">Español</a>
</p>

<p align="center">
  不用外放、不用戴耳机 —— 单应用静音抓音、实时悬浮字幕、一键干净截课件与双 Markdown 自动课堂笔记。
</p>

<p align="center">
  <img src="docs/assets/hero-cards-zh.svg" width="96%" alt="Live Subtitles 核心指标概览" />
</p>

---

## 为什么做这个工具？

在图书馆、宿舍、办公室或深夜看网课、听会议直播时，常常不想一直戴着耳机耳朵疼，又不能开外放吵到别人。

**Live Subtitles** 直接利用 Windows 原生底层 `Process Loopback` 在混音器上游截获指定软件（如会议客户端、浏览器、B站、本地播放器等）的音频流，并支持**仅让该视频软件静音**：
- 你的耳朵里**完全没有声音**（但系统其他提示音/音乐完全不受影响）；
- 屏幕底部悬浮条**逐字实时跳出中英双语字幕**（纯 CPU 本地离线识别，完全免费）；
- 按 `Alt+P` **瞬间自动隐藏字幕条 5ms 截取干净 PPT 画面**并嵌入带时间轴的 `*_raw.md`；
- 下课点一下 **「结束并总结」**，自动输出一份结构化重点讲义 `*_summary.md`。

---

## 与常见方案对比

| 维度 | **Live Subtitles (本项目)** | Windows 11 实时字幕 | 在线会议纪要（通义/飞书等） | 浏览器字幕插件 |
| :--- | :---: | :---: | :---: | :---: |
| **单软件真静音仍能出字幕** | **支持（免虚拟声卡）** | 静音往往无字幕或全局混录 | 需上传音频文件或入会机器人 | 仅限浏览器网页 |
| **通吃任意桌面客户端/本地视频** | **支持** | 支持 | 不支持直接实时抓任意桌面端 | 不支持 |
| **硬件要求与识别费用** | **无独显轻薄本 CPU · 0 元** | 本地免费 | 按时长计费或额度限制 | 多依赖付费 API |
| **一键零遮挡截课件嵌笔记** | **支持 (`Alt+P`)** | 不支持 | 不支持本地任意窗口 | 不支持 |
| **鼠标点击穿透纯净模式** | **支持 (`Alt+L`)** | 不支持完全穿透 | 无桌面置顶字幕条 | 限制在网页内 |
| **双文件本地归档 (`raw` + `summary`)** | **原生 Markdown 双文件** | 无法导出笔记 | 锁在平台网页端 | 功能单一 |

---

## 全局盲操快捷键

无论视频是否全屏、焦点在哪个窗口，均可随时盲按（也可通过右下角系统托盘右键操作）：

| 快捷键 | 功能说明 |
| :--- | :--- |
| **`Alt + L`** | **锁定 / 解锁鼠标穿透**：自动收起顶部按钮栏进入纯净电影字幕模式，鼠标点击直接穿透到背后的课件/播放器 |
| **`Alt + P`** | **干净截屏嵌笔记**：瞬间隐藏悬浮窗抓取目标软件课件画面，存入 `assets/` 并写入当前时间戳下的 `*_raw.md` |
| **`Alt + M`** | **静音 / 恢复目标软件**：仅静音选中的视频程序（退出程序时自动安全恢复原音量状态） |
| **`Alt + H`** | **隐藏 / 显示悬浮字幕窗** |

---

## 快速开始

### 方式一：下载免安装绿色版（普通用户推荐）

前往 [GitHub Releases](https://github.com/xiaojuju11/live-subtitles/releases) 下载最新 `LiveSubtitles-Windows-x64.zip`，解压后双击 `LiveSubtitles.exe` 即可运行（要求 Windows 10 Build 20348+ 或 Windows 11）。

### 方式二：源码运行（开发者）

```powershell
git clone https://github.com/xiaojuju11/live-subtitles.git
cd live-subtitles
uv venv --python 3.12
uv pip install -e ".[dev]"

# 双击 run.bat 无黑框启动，或命令行启动：
.\.venv\Scripts\python.exe -m live_subtitles
```

### 三步上手

1. **先播放视频**：打开任意网课/会议/播放器正常播放（**不要点播放器自带的静音按钮**，交给本工具静音即可）。
2. **首次一键下模型**：点「开始识别」，自动通过国内极速镜像拉取精简 `int8` 模型（约 227MB，带断点续传，下完永久离线可用）。
3. **静音看字幕 & 课后出总结**：左上角选中带 `[正在播放]` 标记的应用点「开始识别」；课中随时按 `Alt+P` 截重点图，下课点「结束并总结」即可在 `notes/YYYY-MM-DD/` 下拿到图文并茂的 `*_raw.md` 和 `*_summary.md`。

---

## 课后总结大模型配置（可选，1 小时课仅约 ¥0.02）

点击悬浮窗 **「设置」** 即可填入任意兼容 OpenAI 接口的服务商（不填 API Key 也可永久免费使用离线实时字幕和 `*_raw.md` 记录，日后随时可补生成总结）：

| 服务商 | Base URL | 推荐模型 |
| :--- | :--- | :--- |
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` |
| 阿里云百炼（通义千问） | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` / `qwen-flash` |
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |

---

## 系统架构

```text
[任意发声桌面软件] ──► Windows Process Loopback (proc-tap) + pycaw 单进程独立静音
                            │
                            ▼  48kHz 双声道 → 16kHz 单声道重采样 + 实时电平条
                     Silero VAD 静音门控 ──► sherpa-onnx 流式双语 Paraformer (int8)
                                                    │
                    ┌───────────────────────────────┴───────────────────────────────┐
                    ▼                                                               ▼
        [PySide6 置顶悬浮字幕窗]                                         [双 Markdown 课堂笔记]
  · 暗夜 / 黑金 / 浅色三套主题                                      · 实时防丢刷盘 *_raw.md
  · Alt+L 无闪烁鼠标穿透纯净模式 + 系统托盘                        · Alt+P 零遮挡抓课件图自动嵌入
  · 逐词实时跳字 + CT-Transformer 自动标点                         · 长课自动分段提炼 *_summary.md
```

---

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。如果这个工具帮到了你的网课或会议，欢迎点一颗 **Star ⭐** 支持！

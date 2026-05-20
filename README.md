# 豆包实时双语字幕提取工具

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python)
![Platform](https://img.shields.io/badge/Platform-Windows-green?logo=windows)
![Version](https://img.shields.io/badge/Version-v3.1-orange)

从豆包桌面版 App 屏幕区域捕获实时双语字幕。零 GUI、纯控制台、Windows 内置 OCR + OpenCV CLAHE 图像增强 + 模糊去重。

## ✨ 特性

- **零 GUI** — 纯控制台运行，资源占用极低
- **CLAHE 图像增强** — 自适应直方图均衡化，对半透明/低对比度字幕效果显著
- **鼠标坐标点选区域** — F9 两次按键即可选定字幕屏幕区域
- **智能去重** — 基于 SequenceMatcher 相似度 + 子串包含检测，避免重复采集
- **实时剪贴板** — 最新一条字幕自动复制，方便粘贴到笔记工具
- **DPI 感知** — 支持多显示器不同缩放比例

## 📋 适用场景

| 场景 | 说明 |
|------|------|
| 豆包桌面版双语字幕采集 | 播放英文视频时自动采集屏幕双语字幕 |
| 在线课程/直播字幕提取 | 任何在固定屏幕区域显示字幕的场景 |
| 视频会议字幕记录 | Teams/Zoom 等实时字幕捕获 |
| 字幕文本笔记化 | 实时获取字幕文本用于笔记、翻译、学习 |

## 🔧 依赖

- Windows 10+
- Python 3.10+
- [豆包桌面版](https://www.doubao.com/) 正在播放带字幕的视频

```bash
pip install mss opencv-python numpy keyboard pyperclip winsdk
```

## 🚀 快速开始

### 方式一：直接运行

```bash
python doubao_subtitle_capture_v3.py
```

### 方式二：批处理启动

双击 `doubao字幕提取_v3.bat`

## ⌨️ 操作说明

| 热键 | 功能 |
|------|------|
| `F9` | 点选字幕区域（移到左上角按 F9 → 移到右下角按 F9） |
| `F10` | 单次测试 OCR 效果 |
| `F8` | 开始 / 停止自动捕获 |
| `Esc` | 退出程序 |

### 典型工作流

```
1. 启动豆包桌面版，播放带字幕的视频
2. 运行脚本
3. 按 F9 选定字幕区域（左上角 → 右下角各按一次）
4. 按 F10 单次测试，确认 OCR 识别效果
5. 按 F8 开始自动捕获
6. 采集完成后按 F8 停止，按 Esc 退出
```

## 📁 输出

字幕文本保存在脚本同目录：

- 文件名格式：`doubao_subtitle_YYYYMMDD_HHMMSS.txt`
- 同时最新一条字幕自动复制到剪贴板

输出示例：

```
豆包实时双语字幕
开始: 2026-05-20 14:30:00
区域: {"left": 100, "top": 500, "width": 800, "height": 250}
=======================================================

[14:30:05]
So the question becomes, how do we
所以问题变成了，我们如何

[14:30:08]
make this work in practice?
在实践中让它发挥作用？
```

## ⚙️ 配置

编辑 `config.json`：

```json
{
  "region": {
    "left": 100,
    "top": 500,
    "width": 800,
    "height": 250
  },
  "interval_ms": 500,
  "similarity_threshold": 0.82
}
```

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `region` | 截图区域坐标（F9 自动写入） | `{left:100, top:500, width:800, height:250}` |
| `interval_ms` | 截图间隔（毫秒） | `500` |
| `similarity_threshold` | 去重相似度阈值，越大越宽松 | `0.82` |

## 🧠 技术原理

```
每 500ms 截取字幕区域
        ↓
CLAHE 自适应直方图均衡化（增强低对比度字幕）
        ↓
Windows 内置 OCR 引擎识别（WinRT OcrEngine）
        ↓
文本后处理（CJK 空格去除 + 清洗）
        ↓
模糊去重（SequenceMatcher 相似度 ≥ 0.82 视为重复）
        ↓
写入 txt + 复制到剪贴板
```

## 💡 使用技巧

1. **区域选择要精确** — 用 F10 单次测试确认区域覆盖字幕但不包含太多无关 UI
2. **CLAHE 对半透明字幕有帮助** — 默认开启，若 OCR 效果不佳检查 OpenCV 是否安装
3. **去重阈值可调** — 降低 `similarity_threshold` 可捕获更多细微变化的字幕
4. **多显示器不同缩放比例** — v3.1 已声明 DPI 感知，坐标自动适配
5. **窗口移动后需重选区域** — 豆包窗口移动或缩放后按 F9 重新选定

## ⚠️ 已知局限

- OCR 无法完美区分字幕文字和豆包 UI 固定文字（"显示原文""收起字幕"等）
- 专有名词、数字年份的 OCR 精度较差
- 豆包窗口移动/缩放后需重新选区域
- 仅支持 Windows 平台（依赖 WinRT OCR 引擎）

## 📜 版本历程

| 版本 | 核心改进 |
|------|---------|
| v1.0 | 初始版本，固定区域 + 基础 OCR |
| v2.1 | 加入 CLAHE 图像增强 + 模糊去重 |
| v3.1 | 鼠标坐标点选区域 + DPI 感知 + 线程安全热键 |

## 📄 License

MIT

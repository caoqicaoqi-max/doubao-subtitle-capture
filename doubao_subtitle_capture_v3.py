"""
豆包实时双语字幕提取工具 v3.1
============================================================
零 GUI、纯控制台、图像预处理增强 OCR、鼠标坐标点选区域。

用法:
  F9  = 点选/重选字幕区域（移到左上角按 F9 → 移到右下角按 F9）
  F8  = 开始/停止自动截图 + OCR
  F10 = 手动单次截图 + OCR（立即测试当前区域效果）
  Esc = 退出

原理:
  每秒截取 2 次字幕区域 → CLAHE 对比度增强 → Windows OCR
  → 模糊去重 → 写入 txt + 复制到剪贴板

输出: doubao_subtitle_<时间戳>.txt（与脚本同目录）
"""

import asyncio
import ctypes
import json

# 声明 DPI 感知 — 修复多显示器缩放坐标不一致问题
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PER_MONITOR_AWARE_V2
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass
import re
import threading
import time
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

import cv2
import keyboard
import mss
import numpy as np
import pyperclip

from winsdk.windows.media.ocr import OcrEngine
from winsdk.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat
from winsdk.windows.globalization import Language
from winsdk.windows.storage.streams import DataWriter

# ====================== 路径 ======================
SCRIPT_DIR = Path(__file__).parent
CONFIG_FILE = SCRIPT_DIR / "config.json"

DEFAULT_CONFIG = {
    "region": {"left": 100, "top": 500, "width": 800, "height": 250},
    "interval_ms": 500,
    "similarity_threshold": 0.82,
}


def load_config():
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return {**DEFAULT_CONFIG, **json.load(f)}
    return DEFAULT_CONFIG.copy()


def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


# ====================== 鼠标 ======================
class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def get_mouse_pos():
    pt = POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


# ====================== 图像预处理 ======================
def preprocess_for_ocr(bgra_bytes, width, height):
    """CLAHE 增强局部对比度 — 对视频字幕背景干扰特别有效"""
    img = np.frombuffer(bgra_bytes, dtype=np.uint8).reshape(height, width, 4)
    bgr = img[:, :, :3]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    bgr_out = cv2.cvtColor(enhanced, cv2.COLOR_GRAY2BGR)
    bgra_out = cv2.cvtColor(bgr_out, cv2.COLOR_BGR2BGRA)
    return bgra_out.tobytes()


# ====================== OCR ======================
async def _ocr_async(bgra_data, width, height):
    swbmp = SoftwareBitmap(BitmapPixelFormat.BGRA8, width, height)
    writer = DataWriter()
    writer.write_bytes(bytes(bgra_data))
    swbmp.copy_from_buffer(writer.detach_buffer())

    engine = OcrEngine.try_create_from_language(Language("zh-Hans"))
    if engine is None:
        engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        swbmp.close()
        return ""

    result = await engine.recognize_async(swbmp)
    lines = [line.text for line in result.lines]
    swbmp.close()
    return "\n".join(lines)


def ocr_from_bgra(bgra_data, width, height):
    try:
        return asyncio.run(_ocr_async(bgra_data, width, height))
    except RuntimeError:
        loop = asyncio.new_event_loop()
        text = loop.run_until_complete(_ocr_async(bgra_data, width, height))
        loop.close()
        return text


# ====================== 文本后处理 ======================
def is_cjk(c):
    cp = ord(c)
    return (0x4E00 <= cp <= 0x9FFF or
            0x3400 <= cp <= 0x4DBF or
            0xF900 <= cp <= 0xFAFF or
            0x3000 <= cp <= 0x303F or
            0xFF00 <= cp <= 0xFFEF or
            0x2E80 <= cp <= 0x2EFF or
            0x31C0 <= cp <= 0x31EF)


def clean_ocr_text(text):
    if not text:
        return text
    result = []
    chars = list(text)
    i = 0
    while i < len(chars):
        c = chars[i]
        result.append(c)
        if is_cjk(c):
            while (i + 1 < len(chars) and chars[i + 1] == ' ' and
                   i + 2 < len(chars) and is_cjk(chars[i + 2])):
                i += 1
        i += 1
    text = "".join(result)
    text = re.sub(r" {2,}", " ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    return text


# ====================== 捕获引擎 ======================
class CaptureEngine:
    def __init__(self, config):
        self.config = config
        self.running = False
        self.seen = {}
        self.count = 0
        self.output_path = None

    def start(self):
        if self.running:
            return
        self.running = True
        self.seen.clear()
        self.count = 0
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.output_path = SCRIPT_DIR / f"doubao_subtitle_{ts}.txt"
        with open(self.output_path, "w", encoding="utf-8") as f:
            f.write(f"豆包实时双语字幕\n开始: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"区域: {self.config['region']}\n")
            f.write(f"{'=' * 55}\n\n")
        print(f"\n{'=' * 50}")
        print(f"  🔴 捕获中 → {self.output_path.name}")
        print(f"{'=' * 50}\n")

    def stop(self):
        if not self.running:
            return
        self.running = False
        with open(self.output_path, "a", encoding="utf-8") as f:
            f.write(f"\n{'=' * 55}\n")
            f.write(f"结束: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"共 {self.count} 条字幕（已去重）\n")
        print(f"\n⏸  停止。共 {self.count} 条。")

    def _similar(self, a, b):
        return SequenceMatcher(None, a, b).ratio()

    def _is_duplicate(self, text):
        threshold = self.config.get("similarity_threshold", 0.82)
        for existing in self.seen:
            if self._similar(text, existing) >= threshold:
                return True
            if len(text) >= 6 and len(existing) >= 6:
                if text in existing or existing in text:
                    return True
        return False

    def capture_once(self, use_preprocessing=True):
        r = self.config["region"]
        with mss.MSS() as sct:
            monitor = {"left": r["left"], "top": r["top"],
                       "width": r["width"], "height": r["height"]}
            img = sct.grab(monitor)
            bgra = bytes(img.bgra)
            w, h = img.width, img.height
        if use_preprocessing:
            try:
                bgra = preprocess_for_ocr(bgra, w, h)
            except Exception:
                pass
        return ocr_from_bgra(bgra, w, h)

    def _is_meaningful(self, text):
        if not text or len(text) < 2:
            return False
        meaningful = sum(1 for c in text if c.isalnum() or '一' <= c <= '鿿')
        return meaningful >= 2

    def process(self, raw_text):
        text = clean_ocr_text(raw_text)
        if not self._is_meaningful(text):
            return None
        norm = " ".join(text.split())
        if len(norm) < 3:
            return None
        if self._is_duplicate(norm):
            return None
        for existing in list(self.seen.keys()):
            if self._similar(norm, existing) >= 0.92:
                if len(norm) > len(existing):
                    del self.seen[existing]
                    self.seen[norm] = text
                return None
        self.seen[norm] = text
        self.count += 1
        ts = datetime.now().strftime("%H:%M:%S")
        with open(self.output_path, "a", encoding="utf-8") as f:
            f.write(f"[{ts}]\n{text}\n\n")
        try:
            pyperclip.copy(text)
        except Exception:
            pass
        preview = text.replace("\n", " │ ")[:150]
        print(f"[{ts}] #{self.count} {preview}")
        return text

    def run_loop(self):
        interval = self.config["interval_ms"] / 1000.0
        last = 0.0
        while self.running:
            now = time.time()
            if now - last >= interval:
                raw = self.capture_once()
                self.process(raw)
                last = now
            time.sleep(0.05)


# ====================== 主程序 ======================
# 全局标志（keyboard 回调只负责设标志，主循环负责执行）
_flags = {"f8": False, "f9": False, "f10": False, "esc": False}
_flags_lock = threading.Lock()


def _set_flag(key):
    with _flags_lock:
        _flags[key] = True


def _consume_flag(key):
    with _flags_lock:
        val = _flags[key]
        _flags[key] = False
        return val


def main():
    config = load_config()

    print("=" * 60)
    print("  豆包实时双语字幕提取工具 v3.1")
    print("  零 GUI | CLAHE 图像增强 | 鼠标坐标点选区域")
    print("=" * 60)
    print(f"  F9  = 点选区域(左上→F9→右下→F9)")
    print(f"  F8  = 开始/停止捕获    F10 = 单次测试")
    print(f"  Esc = 退出")
    print(f"  -------------------------------------------------")
    print(f"  当前区域: {config['region']['width']}x{config['region']['height']}"
          f"  @ ({config['region']['left']}, {config['region']['top']})")
    print(f"  间隔: {config['interval_ms']}ms  阈值: {config['similarity_threshold']}")
    print(f"  输出: {SCRIPT_DIR}")
    print("=" * 60)

    engine = CaptureEngine(config)
    capture_thread = None

    # ---- 全局热键（极简回调，只设标志） ----
    keyboard.add_hotkey("f8", lambda: _set_flag("f8"))
    keyboard.add_hotkey("f9", lambda: _set_flag("f9"))
    keyboard.add_hotkey("f10", lambda: _set_flag("f10"))
    keyboard.add_hotkey("esc", lambda: _set_flag("esc"))

    # ---- 核心函数（在主线程中调用） ----
    def do_toggle():
        nonlocal capture_thread
        if engine.running:
            engine.stop()
        else:
            engine.start()
            capture_thread = threading.Thread(target=engine.run_loop, daemon=True)
            capture_thread.start()

    def _wait_key(hint_text):
        """等待用户按 F9 或 Esc。返回 'f9' 或 'esc'。
        内置去抖：先等 400ms 清掉可能残留的快速连击，再进入等待循环。"""
        time.sleep(0.4)
        # 清掉去抖期间可能到达的 F9/Esc
        _consume_flag("f9")
        _consume_flag("esc")
        if hint_text:
            print(hint_text)
        while True:
            time.sleep(0.06)
            if _consume_flag("esc"):
                return "esc"
            if _consume_flag("f9"):
                return "f9"

    def do_select_region():
        """鼠标坐标法选区域。复用全局 F9/Esc 标志，不注册重复热键。"""
        nonlocal capture_thread

        # 暂停捕获
        was_running = engine.running
        if was_running:
            engine.stop()
            time.sleep(0.3)

        # 吃掉触发本次调用的 F9
        _consume_flag("f9")

        print("\n" + "=" * 55)
        print("  区域选择 — 鼠标点选法")
        print("  1. 把鼠标移到字幕【左上角】，然后按 F9")
        print("  2. 把鼠标移到字幕【右下角】，再按 F9")
        print("  按 Esc 取消")
        print("=" * 55)

        # ---- 等待第一个点 ----
        if _wait_key(">>> 现在请移到【左上角】并按 F9 ...") == "esc":
            print("  已取消。")
            return
        x1, y1 = get_mouse_pos()
        print(f"  左上角 = ({x1}, {y1})")

        # ---- 等待第二个点 ----
        if _wait_key(">>> 现在请移到【右下角】并按 F9 ...") == "esc":
            print("  已取消。")
            return
        x2, y2 = get_mouse_pos()
        print(f"  右下角 = ({x2}, {y2})")

        # ---- 计算区域 ----
        left, right = min(x1, x2), max(x1, x2)
        top, bottom = min(y1, y2), max(y1, y2)
        w, h = right - left, bottom - top

        if w < 20 or h < 20:
            print(f"  ❌ 区域太小 ({w}x{h})，请重试。")
            return

        config["region"] = {"left": left, "top": top, "width": w, "height": h}
        save_config(config)
        print(f"  ✅ 区域已保存: {w}×{h} @ ({left}, {top})")
        print("  可按 F10 单次测试 OCR 效果，满意后按 F8 开始捕获。")

        # 恢复捕获
        if was_running:
            engine.start()
            capture_thread = threading.Thread(target=engine.run_loop, daemon=True)
            capture_thread.start()

    def do_test():
        """F10: 手动单次 OCR 测试"""
        print("\n[F10] 单次截图测试...")
        raw = engine.capture_once()
        text = clean_ocr_text(raw) if raw else ""
        print(f"  原始OCR : {raw}")
        print(f"  清理后  : {text}")
        print(f"  字数    : {len(text)}")
        if text:
            try:
                pyperclip.copy(text)
                print("  (已复制到剪贴板)")
            except Exception:
                pass
        print()

    print("\n  工具就绪。\n")

    # ---- 主事件循环 ----
    try:
        while True:
            if _consume_flag("esc"):
                if engine.running:
                    engine.stop()
                break
            if _consume_flag("f9"):
                do_select_region()
                continue
            if _consume_flag("f8"):
                do_toggle()
            if _consume_flag("f10"):
                do_test()
            time.sleep(0.1)
    except KeyboardInterrupt:
        pass
    finally:
        if engine.running:
            engine.stop()
        keyboard.unhook_all()
        print("已退出。")


if __name__ == "__main__":
    main()

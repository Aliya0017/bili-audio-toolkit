#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
B 站音频批量下载器（GUI + CLI）

只下音频：
  - m4a：原样保存 B 站的声音流（AAC），不转码，最快
  - mp3：用 ffmpeg 转 192k（需要 ffmpeg 在 PATH 上）

支持链接形态：
  - 单视频       https://www.bilibili.com/video/BVxxxxxxx
  - 多P          https://www.bilibili.com/video/BVxxxxxxx?p=1
  - 合集         https://space.bilibili.com/123/channel/collectiondetail?sid=456
  - 收藏夹       https://www.bilibili.com/medialist/play/123456
  - 短链         https://b23.tv/xxxxxxx
一行一个链接，可一次贴很多条。

依赖：yt-dlp（必需）、ffmpeg（仅 mp3 需要）
    python -m pip install -U yt-dlp

用法：
    GUI:  python bili_audio_gui.py
    CLI:  python bili_audio_gui.py --cli URL [URL ...] [-o 目录] [--mp3] [--limit N]
"""

import os
import re
import sys
import queue
import threading

DEFAULT_DIR = os.path.join(os.path.expanduser("~"), "Music", "bilibili_audio")
APP_TITLE = "B 站音频下载器 v1.0"


# --------------------------------------------------------------------------
# 下载核心（GUI 和 CLI 共用）
# --------------------------------------------------------------------------
def _import_ytdlp():
    try:
        import yt_dlp
        return yt_dlp
    except ImportError:
        return None


class _Logger:
    """把 yt-dlp 的输出接到我们的日志回调上。"""

    def __init__(self, log):
        self.log = log

    def debug(self, msg):
        if msg.startswith("[debug] "):
            return
        self.log(msg)

    def info(self, msg):
        if msg.startswith("[debug] "):
            return
        self.log(msg)

    def warning(self, msg):
        self.log("警告：" + str(msg))

    def error(self, msg):
        self.log("错误：" + str(msg))


class Job:
    """一次批量下载任务。全部在后台线程里跑。"""

    def __init__(self, urls, outdir, fmt, log, on_progress, stop_event, limit=None):
        self.urls = [u.strip() for u in urls if u and u.strip()]
        self.outdir = outdir
        self.fmt = fmt                      # 'm4a' 或 'mp3'
        self.log = log                      # callable(str)
        self.on_progress = on_progress      # callable(done, total, text)
        self.stop_event = stop_event
        self.limit = limit
        self.ok = 0
        self.fail = 0
        self._ytdlp = _import_ytdlp()
        self._done = 0
        self._total = 0
        self._cur_pct = 0.0

    # ---------- 枚举 ----------
    def _enumerate(self, url):
        """把一个链接展开成若干可下载的条目。返回 (组标题, [url, ...])。"""
        opt = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "extract_flat": "in_playlist",
            "ignoreerrors": True,
            "noprogress": True,
            "logger": _Logger(lambda m: None),
        }
        with self._ytdlp.YoutubeDL(opt) as ydl:
            info = ydl.extract_info(url, download=False)
        if not info:
            raise RuntimeError("解析失败，拿不到视频信息")

        entries = info.get("entries")
        if entries is None:
            # 单视频
            single = info.get("webpage_url") or url
            return info.get("title") or "video", [single]

        urls = []
        for e in entries:
            if not e:
                continue
            u = e.get("url") or e.get("webpage_url")
            if not u and e.get("id"):
                u = "https://www.bilibili.com/video/" + str(e["id"])
            if u:
                urls.append(u)
        if not urls:
            raise RuntimeError("这个链接里没有可下载的条目")
        return info.get("title") or "playlist", urls

    # ---------- 单个下载 ----------
    def _download_one(self, url, target_dir, prefix):
        def hook(d):
            if self.stop_event.is_set():
                raise self._ytdlp.utils.DownloadCancelled("已停止")
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                got = d.get("downloaded_bytes") or 0
                pct = (got / total * 100.0) if total else 0.0
                self._cur_pct = pct
                self._emit_progress()
            elif d.get("status") == "finished":
                self._cur_pct = 100.0
                self._emit_progress()

        opt = {
            "format": "ba[ext=m4a]/ba/bestaudio/best",
            "outtmpl": {"default": os.path.join(target_dir, prefix + "%(title)s.%(ext)s")},
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "logger": _Logger(self.log),
            "progress_hooks": [hook],
            "retries": 3,
            "fragment_retries": 3,
            "socket_timeout": 30,
            "overwrites": False,
            "continuedl": True,
            "windowsfilenames": True,
            "noplaylist": True,
            "ignoreerrors": False,
            "postprocessors": (
                [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3",
                  "preferredquality": "192"}]
                if self.fmt == "mp3" else []
            ),
        }
        with self._ytdlp.YoutubeDL(opt) as ydl:
            info = ydl.extract_info(url, download=True)
        self._tidy_name(info, target_dir, prefix)
        return info

    def _tidy_name(self, info, target_dir, prefix):
        """多P 的标题是“总标题 p02 分P标题”，去掉重复的总标题部分。"""
        if not info:
            return
        rd = (info.get("requested_downloads") or [{}])[0]
        cur = rd.get("filepath") or info.get("filepath") or info.get("_filename")
        if not cur or not os.path.isfile(cur):
            return
        title = _clean_title(info.get("title") or "")
        want = os.path.join(target_dir, prefix + _safe_name(title) + os.path.splitext(cur)[1])
        if os.path.abspath(want) == os.path.abspath(cur) or os.path.exists(want):
            return
        try:
            os.replace(cur, want)
        except OSError:
            pass

    def _emit_progress(self):
        total = self._total or 1
        overall = (self._done + self._cur_pct / 100.0) / total * 100.0
        self.on_progress(self._done, self._total, overall)

    # ---------- 主流程 ----------
    def run(self):
        if self._ytdlp is None:
            self.log("没有找到 yt-dlp，请先运行：python -m pip install -U yt-dlp")
            self.on_progress(0, 1, 0)
            return

        os.makedirs(self.outdir, exist_ok=True)
        self.log("=" * 52)
        self.log("开始解析 %d 个链接……" % len(self.urls))

        groups = []
        for url in self.urls:
            if self.stop_event.is_set():
                break
            try:
                title, items = self._enumerate(url)
                if self.limit:
                    items = items[: self.limit]
                self.log("· %s  →  %d 个条目" % (title, len(items)))
                groups.append((title, items))
            except Exception as e:
                self.fail += 1
                self.log("· 解析失败：%s  （%s）" % (url, e))

        self._total = sum(len(i) for _, i in groups)
        if not self._total:
            self.log("没有可下载的条目，结束。")
            self.on_progress(0, 1, 0)
            return
        self.log("共 %d 个条目，开始下载。" % self._total)
        self._emit_progress()

        for title, items in groups:
            if self.stop_event.is_set():
                break
            # 多个条目就单独建子文件夹，避免不同合集混在一起
            if len(items) > 1:
                target = os.path.join(self.outdir, _safe_name(title))
                os.makedirs(target, exist_ok=True)
                use_index = True
            else:
                target = self.outdir
                use_index = False

            for i, u in enumerate(items, 1):
                if self.stop_event.is_set():
                    break
                prefix = ("%02d - " % i) if use_index else ""
                self.log("[%d/%d] %s" % (self._done + 1, self._total, u))
                try:
                    self._download_one(u, target, prefix)
                    self.ok += 1
                except Exception as e:
                    if self.stop_event.is_set():
                        self.log("已停止。")
                        return
                    self.fail += 1
                    self.log("   失败：%s" % e)
                finally:
                    self._done += 1
                    self._cur_pct = 0.0
                    self._emit_progress()

        self.log("-" * 52)
        self.log("结束：成功 %d 个，失败 %d 个。" % (self.ok, self.fail))
        self.on_progress(self._total, self._total, 100.0 if not self.fail else
                         self._done / max(self._total, 1) * 100.0)


def _safe_name(name):
    """把标题变成合法的 Windows 文件夹名。"""
    bad = '<>:"/\\|?*'
    out = "".join("_" if c in bad else c for c in str(name))
    return (out.strip().rstrip(".") or "未命名")[:80]


_MULTIP = re.compile(r"^(.*?)\s+p(\d{2,3})\s+(.+)$")


def _clean_title(title):
    """多P 视频的标题形如「总标题 p02 分P标题」，只留分P标题，避免重复。"""
    m = _MULTIP.match(str(title))
    if m and m.group(3).strip():
        return m.group(3).strip()
    return str(title)


# --------------------------------------------------------------------------
# GUI
# --------------------------------------------------------------------------
def run_gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, scrolledtext

    root = tk.Tk()
    root.title(APP_TITLE)
    root.geometry("820x620")
    root.minsize(700, 520)

    msg_q = queue.Queue()
    stop_event = threading.Event()
    state = {"thread": None, "total": 0}

    # ---------- 布局 ----------
    pad = {"padx": 10, "pady": 4}
    top = ttk.Frame(root)
    top.pack(fill="x", **pad)

    ttk.Label(top, text="视频/合集链接（一行一个，可整段粘贴）：").pack(anchor="w")

    txt = tk.Text(root, height=8, wrap="none", font=("Consolas", 10))
    txt.pack(fill="x", padx=10)
    txt.insert("1.0",
               "# 把链接粘到这里，一行一个（点一下输入框，这些字会自动清掉）\n"
               "# 支持：video/BVxxx、?p=1 多P、collectiondetail?sid= 合集、medialist/play、b23.tv 短链\n")
    txt.tag_add("hint", "1.0", "end")
    txt.tag_config("hint", foreground="#999")
    txt.bind("<FocusIn>", lambda e: (txt.delete("1.0", "end")
                                     if txt.tag_ranges("hint") else None))

    mid = ttk.Frame(root)
    mid.pack(fill="x", **pad)

    ttk.Label(mid, text="保存到：").pack(side="left")
    dir_var = tk.StringVar(value=DEFAULT_DIR)
    ttk.Entry(mid, textvariable=dir_var, width=58).pack(side="left", padx=6)
    ttk.Button(mid, text="选择…", width=7,
               command=lambda: dir_var.set(filedialog.askdirectory(initialdir=dir_var.get())
                                           or dir_var.get())).pack(side="left")

    fmt_var = tk.StringVar(value="m4a")
    ttk.Label(mid, text="  格式：").pack(side="left")
    ttk.Radiobutton(mid, text="m4a（原样，快）", variable=fmt_var,
                    value="m4a").pack(side="left")
    ttk.Radiobutton(mid, text="mp3（转码）", variable=fmt_var,
                    value="mp3").pack(side="left")

    btn = ttk.Frame(root)
    btn.pack(fill="x", **pad)
    start_btn = ttk.Button(btn, text="开始下载", width=14)
    start_btn.pack(side="left")
    stop_btn = ttk.Button(btn, text="停止", width=10, state="disabled")
    stop_btn.pack(side="left", padx=8)
    status = ttk.Label(btn, text="就绪")
    status.pack(side="left", padx=12)

    bar = ttk.Progressbar(root, maximum=100)
    bar.pack(fill="x", padx=10, pady=(4, 8))

    log = scrolledtext.ScrolledText(root, height=14, state="disabled",
                                    font=("Consolas", 9))
    log.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    # ---------- 辅助 ----------
    def append_log(line):
        log.configure(state="normal")
        log.insert("end", str(line).rstrip() + "\n")
        log.see("end")
        log.configure(state="disabled")

    def set_progress(done, total, pct):
        bar["value"] = pct
        status.configure(text="%d/%d  ·  %.1f%%" % (done, total, pct))

    def poll():
        try:
            while True:
                kind, payload = msg_q.get_nowait()
                if kind == "log":
                    append_log(payload)
                elif kind == "progress":
                    set_progress(*payload)
                elif kind == "done":
                    start_btn.configure(state="normal")
                    stop_btn.configure(state="disabled")
        except queue.Empty:
            pass
        root.after(100, poll)

    def worker(urls, outdir, fmt):
        job = Job(
            urls=urls, outdir=outdir, fmt=fmt,
            log=lambda s: msg_q.put(("log", s)),
            on_progress=lambda d, t, p: msg_q.put(("progress", (d, t, p))),
            stop_event=stop_event,
        )
        try:
            job.run()
        except Exception:
            import traceback
            msg_q.put(("log", traceback.format_exc()))
        finally:
            msg_q.put(("done", None))
            msg_q.put(("progress", (job._total, job._total,
                                    100.0 if not job.fail else bar["value"])))

    def on_start():
        raw = txt.get("1.0", "end").strip()
        urls = [ln.strip() for ln in raw.splitlines() if ln.strip()
                and not ln.strip().startswith("#")]
        if not urls:
            messagebox.showwarning(APP_TITLE, "先把链接贴进去（一行一个）")
            return
        outdir = dir_var.get().strip() or DEFAULT_DIR
        stop_event.clear()
        start_btn.configure(state="disabled")
        stop_btn.configure(state="normal")
        log.configure(state="normal")
        log.delete("1.0", "end")
        log.configure(state="disabled")
        append_log("格式：%s   目录：%s" % (fmt_var.get(), outdir))
        th = threading.Thread(target=worker, args=(urls, outdir, fmt_var.get()),
                              daemon=True)
        state["thread"] = th
        th.start()

    def on_stop():
        stop_event.set()
        status.configure(text="正在停止…")

    def on_close():
        if state["thread"] and state["thread"].is_alive():
            if not messagebox.askokcancel(APP_TITLE, "还在下载，确定退出？"):
                return
        stop_event.set()
        root.destroy()

    start_btn.configure(command=on_start)
    stop_btn.configure(command=on_stop)
    root.protocol("WM_DELETE_WINDOW", on_close)
    root.after(100, poll)
    root.mainloop()


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def run_cli(argv):
    import argparse
    p = argparse.ArgumentParser(description="B 站音频批量下载（命令行）")
    p.add_argument("--cli", action="store_true", help="命令行模式")
    p.add_argument("urls", nargs="+", help="一个或多个链接")
    p.add_argument("-o", "--out", default=DEFAULT_DIR, help="保存目录")
    p.add_argument("--mp3", action="store_true", help="转成 mp3（默认 m4a 原样）")
    p.add_argument("--limit", type=int, default=None, help="每个链接只下前 N 个（测试用）")
    a = p.parse_args(argv)

    stop = threading.Event()
    last = [0.0]
    shown = [""]

    def log(s):
        print(s, flush=True)

    def prog(done, total, pct):
        if pct - last[0] >= 5 or pct >= 100:
            last[0] = pct
            s = "进度 %d/%d  %.1f%%" % (done, total, pct)
            if s != shown[0]:
                shown[0] = s
                print("\r" + s, end="", flush=True)
            if pct >= 100:
                print()

    job = Job(a.urls, a.out, "mp3" if a.mp3 else "m4a", log, prog, stop, a.limit)
    job.run()
    return 0 if job.fail == 0 else 1


if __name__ == "__main__":
    if "--cli" in sys.argv:
        sys.exit(run_cli(sys.argv[1:]))
    run_gui()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把音乐文件名整理成「音乐名-作者名」。

只处理能从文件名里明确看出「歌名 + 作者」的：
  1) 《歌名》- 作者        →  歌名-作者
  2) 作者《歌名》          →  歌名-作者
  3) 歌名 - 作者（本来就有分隔符的） →  歌名-作者
其余一律不动（“无标注则不修改”）。

用法：
    python rename_music.py "E:\\music\\音乐"            # 预览（默认不修改）
    python rename_music.py "E:\\music\\音乐" --apply    # 真的改名
    python rename_music.py --undo rename_20261203.csv   # 撤销
"""

import os
import re
import csv
import sys
import argparse
from datetime import datetime

LEAD_INDEX = re.compile(r"^\d+\s*[-–—]\s*")
DECOR = re.compile(r"【[^】]*】|\[[^\]]*\]")
QUOTE_TAIL = re.compile(r"[“”\"'「」『』].*$")

# 作者位置出现这些词，说明那是视频标题里的修饰语，不是作者
JUNK = (
    "听", "试听", "录音棚", "豪装", "装备", "神曲", "原声", "珍藏", "无损", "音质",
    "翻唱", "合集", "字幕", "歌词", "可视化", "MV", "4K", "Hi-Res", "HiRes",
    "完整版", "现场", "伴奏", "重置", "珍藏版", "百万", "级", "版",
    "感受", "入坑", "抖腿", "可惜", "好听", "必听", "循环", "分享", "推荐",
    "神级", "纯享", "经典", "怀旧", "金曲", "动态", "字幕", "点歌", "试听",
    "主题曲", "插曲", "片头", "片尾", "官方", "投稿", "的", "版", "MV",
)

SPLIT_CHARS = r"[\s｜|！!，,、：:；;—–~·]+"


def _clean_artist(a):
    a = a.strip(" -–—~｜|&、·")
    a = DECOR.sub("", a).strip()
    a = QUOTE_TAIL.sub("", a).strip()
    a = re.sub(r"[（(][^）)]*[）)]", "", a).strip()
    return a.strip(" -–—~｜|&、·")


def _looks_like_artist(a):
    if not a or len(a) > 40:
        return False
    if any(j in a for j in JUNK):
        return False
    if not re.search(r"[A-Za-z\u00c0-\u024f\u0400-\u04ff\u3040-\u30ff\u4e00-\u9fff]", a):
        return False
    return True


def _looks_like_title(t):
    t = t.strip()
    return 0 < len(t) <= 60


def parse(name):
    """返回 (音乐名, 作者名) 或 None。"""
    stem, _ext = os.path.splitext(name)
    s = LEAD_INDEX.sub("", stem).strip()
    s = DECOR.sub(" ", s).strip()

    if len(re.findall(r"《[^》]+》", s)) > 1:
        return None                     # 有多个书名号，判断不了哪个才是歌名

    m = re.search(r"《([^》]+)》", s)
    if m:
        title = m.group(1).strip()
        if not _looks_like_title(title):
            return None
        before = s[: m.start()].strip()
        after = s[m.end():].strip()

        # 1) 《歌名》- 作者
        if re.match(r"^\s*[-–—~]", after):
            body = after.strip(" -–—~").strip()
            first = re.split(SPLIT_CHARS, body)[0] if body else ""
            for cand in (_clean_artist(first), _clean_artist(body)):
                if _looks_like_artist(cand):
                    return title, cand

        # 2) 作者《歌名》：先看整段前缀，不行再看最后一个词
        if before:
            whole = _clean_artist(before)
            if _looks_like_artist(whole):
                return title, whole
            tokens = [t for t in re.split(SPLIT_CHARS, before) if t.strip()]
            j = len(tokens)
            while j > 0 and re.match(r"^[A-Za-z0-9&'\-.,]+$", tokens[j - 1]):
                j -= 1
            if j < len(tokens) - 0 and len(tokens) - j >= 2:
                joined = " ".join(tokens[j:]).strip()
                if _looks_like_artist(_clean_artist(joined)):
                    return title, _clean_artist(joined)
            # 只看紧贴《》的最后一个词；更靠前的多半是 UP 主的宣传语
            if tokens:
                i = len(tokens) - 1
                tok = tokens[i]
                if tok.startswith(("&", "、", "·")) and i > 0:
                    cand = "%s & %s" % (_clean_artist(tokens[i - 1]),
                                        _clean_artist(tok.lstrip("&、· ")))
                else:
                    cand = _clean_artist(tok)
                if _looks_like_artist(cand):
                    return title, cand
        return None

    # 3) 歌名 - 作者：只有两边都是纯英文/数字才认，避免「TFBOYS - 大梦想家」顺序反了
    if " - " in s:
        left, right = s.split(" - ", 1)
        left, right = _clean_artist(left), _clean_artist(right)
        latin = re.compile(r"^[\x20-\x7e]+$")
        if latin.match(left) and latin.match(right) and _looks_like_title(left):
            return left, right
    return None


def extract_title(name):
    """只取歌名。规则：单个《》直接用；多个时看是不是「原曲/原版」；「」短且靠后优先。"""
    stem, _ext = os.path.splitext(name)
    s = LEAD_INDEX.sub("", stem).strip()
    s = DECOR.sub(" ", s).strip()

    books = [(m.start(), m.end(), m.group(1).strip())
             for m in re.finditer(r"《([^》]+)》", s)]
    corners = [(m.start(), m.end(), m.group(1).strip())
               for m in re.finditer(r"「([^」]+)」", s)]

    # 「」很短又排在最后 → 那才是歌名（「AIZO」「Born a Stranger」）
    if corners and books:
        last_book_end = books[-1][1]
        short_corner = [c for c in corners if c[0] > last_book_end and 0 < len(c[2]) <= 20]
        if short_corner:
            t = short_corner[-1][2]
            if _looks_like_title(t):
                return t

    if books:
        if len(books) == 1:
            t = books[0][2]
        else:
            between = s[books[0][1]:books[1][0]]
            t = books[-1][2] if any(k in between for k in ("原曲", "原版", "原唱")) else books[0][2]
        if _looks_like_title(t):
            return t
        return None

    for c in reversed(corners):
        # 没有书名号时，「」里带空格的多半是歌词，不是歌名
        if _looks_like_title(c[2]) and len(c[2]) <= 40 and ' ' not in c[2]:
            return c[2]
    return None


def build_plan(folder, exts=(".m4a", ".mp3", ".flac", ".wav", ".ogg", ".opus", ".aac"),
               title_only=False):
    plan, skipped = [], []
    for f in sorted(os.listdir(folder)):
        if not f.lower().endswith(exts):
            continue
        p = os.path.join(folder, f)
        if not os.path.isfile(p):
            continue
        got = parse(f)
        stem, ext = os.path.splitext(f)
        if not got:
            if not title_only:
                skipped.append(f)
                continue
            only = extract_title(f)
            if not only:
                skipped.append(f)
                continue
            new = only + ext
        else:
            title, artist = got
            new = "%s-%s%s" % (title, artist, ext)
        new = re.sub(r'[<>:"/\\|?*]', "_", new).strip()
        if new == f:
            skipped.append(f)
            continue
        plan.append((f, new))
    return plan, skipped


def make_unique(plan):
    seen, out = {}, []
    for old, new in plan:
        if new in seen:
            seen[new] += 1
            stem, ext = os.path.splitext(new)
            new2 = "%s (%d)%s" % (stem, seen[new], ext)
            out.append((old, new2))
        else:
            seen[new] = 1
            out.append((old, new))
    return out


def apply_plan(folder, plan):
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_path = os.path.join(folder, "rename_%s.csv" % stamp)
    ok = 0
    with open(log_path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["old", "new"])
        for old, new in plan:
            try:
                os.rename(os.path.join(folder, old), os.path.join(folder, new))
                w.writerow([old, new])
                ok += 1
            except OSError as e:
                print("  失败：%s  (%s)" % (old, e))
    return ok, log_path


def undo(folder, log_path):
    n = 0
    with open(log_path, newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            old, new = row["old"], row["new"]
            try:
                os.rename(os.path.join(folder, new), os.path.join(folder, old))
                n += 1
            except OSError:
                pass
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", nargs="?", help="音乐目录")
    ap.add_argument("--apply", action="store_true", help="真的改名（默认只预览）")
    ap.add_argument("--undo", metavar="CSV", help="按日志撤销改名")
    ap.add_argument("--show", type=int, default=25, help="预览显示条数")
    ap.add_argument("--title-only", action="store_true",
                    help="看不出作者时只写歌名")
    a = ap.parse_args()

    if a.undo:
        folder = a.folder or os.path.dirname(os.path.abspath(a.undo))
        n = undo(folder, a.undo)
        print("已撤销 %d 个文件" % n)
        return

    if not a.folder or not os.path.isdir(a.folder):
        ap.error("请给出音乐目录")

    plan, skipped = build_plan(a.folder, title_only=a.title_only)
    plan = make_unique(plan)
    print("目录：%s" % a.folder)
    print("可整理：%d 个    跳过（无标注）：%d 个" % (len(plan), len(skipped)))
    print("-" * 70)
    for old, new in plan[: a.show]:
        print("  %s\n    → %s" % (old, new))
    if len(plan) > a.show:
        print("  …… 还有 %d 条" % (len(plan) - a.show))
    print("-" * 70)

    if not a.apply:
        print("这只是预览，没有改任何文件。确认后加 --apply 执行。")
        return
    ok, log_path = apply_plan(a.folder, plan)
    print("已改名 %d 个。撤销用：python rename_music.py --undo \"%s\"" % (ok, log_path))


if __name__ == "__main__":
    main()

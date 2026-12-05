# B站音频工具集

两个干活用的小工具：**把 B 站视频批量下成音频**，以及**把乱糟糟的文件名整理成「歌名-作者」**。

都是单文件脚本，没有安装程序、没有后台服务，复制走就能用。

---

## 里面有什么

| 文件 | 说明 |
| --- | --- |
| `bili_audio_gui.py` | B 站音频批量下载器，带图形界面，也支持命令行 |
| `rename_music.py` | 音乐文件改名工具：`歌名-作者` / 只写 `歌名` |
| `启动音频下载器.bat` | Windows 双击启动（不弹黑窗口） |
| `install.bat` | Windows 一键装依赖 |

## 特性

**下载器**

- 只下音频，不碰视频流：默认存 `m4a`（AAC 原样，不转码、不损音质），可选转 `mp3`
- 音质默认取 192k 档（`30280`），**不需要登录、不需要大会员**
- 一行一个链接，可整段粘贴，一次排队几十个
- 自动展开：单视频 / 多P(`?p=1`) / 合集(`collectiondetail?sid=`) / 收藏夹(`medialist/play`) / 短链(`b23.tv`)
- 多个条目自动建子文件夹，文件名带 `01 -` 序号保序
- 进度条 + 日志，随时可停；中途断了重跑会从断点续传、已下好的自动跳过

**改名工具**

- 从文件名里认「歌名 + 作者」，整理成 `歌名-作者.m4a`
- 认不出作者时可选只保留 `歌名.m4a`（`--title-only`）
- **默认只预览不改**，加 `--apply` 才动手；每次改名都写 CSV 日志，可一键撤销
- 重名自动加 ` (2)`

---

## 安装

需要 **Python 3.9+**。

```bash
git clone https://github.com/<你的用户名>/bili-audio-toolkit.git
cd bili-audio-toolkit
python -m pip install -r requirements.txt
```

Windows 用户也可以直接双击 **`install.bat`**。

`mp3` 输出需要系统里有 `ffmpeg`（`m4a` 不需要）：

- Windows：`winget install Gyan.FFmpeg`
- macOS：`brew install ffmpeg`
- Linux：`sudo apt install ffmpeg`

---

## 使用：下载音频

### 图形界面

Windows 双击 `启动音频下载器.bat`，或：

```bash
python bili_audio_gui.py
```

1. 点一下输入框（提示文字会自动清空）
2. 把链接一行一个粘进去
3. 选保存目录、选格式
4. 点「开始下载」

### 命令行

```bash
# 单个视频 / 多P / 合集都行
python bili_audio_gui.py --cli "https://www.bilibili.com/video/BV1xx411c7mD"

# 一次多个
python bili_audio_gui.py --cli "链接1" "链接2" -o "D:\音乐"

# 转 mp3
python bili_audio_gui.py --cli "链接" --mp3

# 先试水：每个链接只下前 2 个
python bili_audio_gui.py --cli "链接" --limit 2
```

参数：

| 参数 | 说明 |
| --- | --- |
| `-o, --out` | 保存目录，默认 `~/Music/bilibili_audio` |
| `--mp3` | 转成 mp3（需要 ffmpeg） |
| `--limit N` | 每个链接只处理前 N 个条目 |

---

## 使用：整理文件名

```bash
# 先预览（不会改任何文件）
python rename_music.py "E:\music"

# 认不出作者时，只写歌名
python rename_music.py "E:\music" --title-only

# 确认无误再执行
python rename_music.py "E:\music" --title-only --apply

# 撤销
python rename_music.py --undo "E:\music\rename_20261203-224517.csv"
```

识别规则（保守，认不出就不动）：

1. `作者《歌名》` → `歌名-作者`
2. `《歌名》- 作者` → `歌名-作者`
3. 多个书名号时，若中间夹着「原曲 / 原版 / 原唱」取后一个，否则取前一个
4. 没有书名号但文件名是 `歌名 - 作者` 且两边都是英文 → `歌名-作者`

> 它只能从**文件名**里猜。这些音频没有 ID3/MP4 标签，标题又是 B 站视频标题（大量是口播和宣传语），所以必然有一部分认不出来——属于设计预期。

---

## 常见问题

**目录里出现 `.part` 文件？**

那是下载到一半的临时文件。下完会自动改名成正式文件。看到它就说明这一条没下完（网络断了、超时、或者你点了停止）。**重跑同一个链接即可续传**，不用手动删。

**想要 1080P / 高音质？**

这个工具只下音频，默认 192k 已经是不登录能拿到的最高档。视频画质、Hi-Res、杜比这些要大会员，且需要登录 cookie——不在本工具范围内。

**提示需要登录 / 解析失败？**

充电专属、部分版权内容需要 cookie。可以考虑给 yt-dlp 传 `--cookies-from-browser`，本工具没做这个界面。

**改名会不会把文件改坏？**

不会。只做重命名，不动内容，而且每次都有 CSV 日志可以整批还原。

---

## 依赖

- [yt-dlp](https://github.com/yt-dlp/yt-dlp) —— 解析和下载
- `tkinter` —— Python 自带，Windows/macOS 官方安装包都包含
- `ffmpeg` —— 仅 mp3 需要

本项目没有修改 yt-dlp，只调用它的 Python API。

---

## 免责声明

仅供个人学习与离线收听使用。请遵守哔哩哔哩用户协议与相关著作权法规，不要用于二次分发或商业用途。由使用产生的任何后果由使用者自行承担。

## License

[MIT](LICENSE)

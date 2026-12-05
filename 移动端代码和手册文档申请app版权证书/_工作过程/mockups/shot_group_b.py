#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批量把 B 组 mockup HTML 截成 780x1688 PNG（Chrome headless, deviceScaleFactor=2）。

用法：
    python shot_group_b.py              # 截图全部 10 张（M11–M20）
    python shot_group_b.py M12 M20      # 只截指定编号（前缀匹配）

约定：画布 390x844（_shared.css），2x 导出 → 780x1688。
"""

from __future__ import annotations

import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import quote

BASE = Path(__file__).resolve().parent
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

# 本组负责的 10 张：编号 → HTML 文件名
PAGES = [
    ("M11", "M11_voice_wake.html"),
    ("M12", "M12_file_preview.html"),
    ("M13", "M13_settings.html"),
    ("M14", "M14_account.html"),
    ("M15", "M15_wallet.html"),
    ("M16", "M16_devices.html"),
    ("M17", "M17_notifications.html"),
    ("M18", "M18_partner.html"),
    ("M19", "M19_more_settings.html"),
    ("M20", "M20_admin.html"),
]

EXPECT_W, EXPECT_H = 780, 1688


def file_url(path: Path) -> str:
    """Windows 绝对路径 → file:/// URL（中文路径必须 percent-encode）。"""
    return "file:///" + quote(str(path).replace("\\", "/"), safe="/:")


def png_size(path: Path) -> tuple[int, int]:
    with path.open("rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"不是 PNG 文件: {path}")
    return struct.unpack(">II", head[16:24])


def shoot(html: Path, png: Path) -> tuple[bool, str]:
    if not html.exists():
        return False, "HTML 不存在"
    profile = Path(tempfile.mkdtemp(prefix="zl_shot_"))
    cmd = [
        CHROME,
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--force-device-scale-factor=2",
        "--window-size=390,844",
        "--virtual-time-budget=3000",
        f"--user-data-dir={profile}",
        f"--screenshot={png}",
        file_url(html),
    ]
    try:
        if png.exists():
            png.unlink()
        started = time.time()
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=90,
            check=False,
        )
        if not png.exists():
            err = (proc.stderr or b"").decode("utf-8", "ignore").strip().splitlines()
            tail = err[-3:] if err else ["(无 stderr)"]
            return False, "未生成 PNG：" + " | ".join(tail)
        w, h = png_size(png)
        ok = (w, h) == (EXPECT_W, EXPECT_H)
        note = f"{w}x{h} {time.time() - started:.1f}s"
        if not ok:
            note += f"  ← 期望 {EXPECT_W}x{EXPECT_H}"
        return ok, note
    except subprocess.TimeoutExpired:
        return False, "Chrome 超时"
    finally:
        shutil.rmtree(profile, ignore_errors=True)


def main(argv: list[str]) -> int:
    wanted = [a.upper() for a in argv[1:]]
    pages = [p for p in PAGES if not wanted or any(p[0].startswith(w) for w in wanted)]
    if not pages:
        print("没有匹配的页面")
        return 2

    failures = 0
    print(f"输出目录：{BASE}")
    for code, name in pages:
        html = BASE / name
        png = html.with_suffix(".png")
        ok, note = shoot(html, png)
        print(f"[{'OK ' if ok else 'FAIL'}] {code:4s} {name:26s} -> {png.name:28s} {note}")
        if not ok:
            failures += 1

    print(f"\n完成：{len(pages) - failures}/{len(pages)} 张通过尺寸核验")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

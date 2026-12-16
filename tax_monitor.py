import requests
import json
import os
import re
import time
import sys
import urllib3
from datetime import datetime

urllib3.disable_warnings()

# 改用中税协官网"通知公告"栏目（静态网页，可稳定解析）
ANNOUNCE_URL = "https:index.html"
BASE = "https://www.cctaa.cn/zxtz/"
SERVERCHAN_KEY = os.environ.get("SENDKEY", "")
BASELINE_FILE = "tax_announce_baseline.json"
CHECK_INTERVAL = 3600

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36"
}


def fetch_latest_announcement():
    """抓取公告列表中发布日期最新的一条"""
    try:
        resp = requests.get(ANNOUNCE_URL, headers=HEADERS, timeout=20, verify=False)
        resp.encoding = resp.apparent_encoding
        html = resp.text
        items = re.findall(r'<li[^>]*>(.*?)</li>', html, re.S)
        rows = []
        for it in items:
            link = re.search(r'href="([^"]+)"[^>]*>(.*?)</a>', it, re.S)
            date = re.search(r'(\d{4}[-/]\d{2}[-/]\d{2})', it)
            if link and date:
                title = re.sub(r'<[^>]+>', '', link.group(2))
                title = re.sub(r'\s+', '', title)
                href = link.group(1).lstrip('./')
                if title:
                    rows.append((title, date.group(1).replace('/', '-'), BASE + href))
        if not rows:
            return None
        # 按日期取最新的一条（不受网页列表排序影响）
        rows.sort(key=lambda x: x[1], reverse=True)
        title, date, url = rows[0]
        return {
            "title": title,
            "date": date,
            "url": url,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
    except Exception as e:
        print(f"抓取失败: {e}")
    return None


def send_wechat(title, content):
    if not SERVERCHAN_KEY:
        print("⚠️ 未配置 SENDKEY，跳过推送")
        return
    url = f"https://sctapi.ftqq.com/{SERVERCHAN_KEY}.send"
    try:
        resp = requests.post(url, data={"title": title, "desp": content}, timeout=10)
        result = resp.json()
        if result.get("code") == 0:
            print("✅ 微信推送成功")
        else:
            print(f"❌ 推送失败: {result}")
    except Exception as e:
        print(f"❌ 推送异常: {e}")


def load_baseline():
    if os.path.exists(BASELINE_FILE):
        with open(BASELINE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return None


def save_baseline(data):
    with open(BASELINE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def check_update():
    current = fetch_latest_announcement()
    if current is None:
        print("⚠️ 无法获取公告，跳过本次检查")
        return
    baseline = load_baseline()
    if baseline is None:
        print(f"📌 首次运行，记录基准: [{current['date']}] {current['title']}")
        save_baseline(current)
        return
    # 用 标题+日期 作为指纹，任意一个变了就推送
    if current["title"] != baseline.get("title") or current["date"] != baseline.get("date"):
        msg = (
            f"**最新公告：** {current['title']}\n\n"
            f"**发布日期：** {current['date']}\n\n"
            f"**检查时间：** {current['time']}\n\n"
            f"**原文链接：** {current['url']}\n\n"
            f"---\n上一条基准：[{baseline.get('date')}] {baseline.get('title')}"
        )
        send_wechat("【税务师公告监控 · 更新提醒】", msg)
        save_baseline(current)
        print(f"🔄 公告已更新: {baseline.get('title')} → {current['title']}")
    else:
        print(f"✅ 无变化 | {current['title']}")


if __name__ == "__main__":
    if "--once" in sys.argv:
        check_update()
    else:
        print(f"🚀 开始监控，间隔 {CHECK_INTERVAL} 秒")
        while True:
            check_update()
            time.sleep(CHECK_INTERVAL)

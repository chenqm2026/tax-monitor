import requests
import json
import os
import time
import sys
from datetime import datetime

MONITOR_API = "https://ksbm.ecctaa.cn/mould2/default/home/moreAnnoucement"
SERVERCHAN_KEY = os.environ.get("SENDKEY", "")
BASELINE_FILE = "tax_announce_baseline.json"
CHECK_INTERVAL = 3600

def fetch_announcements():
    try:
        resp = requests.get(MONITOR_API, timeout=15, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                          "AppleWebKit/537.36 (KHTML, like Gecko) "
                          "Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://ksbm.ecctaa.cn/"
        })
        resp.raise_for_status()
        data = resp.json()
        items = data.get("data", data.get("rows", []))
        if items:
            first = items[0]
            return {
                "title": first.get("title", ""),
                "url": first.get("url", ""),
                "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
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
    current = fetch_announcements()
    if current is None:
        print("⚠️ 无法获取公告，跳过本次检查")
        return
    baseline = load_baseline()
    if baseline is None:
        print(f"📌 首次运行，记录基准: {current['title']}")
        save_baseline(current)
        return
    if current["title"] != baseline["title"]:
        msg = (
            f"**新标题：** {current['title']}\n\n"
            f"**检查时间：** {current['time']}\n\n"
            f"**原基准：** {baseline['title']}\n\n"
            f"**查看：** {current.get('url', '原始页面')}"
        )
        send_wechat("【税务师公告监控 · 更新提醒】", msg)
        save_baseline(current)
        print(f"🔄 公告已更新: {baseline['title']} → {current['title']}")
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

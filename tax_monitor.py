import requests
import json
import os
import re
import sys
import time
import urllib3
from datetime import datetime

urllib3.disable_warnings()

# 监控源：中国注册税务师协会官网「通知公告」栏目（静态网页，已实测可稳定解析）
ANNOUNCE_URL = 'https://www.cctaa.cn/zxtz/'
BASE_URL = 'https://www.cctaa.cn/zxtz/'
SERVERCHAN_KEY = os.environ.get('SENDKEY', '')
BASELINE_FILE = 'tax_announce_baseline.json'
CHECK_INTERVAL = 3600

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                  'AppleWebKit/537.36 (KHTML, like Gecko) '
                  'Chrome/120.0.0.0 Safari/537.36'
}


def fetch_latest_announcement():
    """抓取公告列表中发布日期最新的一条。

    注意：该列表的排列顺序并不按日期，因此必须解析全部条目后按日期取最大值。
    """
    last_err = None
    for attempt in range(1, 4):
        try:
            resp = requests.get(ANNOUNCE_URL, headers=HEADERS, timeout=30, verify=False)
            resp.raise_for_status()
            # 服务端响应头未声明字符集，requests 会误判为 ISO-8859-1 导致乱码，必须强制指定
            resp.encoding = 'utf-8'
            html = resp.text

            block = re.search(r'<ul[^>]*class="list"[^>]*>(.*?)</ul>', html, re.S)
            if block is None:
                print('[WARN] 第%d次尝试：未在页面中找到公告列表结构' % attempt)
                time.sleep(3)
                continue

            items = re.findall(r'<li>(.*?)</li>', block.group(1), re.S)
            rows = []
            for item in items:
                link = re.search(r'<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', item, re.S)
                date = re.search(r'<span>\s*([0-9]{4}-[0-9]{2}-[0-9]{2})\s*</span>', item)
                if not (link and date):
                    continue
                title = re.sub(r'<[^>]+>', '', link.group(2))
                title = re.sub(r'\s+', '', title)
                if not title:
                    continue
                href = link.group(1).lstrip('./')
                rows.append((date.group(1), title, BASE_URL + href))

            if not rows:
                print('[WARN] 第%d次尝试：解析到 0 条公告' % attempt)
                time.sleep(3)
                continue

            rows.sort(key=lambda x: x[0], reverse=True)
            date, title, url = rows[0]
            print('[INFO] 成功解析 %d 条公告' % len(rows))
            return {
                'title': title,
                'date': date,
                'url': url,
                'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            }
        except Exception as exc:
            last_err = exc
            print('[WARN] 第%d次抓取异常: %s' % (attempt, exc))
            time.sleep(5)

    if last_err is not None:
        print('[ERROR] 抓取失败: %s' % last_err)
    return None


def send_wechat(title, content):
    if not SERVERCHAN_KEY:
        print('[WARN] 未配置 SENDKEY，跳过推送')
        return
    api = 'https://sctapi.ftqq.com/%s.send' % SERVERCHAN_KEY
    try:
        resp = requests.post(api, data={'title': title, 'desp': content}, timeout=15)
        result = resp.json()
        if result.get('code') == 0:
            print('[OK] 微信推送成功')
        else:
            print('[ERROR] 推送失败: %s' % result)
    except Exception as exc:
        print('[ERROR] 推送异常: %s' % exc)


def load_baseline():
    if os.path.exists(BASELINE_FILE):
        try:
            with open(BASELINE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as exc:
            print('[WARN] 基准文件读取失败，将重建: %s' % exc)
    return None


def save_baseline(data):
    with open(BASELINE_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print('[INFO] 基准已保存: %s' % BASELINE_FILE)


def check_update():
    current = fetch_latest_announcement()
    if current is None:
        print('[WARN] 无法获取公告，跳过本次检查（本次不修改基准）')
        return

    baseline = load_baseline()
    if baseline is None:
        print('[INIT] 首次运行，记录基准: [%s] %s' % (current['date'], current['title']))
        save_baseline(current)
        return

    if current['title'] != baseline.get('title') or current['date'] != baseline.get('date'):
        msg = (
            '**最新公告：** %s\n\n'
            '**发布日期：** %s\n\n'
            '**检查时间：** %s\n\n'
            '**原文链接：** %s\n\n'
            '---\n上一条基准：[%s] %s'
        ) % (current['title'], current['date'], current['time'], current['url'],
             baseline.get('date'), baseline.get('title'))
        print('[CHANGE] 检测到公告更新，准备推送')
        send_wechat('[税务师公告监控] 新公告提醒', msg)
        save_baseline(current)
        print('[CHANGE] %s -> %s' % (baseline.get('title'), current['title']))
    else:
        print('[OK] 无变化 | [%s] %s' % (current['date'], current['title']))


if __name__ == '__main__':
    if '--once' in sys.argv:
        check_update()
    else:
        print('[START] 开始监控，间隔 %d 秒' % CHECK_INTERVAL)
        while True:
            check_update()
            time.sleep(CHECK_INTERVAL)

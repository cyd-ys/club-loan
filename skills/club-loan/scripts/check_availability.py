#!/usr/bin/env python3
"""查询物资可用性与近期占用情况（只读，不产生任何写操作）。

用法：
    export CLUB_API_BASE=http://127.0.0.1:8001/api
    export CLUB_API_TOKEN=<令牌>
    python3 check_availability.py 投影仪 音响 --days 7

令牌只从环境变量读取，不写死在脚本里，换机器照样能用。
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

BASE = os.environ.get('CLUB_API_BASE', 'http://127.0.0.1:8001/api').rstrip('/')
TOKEN = os.environ.get('CLUB_API_TOKEN', '')


def get(path: str, params: str = ''):
    url = f'{BASE}{path}{params}'
    request = urllib.request.Request(url, headers={'X-Auth-Token': TOKEN})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as error:
        if error.code == 403:
            return {'error': 'forbidden'}
        raise


def main() -> int:
    if not TOKEN:
        print('缺少 CLUB_API_TOKEN 环境变量', file=sys.stderr)
        return 2

    parser = argparse.ArgumentParser(description='查询社团物资可用性')
    parser.add_argument('keywords', nargs='+', help='物品名或别名，可传多个')
    parser.add_argument('--days', type=int, default=7, help='向前查看多少天内的占用（默认 7）')
    args = parser.parse_args()

    horizon = datetime.now(timezone.utc) + timedelta(days=args.days)

    loans = get('/loans', '?status=approved')
    conflicts_visible = not (isinstance(loans, dict) and loans.get('error') == 'forbidden')
    if not conflicts_visible:
        loans = {'loans': []}

    busy = {}
    for loan in loans.get('loans', []):
        due = datetime.fromisoformat(loan['due_at'])
        if due <= horizon:
            busy.setdefault(loan['item_id'], []).append(loan)

    for keyword in args.keywords:
        found = get('/items', '?q=' + urllib.parse.quote(keyword))
        items = found.get('items', [])
        if not items:
            print(f'[{keyword}] 没有匹配的物资')
            continue
        for item in items:
            occupied = busy.get(item['id'], [])
            line = f"[{keyword}] {item['name']}：可借 {item['available']}/{item['total']}"
            if item['status'] != 'available':
                line += '（当前停借）'
            if occupied:
                earliest = min(occupied, key=lambda x: x['due_at'])
                line += f"，{args.days} 天内有 {len(occupied)} 张单未归还，最早 {earliest['due_at'][:16].replace('T', ' ')} 到期"
            elif conflicts_visible:
                line += f"，{args.days} 天内无占用"
            print(line)

    if not conflicts_visible:
        print('\n提示：当前令牌看不到他人的借用单，占用情况需向管理员确认。', file=sys.stderr)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

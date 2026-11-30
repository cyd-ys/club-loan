"""社团物资借用 · MCP Server（stdio）

两个工具：
  query_items  只读，按关键词/别名查物资
  create_loan  写入，创建借用申请

环境变量：
  CLUB_API_BASE  后端根地址，默认 http://106.53.72.211/club/api
  CLUB_API_TOKEN 社团成员的接口令牌
"""
import os
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

BASE = os.environ.get('CLUB_API_BASE', 'http://106.53.72.211/club/api').rstrip('/')
TOKEN = os.environ.get('CLUB_API_TOKEN', '')

mcp = FastMCP('club-assets')


def _headers() -> dict[str, str]:
    return {'X-Auth-Token': TOKEN}


async def _request(method: str, path: str, **kwargs) -> tuple[int, Any]:
    async with httpx.AsyncClient(timeout=12) as client:
        response = await client.request(method, f'{BASE}{path}', headers=_headers(), **kwargs)
    try:
        return response.status_code, response.json()
    except ValueError:
        return response.status_code, {'message': response.text[:200]}


@mcp.tool()
async def query_items(keyword: str = '') -> str:
    """查询社团现有物资及可借数量。keyword 可以是物品名、别名或分类的任意片段，例如"投影机""音响""展架"；留空则列出全部物资。"""
    status, data = await _request('GET', '/items', params={'q': keyword})
    if status != 200:
        return f'查询失败（HTTP {status}）：{data.get("message", "服务异常")}。可以稍后重试，或联系器材部林晓。'

    items = data.get('items', [])
    if not items:
        return f'没有找到与「{keyword}」匹配的物资。可以换个说法，或直接问"有哪些物资可以借"。'

    lines = [f'共找到 {len(items)} 项：']
    for item in items:
        state = '可借' if item['status'] == 'available' else '停借'
        lines.append(
            f'- {item["name"]}（id={item["id"]}）：可借 {item["available"]}/{item["total"]} 件，'
            f'{state}，存放于 {item["location"] or "未标注"}'
            + (f'。备注：{item["note"]}' if item.get('note') else '')
        )
    return '\n'.join(lines)


@mcp.tool()
async def create_loan(item_id: int, quantity: int, purpose: str, due_at: str) -> str:
    """为当前用户创建一张物资借用申请（待管理员确认后生效）。item_id 来自 query_items 的结果；due_at 用 YYYY-MM-DD HH:MM 格式；quantity 为正整数。调用前请先把物品、数量、用途、归还时间复述给用户并获得明确同意。"""
    payload = {
        'item_id': item_id,
        'quantity': quantity,
        'purpose': purpose,
        'due_at': due_at,
    }
    status, data = await _request('POST', '/loans', json=payload)

    if status == 201:
        loan = data['loan']
        return (
            f'已提交借用申请：{loan["item"]} × {loan["quantity"]}，用途「{loan["purpose"]}」，'
            f'归还时间 {loan["due_at"][:16].replace("T", " ")}。'
            f'单号 {loan["id"]}，当前状态「{loan["status_text"]}」，等管理员确认后生效。'
        )
    if status == 409:
        return f'借不了：{data.get("message")}。可以少借几件，或换一件物资。'
    if status == 403:
        return '当前账号没有创建借用的权限，请确认已登录社团成员账号。'
    if status == 401:
        return '登录状态失效了，请重新登录后再试。'
    return f'提交失败（HTTP {status}）：{data.get("message", "服务异常")}。可以重试一次，或直接找器材部登记。'


if __name__ == '__main__':
    mcp.run()

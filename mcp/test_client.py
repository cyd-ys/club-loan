import asyncio
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = os.path.join(ROOT, '.venv', 'Scripts', 'python.exe')
SERVER = os.path.join(ROOT, 'server.py')

ENV = dict(os.environ)
ENV['CLUB_API_BASE'] = 'http://106.53.72.211/club/api'
ENV['CLUB_API_TOKEN'] = os.environ.get('CLUB_API_TOKEN', '3720b5822a3640ffb5bb09adee2767e5')


async def main() -> None:
    params = StdioServerParameters(command=PY, args=[SERVER], env=ENV)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            print('=== tools ===')
            for tool in tools.tools:
                print(f'- {tool.name}: {tool.description[:70]}')

            print('\n=== query_items("投影机") ===')
            result = await session.call_tool('query_items', {'keyword': '投影机'})
            print(result.content[0].text)

            print('\n=== query_items("不存在的玩意") ===')
            result = await session.call_tool('query_items', {'keyword': '不存在的玩意'})
            print(result.content[0].text)

            print('\n=== create_loan(投影仪×1) ===')
            result = await session.call_tool('create_loan', {
                'item_id': 1,
                'quantity': 1,
                'purpose': '社团招新展台',
                'due_at': '2026-11-26 20:00',
            })
            print(result.content[0].text)

            print('\n=== create_loan(超量 99 台) ===')
            result = await session.call_tool('create_loan', {
                'item_id': 1,
                'quantity': 99,
                'purpose': '测试库存上限',
                'due_at': '2026-11-26 20:00',
            })
            print(result.content[0].text)


if __name__ == '__main__':
    asyncio.run(main())

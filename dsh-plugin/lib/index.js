/**
 * 社团物资借用 · dsh 界面插件（宿主侧）
 *
 * 前端不持有任何令牌：所有数据由宿主代取，再以只读快照的形式交给界面。
 */
const API_BASE = process.env.CLUB_API_BASE || 'http://127.0.0.1:8001/api'
const TOKEN = process.env.CLUB_API_TOKEN || ''

const PROMPTS = [
  { id: 'list', title: '有哪些可借', text: '现在有哪些物资可以借？把可借数量一起告诉我。' },
  { id: 'borrow', title: '我要借东西', text: '我想借一件物资，用途是社团活动，帮我看看能不能借、怎么走流程。' },
  { id: 'mine', title: '查我的借用', text: '查一下我名下的借用单，哪些还没还、哪些快到归还时间了。' },
  { id: 'return', title: '我要归还', text: '我这周借的东西要还了，帮我对一下归还流程。' },
]

async function fetchItems() {
  const response = await fetch(`${API_BASE}/items`, {
    headers: TOKEN ? { 'X-Auth-Token': TOKEN } : {},
    signal: AbortSignal.timeout(6000),
  })
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  return response.json()
}

export const name = 'club-panel'
export const inject = ['connection']

export function apply(ctx) {
  ctx.connection.fetch.register({
    path: '/api/club-panel/catalog',
    methods: ['POST'],
    requestBody: 'buffered',
    async fetch() {
      try {
        const data = await fetchItems()
        return Response.json({
          ok: true,
          prompts: PROMPTS,
          items: (data.items || []).map((item) => ({
            id: item.id,
            name: item.name,
            available: item.available,
            total: item.total,
            status: item.status,
          })),
        })
      } catch (error) {
        return Response.json({
          ok: false,
          prompts: PROMPTS,
          items: [],
          message: '物资服务暂时连不上，可以先试着提问，或稍后刷新。',
          detail: String(error),
        })
      }
    },
  })
}

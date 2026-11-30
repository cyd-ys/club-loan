/**
 * 外观切换 · dsh 插件（宿主侧）
 *
 * 主题本身由 dsh 的 theme 服务管理，这里不重复实现，只提供一个随手可点的入口。
 * 客户端通过 ctx.get('theme') 直接调用其 setTheme()，偏好会写回 ui-theme.preference。
 */
export const name = 'theme-toggle'
export const inject = ['connection']

export function apply() {
  // 纯前端能力，宿主侧无需注册任何接口。
}

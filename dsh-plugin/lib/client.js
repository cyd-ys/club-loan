window.__ModuleLoader__.load({
  id: 'dsh-club-panel',
  factory: (require) => {
    const React = require('react')
    const h = React.createElement

    let current = { prompts: [], items: [], ok: true, message: '', loaded: false }
    const listeners = new Set()
    let started = false

    function emit(patch) {
      current = Object.assign({}, current, patch)
      listeners.forEach((fn) => {
        try { fn() } catch (err) { /* 单个订阅者异常不影响其他 */ }
      })
    }

    function load() {
      return fetch('/api/club-panel/catalog', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: '{}',
      })
        .then((res) => {
          if (!res.ok) throw new Error('HTTP ' + res.status)
          return res.json()
        })
        .then((data) => {
          emit({
            prompts: data.prompts || [],
            items: data.items || [],
            ok: data.ok !== false,
            message: data.message || '',
            loaded: true,
          })
        })
        .catch((err) => {
          emit({ ok: false, message: '界面数据加载失败，可以直接提问或刷新页面。', loaded: true, detail: String(err) })
        })
    }

    function ensure() {
      if (started) return
      started = true
      load()
    }

    function insertText(text) {
      const el = document.querySelector('[contenteditable="true"]')
      if (!el) return false
      el.focus()
      try {
        const data = new DataTransfer()
        data.setData('text/plain', text)
        el.dispatchEvent(new ClipboardEvent('paste', {
          clipboardData: data,
          bubbles: true,
          cancelable: true,
        }))
        return true
      } catch (err) {
        try {
          document.execCommand('insertText', false, text)
          return true
        } catch (err2) {
          return false
        }
      }
    }

    function useStore() {
      const [, force] = React.useState(0)
      React.useEffect(() => {
        ensure()
        const fn = () => force((n) => n + 1)
        listeners.add(fn)
        return () => listeners.delete(fn)
      }, [])
      return current
    }

    function Panel() {
      const s = useStore()
      if (!s.loaded) return null
      if (!s.ok) {
        return h('div', { className: 'cw-bar' },
          h('span', { className: 'cw-warn' }, s.message || '服务暂时不可用，可以直接提问或稍后重试。'),
        )
      }
      return h('div', { className: 'cw-wrap' },
        h('div', { className: 'cw-bar' },
          h('span', { className: 'cw-label' }, '我要做什么'),
          s.prompts.map((p) => h('button', {
            key: p.id,
            type: 'button',
            className: 'cw-chip',
            title: p.text,
            onClick: () => insertText(p.text),
          }, p.title)),
        ),
        s.items.length
          ? h('div', { className: 'cw-bar' },
            h('span', { className: 'cw-label' }, '可借物资'),
            s.items.map((item) => h('button', {
              key: item.id,
              type: 'button',
              className: 'cw-item' + (item.status === 'available' ? '' : ' cw-off'),
              title: `${item.name}：可借 ${item.available}/${item.total}`,
              onClick: () => insertText(`我想借一台${item.name}，`),
            }, item.name, h('span', { className: 'cw-num' }, ' ×' + item.available)),
          ))
          : null,
      )
    }

    const CSS = [
      '.cw-wrap{display:flex;flex-direction:column;gap:2px}',
      '.cw-bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:6px 12px;font-size:12px;line-height:1.4}',
      '.cw-label{opacity:.55;white-space:nowrap;margin-right:2px}',
      '.cw-chip{appearance:none;border:1px solid rgba(128,128,128,.45);background:transparent;color:inherit;border-radius:999px;padding:3px 12px;font-size:12px;cursor:pointer;opacity:.8;font-family:inherit}',
      '.cw-chip:hover{opacity:1;background:rgba(128,128,128,.14)}',
      '.cw-item{appearance:none;border:1px solid rgba(128,128,128,.3);background:transparent;color:inherit;border-radius:8px;padding:3px 10px;font-size:12px;cursor:pointer;opacity:.82;font-family:inherit}',
      '.cw-item:hover{opacity:1;background:rgba(128,128,128,.12)}',
      '.cw-off{opacity:.35;text-decoration:line-through}',
      '.cw-num{opacity:.6;font-variant-numeric:tabular-nums}',
      '.cw-warn{color:#d97706;font-size:12px}',
    ].join('\n')

    function installStyles() {
      if (document.getElementById('dsh-club-panel-style')) return
      const style = document.createElement('style')
      style.id = 'dsh-club-panel-style'
      style.textContent = CSS
      document.head.appendChild(style)
    }

    return {
      name: 'club-panel-client',
      inject: ['slots', 'connection'],
      apply(ctx) {
        installStyles()
        ctx.slots.inject('conversation.input.dock', () => {
          const unregister = ctx.slots.register(
            { name: 'conversation.input.dock', id: 'club-panel', order: 12 },
            Panel,
          )
          return () => unregister()
        })
      },
    }
  },
})

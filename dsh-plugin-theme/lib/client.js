window.__ModuleLoader__.load({
  id: 'dsh-theme-toggle',
  factory: (require) => {
    const React = require('react')
    const h = React.createElement

    const OPTIONS = [
      { id: 'light', label: '浅色', glyph: '○' },
      { id: 'dark', label: '深色', glyph: '●' },
      { id: 'system', label: '跟随系统', glyph: '◐' },
    ]

    function readPreference(theme) {
      try {
        const snapshot = theme.getTheme()
        return snapshot?.preference || 'system'
      } catch (err) {
        return 'system'
      }
    }

    function ThemeBar(props) {
      const theme = props.theme
      const [preference, setPreference] = React.useState(() => readPreference(theme))
      const [error, setError] = React.useState('')

      const choose = (id) => {
        try {
          theme.setTheme(id)
          setPreference(readPreference(theme))
          setError('')
        } catch (err) {
          setError('切换失败：' + String(err && err.message ? err.message : err))
        }
      }

      return h('div', { className: 'tw-bar' },
        h('span', { className: 'tw-label' }, '外观'),
        OPTIONS.map((opt) => h('button', {
          key: opt.id,
          type: 'button',
          className: 'tw-chip' + (preference === opt.id ? ' tw-on' : ''),
          title: opt.label,
          'aria-pressed': preference === opt.id,
          onClick: () => choose(opt.id),
        },
        h('span', { className: 'tw-glyph' }, opt.glyph),
        opt.label,
        )),
        error ? h('span', { className: 'tw-warn' }, error) : null,
      )
    }

    const CSS = [
      '.tw-bar{display:flex;gap:6px;align-items:center;flex-wrap:wrap;padding:4px 12px 8px;font-size:12px;line-height:1.4}',
      '.tw-label{opacity:.5;margin-right:2px;white-space:nowrap}',
      '.tw-chip{appearance:none;border:1px solid rgba(128,128,128,.4);background:transparent;color:inherit;border-radius:999px;padding:2px 10px;font-size:12px;cursor:pointer;opacity:.72;font-family:inherit;display:inline-flex;align-items:center;gap:4px}',
      '.tw-chip:hover{opacity:1;background:rgba(128,128,128,.12)}',
      '.tw-on{opacity:1;background:rgba(128,128,128,.2);border-color:rgba(128,128,128,.7);font-weight:500}',
      '.tw-glyph{font-size:10px;line-height:1}',
      '.tw-warn{color:#d97706}',
    ].join('\n')

    function installStyles() {
      if (document.getElementById('dsh-theme-toggle-style')) return
      const style = document.createElement('style')
      style.id = 'dsh-theme-toggle-style'
      style.textContent = CSS
      document.head.appendChild(style)
    }

    return {
      name: 'theme-toggle-client',
      inject: ['slots'],
      apply(ctx) {
        const theme = typeof ctx.get === 'function' ? ctx.get('theme') : undefined
        if (!theme || typeof theme.setTheme !== 'function') return

        installStyles()
        const Bar = () => h(ThemeBar, { theme })
        ctx.slots.inject('conversation.input.dock', () => {
          const unregister = ctx.slots.register(
            { name: 'conversation.input.dock', id: 'theme-toggle', order: 90 },
            Bar,
          )
          return () => unregister()
        })
      },
    }
  },
})

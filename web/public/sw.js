// 맥이 꺼져 있어도 화면이 열리게, 화면 파일만 저장해 둔다. 일정이나 대화(/api)는 저장하지 않는다
const CACHE = 'deokbae-screen'

// 처음 연 뒤 바로 맥이 꺼져도 열리게, 화면과 그 화면이 쓰는 파일을 미리 받아 둔다
self.addEventListener('install', (e) =>
  e.waitUntil(
    (async () => {
      const page = await fetch('/', { cache: 'reload' })
      const used = [...(await page.clone().text()).matchAll(/(?:src|href)="(\/[^"]+)"/g)].map((m) => m[1])
      const cache = await caches.open(CACHE)
      await cache.put('/', page)
      await cache.addAll([...new Set([...used, '/recorder-worklet.js', '/fonts/Galmuri11.woff2'])])
      await self.skipWaiting()
    })(),
  ),
)
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()))
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url)
  if (e.request.method !== 'GET' || url.origin !== location.origin || url.pathname.startsWith('/api') || url.pathname.endsWith('.apk')) return
  const key = e.request.mode === 'navigate' ? '/' : e.request
  e.respondWith(
    (async () => {
      const cache = await caches.open(CACHE)
      // 이름에 해시가 붙은 파일은 바뀌지 않으므로 저장한 것을 먼저 쓴다
      const kept = await cache.match(key)
      if (kept && url.pathname.startsWith('/assets/')) return kept
      try {
        const fresh = await fetch(e.request)
        if (fresh.ok) await cache.put(key, fresh.clone())
        // 맥이 꺼지면 Tailscale이 502로 답한다
        return fresh.status >= 502 && kept ? kept : fresh
      } catch (error) {
        if (kept) return kept
        throw error
      }
    })(),
  )
})

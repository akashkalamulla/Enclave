---
name: web-network-performance
description: Use when a web or mobile app feels slow to load or respond, when optimising page load, API latency, or real-time features, or when choosing between fetch/XHR polling, long-polling, Server-Sent Events, WebSocket, WebRTC, HTTP/1.1 vs HTTP/2 vs HTTP/3, CDNs, caching headers, compression, TLS/TCP tuning, connection reuse, or mobile radio/battery behaviour. Triggers include "why is the page slow?", "too many requests", "waterfall", "time to first byte", "should I use websockets?", "optimise for mobile networks". Based on Ilya Grigorik's High Performance Browser Networking, updated for current protocols.
---

# Web network performance lens (Ilya Grigorik, *High Performance Browser Networking*)

## Core idea

For most web applications, **latency, not bandwidth, is the bottleneck**. The speed of light and the number of round trips set a hard floor on how fast anything can load, and more bandwidth barely helps a page made of many small requests. So performance work comes down to **eliminating round trips, cutting bytes, and moving data closer to the user**, at every layer: radio, TCP, TLS, HTTP, and the application's own request patterns.

Every new connection costs round trips before any data flows: DNS lookup, TCP handshake, TLS handshake. Then TCP **slow start** limits how much data the first round trips can carry. Mobile networks add radio wake-up delays and battery cost. Reuse connections, avoid redirects and extra origins, and send less.

> **Edition note.** Your copy is the 2013 edition (HTTP/2 was still a draft, called "HTTP 2.0"). This skill follows its principles but marks where current practice differs: HTTP/2 is standard, **HTTP/3 over QUIC** is widely deployed, **TLS 1.3** cuts the handshake to one round trip, **HTTP/2 server push is effectively dead** (use preload and 103 Early Hints), `fetch()` has replaced most XHR use, Brotli is common, and **Core Web Vitals** (LCP, INP, CLS) are the standard user-centric metrics. Check the latest browser and server docs for anything version-sensitive.

## Choose a mode

| The user wants to… | Mode |
|---|---|
| Design delivery, APIs, real-time transport for a new app | **Design** |
| Find why an app/page/API is slow over the network | **Review** |
| Speed it up | **Fix** |

---

## Mode 1 — Design

1. **Set budgets and measure from day one.** Pick user-centric targets (e.g., LCP < 2.5 s, INP < 200 ms on a mid-range phone over 4G) and a page-weight/request budget. Collect **real-user monitoring** (Navigation Timing, Resource Timing, User Timing, web-vitals) plus synthetic tests from realistic locations and networks. Link performance metrics to business metrics.
2. **Count round trips on the critical path.** Sketch the waterfall for first load: DNS → TCP → TLS → HTML → critical CSS/JS → data API calls → images. Each serial dependency is a round trip; on mobile, a round trip can be 100–300+ ms.
3. **Choose origins and protocol.** Serve over HTTP/2 or HTTP/3 from as few origins as practical; terminate TLS at a CDN/edge close to users; enable TLS 1.3 and session resumption.
4. **Design APIs for latency.** Fewer, coarser requests for critical data (aggregate on the server or at a BFF); parallel rather than sequential calls; avoid request chains where request B needs request A's result; paginate large payloads; compress.
5. **Design caching up front.** Fingerprinted static assets with long-lived `Cache-Control: public, max-age=31536000, immutable`; HTML and API responses with explicit freshness and validators (`ETag`/`Last-Modified`); CDN caching rules; service worker for offline/repeat visits if appropriate.
6. **Pick the right transport for real-time needs:**

| Need | Choose | Why |
|---|---|---|
| Ordinary request/response | `fetch` over HTTP/2/3 | Multiplexed, cacheable, simplest |
| Server → client updates, text, one direction | **Server-Sent Events** | Auto-reconnect, last-event-ID resume, plain HTTP, multiplexes well over HTTP/2 |
| Bidirectional, low-latency messages (chat, collaboration, games) | **WebSocket** | Full duplex, low framing overhead; you own reconnection, heartbeats, back pressure, message ordering and auth |
| Peer-to-peer audio/video/data, lowest latency | **WebRTC** | UDP-based, NAT traversal (ICE/STUN/TURN), configurable reliability for data channels |
| Infrequent updates | Polling with long intervals, or push notifications | Cheapest when updates are rare; aggressive polling wastes battery and server capacity |

7. **Design for mobile radios.** Waking the radio costs latency and battery, and the radio stays in a high-power state for seconds after each transfer. Batch requests, defer non-critical traffic (analytics beacons), avoid periodic polling, prefer push, prefetch on Wi-Fi, and handle offline and flaky networks (retry with backoff, request timeouts, idempotent operations).
8. **Plan server transport tuning:** a recent kernel, initial congestion window of 10 segments, slow-start-after-idle disabled for long-lived connections, keep-alive, TLS record sizes that fit the first packets, a short certificate chain, OCSP stapling, HSTS.

**Design output:** performance budget and metrics; critical-path waterfall with round-trip count; origin/CDN/protocol plan; caching policy table (resource type → headers); transport choice for each real-time feature; mobile strategy.

---

## Mode 2 — Review

### Procedure

1. **Get a waterfall.** Use browser DevTools (Network panel with throttling to "Fast 4G"/"Slow 4G"), WebPageTest, Lighthouse, or a HAR file from the user. For APIs, time each phase with `curl -w` (see `references/checklist.md`).
2. **Read it for round trips first, bytes second:** DNS, connect and TLS time per origin; redirects; serial request chains; requests blocked behind render-blocking CSS/JS; idle gaps.
3. **Check protocol and transport:** HTTP version per origin (look at the Protocol column), connection reuse, TLS version and resumption, compression, cache headers.
4. **Read the client code** for request patterns: sequential `await` chains, polling intervals, N+1 API calls in loops, missing timeouts, WebSocket reconnect without backoff, duplicate fetches.
5. **Rank by critical-path impact.** Anything delaying first render or the main interaction beats total-bytes savings below the fold.

### What to flag

| Finding | Why it hurts | Typical fix |
|---|---|---|
| Sequential dependent requests (waterfall chains) | Each adds a full round trip | Parallelise; aggregate server-side; embed critical data in HTML; preload |
| Redirect chains (http→https→www→/home) | Each costs a round trip, possibly a new connection | Link to the final URL; HSTS preload |
| Many origins / domain sharding under HTTP/2+ | Extra DNS+TCP+TLS; defeats multiplexing and prioritisation | Consolidate origins (or ensure connection coalescing) |
| HTTP/1.1-era hacks under HTTP/2 (spriting, heavy concatenation, inlining big assets) | Hurts caching granularity and prioritisation | Ship smaller cacheable resources; keep inlining to critical CSS |
| No keep-alive / new connection per request | Repeated handshakes and slow start | Reuse connections; shared HTTP clients |
| Missing compression | More bytes, more round trips under slow start | gzip/Brotli for text; never compress already-compressed formats |
| Missing/weak cache headers | Repeat visitors re-download | Fingerprint + immutable; validators for HTML/API |
| Large cookies on every request | Bytes on every request upstream | Trim cookies; cookieless static origin (HTTP/1.1) or rely on header compression (HTTP/2/3) |
| Render-blocking scripts/CSS | Delays first paint | `defer`/`async`, critical CSS inline, preload key resources |
| Aggressive polling (≤ a few seconds) | Server load; radio never sleeps on mobile | SSE/WebSocket push, or back off when idle and in background tabs |
| Chatty APIs (N+1 calls per screen) | Round trips multiply | Batch endpoints, GraphQL/BFF aggregation, include related data |
| No request timeouts / no retry backoff on client | Hangs on flaky networks; retry storms | AbortController timeouts; exponential backoff with jitter |
| WebSocket without heartbeat/reconnect/back pressure | Silent dead connections, message loss | Ping/pong, reconnect with backoff, resume tokens, bounded send buffers |
| TLS: no resumption, long chain, no OCSP stapling, old TLS | Extra round trips and bytes on every new connection | TLS 1.3, resumption, trimmed chain, stapling, HSTS |
| Server far from users, no CDN | High RTT on everything | CDN/edge for static and cacheable content; edge TLS termination |
| Uncompressed/oversized images and fonts | Bytes on the critical path | Modern formats (AVIF/WebP), responsive sizes, `font-display`, subset fonts |

### Report format

```
### [HIGH] Dashboard loads data in a 3-step sequential chain
- Where: frontend/api.ts:1-6 (loadDashboard)
- Evidence: three awaited fetches in sequence; at 150 ms RTT that's ≥450 ms before render, plus server time
- Why it matters: the dashboard is the landing page; this sits on the critical path for every user
- Fix: issue the requests in parallel with Promise.all, or expose one /api/dashboard endpoint that aggregates
  server-side (one round trip). Effort: S
```

---

## Mode 3 — Fix

Apply roughly in order of payoff:

1. **Remove round trips:** kill redirects, parallelise or merge dependent requests, consolidate origins, `preconnect` to unavoidable third-party origins, `preload` critical late-discovered resources, use 103 Early Hints if your stack supports it.
2. **Reuse connections:** keep-alive everywhere; shared HTTP clients on servers; HTTP/2/3 multiplexing.
3. **Cut bytes:** compression, minification, modern image formats, code splitting, removing unused JS/CSS, trimming cookies.
4. **Cache aggressively and correctly:** fingerprinted immutable assets, validators, CDN, service worker.
5. **Move closer:** CDN/edge for static and cacheable responses; TLS termination at the edge.
6. **Tune transport:** TLS 1.3 + resumption, OCSP stapling, short certificate chain, HSTS; server initcwnd 10 and slow-start-after-idle off; enable HTTP/3 where the CDN supports it.
7. **Fix real-time transport:** replace short polling with SSE or WebSocket; add heartbeats, reconnection with backoff and jitter, and resume support.
8. **Mobile:** batch and defer background traffic, coalesce beacons (`navigator.sendBeacon`), avoid polling, respect offline and background states.
9. **Verify** with the same waterfall/RUM measurements, and report the before/after numbers.

### Example: sequential → parallel with timeouts (TypeScript)

```ts
const withTimeout = (ms: number) => AbortSignal.timeout(ms);   // modern browsers and Node 18+

export async function loadDashboard(userId: string) {
  const get = (url: string) => fetch(url, { signal: withTimeout(5000) }).then(r => {
    if (!r.ok) throw new Error(`${url} → ${r.status}`);
    return r.json();
  });
  // One round trip of wall-clock time instead of three
  const [user, orders, recs] = await Promise.all([
    get(`/api/users/${userId}`),
    get(`/api/orders?user=${userId}`),
    get(`/api/recommendations?user=${userId}`).catch(() => []),   // non-critical: degrade gracefully
  ]);
  return { user, orders, recs };
}
```
Better still, if this is the landing view: one `/api/dashboard` endpoint, or embed the initial data in the HTML response.

## Reference files

- `references/protocols.md` — latency anatomy, TCP (handshake, slow start, congestion, head-of-line blocking), UDP and NAT, TLS (handshakes, resumption, record size, certificates, OCSP, HSTS), wireless and mobile radio behaviour, HTTP/1.1, HTTP/2 and HTTP/3 with modern updates.
- `references/browser-apis.md` — browser networking (connection management, socket pools, resource priorities), XHR/fetch, SSE, WebSocket and WebRTC: when to use each, pitfalls, and implementation checklists.
- `references/checklist.md` — the condensed optimisation checklist by layer, and measurement commands (curl timing, DevTools, WebPageTest, RUM APIs).

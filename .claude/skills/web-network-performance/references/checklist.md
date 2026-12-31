# Optimisation checklist and measurement

## Measure first
- **Real-user monitoring**: Navigation Timing (DNS, connect, TLS, TTFB, DOM events), Resource Timing (per resource; needs `Timing-Allow-Origin` for cross-origin), User Timing (your own marks), ▲ `web-vitals` library for LCP/INP/CLS, ▲ `PerformanceObserver` for long tasks.
- **Synthetic**: WebPageTest (real devices/locations, filmstrip, waterfall, connection view), Lighthouse, DevTools Network panel with throttling. Always test on throttled mobile profiles, not office Wi-Fi.
- **API timing from a shell:**
  ```bash
  curl -so /dev/null -w 'dns=%{time_namelookup} connect=%{time_connect} tls=%{time_appconnect} ttfb=%{time_starttransfer} total=%{time_total} http=%{http_version} size=%{size_download}\n' https://example.com/api/thing
  curl -sI --compressed https://example.com/app.js | grep -iE 'cache-control|etag|content-encoding|alt-svc|strict-transport'
  ```
- **TLS inspection**: `openssl s_client -connect host:443 -servername host -status` (chain, OCSP stapling, protocol), or an online scanner such as the Qualys SSL Server Test.
- Link metrics to business outcomes (conversion, engagement), and track percentiles, not averages.

## By layer

**Physical / distance**
- [ ] CDN or edge for static and cacheable content; edge TLS termination
- [ ] Origin servers in the regions where users are

**TCP**
- [ ] Recent kernel; initcwnd 10; slow-start-after-idle off; window scaling on
- [ ] Keep-alive and connection reuse (server and client side; shared HTTP clients)

**TLS**
- [ ] TLS 1.3 enabled ▲; session resumption with shared ticket keys
- [ ] Short chain (no root), ECDSA where possible ▲; OCSP stapling; HSTS (+ preload)
- [ ] Dynamic or small initial record size; TLS compression off

**HTTP**
- [ ] HTTP/2 enabled; HTTP/3 advertised via Alt-Svc ▲
- [ ] No redirect chains; canonical URLs in links
- [ ] Origins consolidated; no domain sharding under HTTP/2/3
- [ ] gzip/Brotli ▲ for text; no double compression
- [ ] Cache-Control on every response; fingerprinted assets `immutable`; ETag/Last-Modified for revalidation
- [ ] Small cookies; static assets without cookies where possible
- [ ] Server push off ▲; preload / 103 Early Hints ▲ for critical late-discovered resources
- [ ] CORS preflights cached (`Access-Control-Max-Age`) or avoided for simple requests

**Application**
- [ ] Critical path minimal: few render-blocking resources; critical CSS inline; `defer` scripts
- [ ] No serial request chains for first render; parallel fetches; aggregated endpoints for landing views
- [ ] Requests have timeouts and cancellation; retries with backoff + jitter for idempotent calls only
- [ ] Images: right size, modern formats, lazy-load below the fold; fonts subset with `font-display`
- [ ] JS: code-split, tree-shaken, no unused polyfills; third-party scripts audited and loaded async
- [ ] Real-time: SSE/WebSocket instead of short polling; heartbeats; reconnect with backoff; resume

**Mobile**
- [ ] Batch and defer non-critical requests; `sendBeacon` for analytics
- [ ] No periodic polling in background; use push notifications where available
- [ ] Offline/flaky handling (service worker, retry queue)
- [ ] Prefetch large content on Wi-Fi; adapt quality to measured bandwidth

## Quick wins (typical order)
1. Remove redirects and serial request chains on the landing page.
2. Turn on compression and correct caching headers.
3. Put static content on a CDN; enable HTTP/2 (and HTTP/3).
4. Enable TLS 1.3, resumption, OCSP stapling and HSTS.
5. Defer non-critical JS; preload the LCP image and critical fonts.
6. Replace polling with push; add timeouts and backoff.

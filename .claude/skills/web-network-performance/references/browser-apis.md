# Browser networking and APIs (paraphrased, with modern updates marked ▲)

## What the browser does for you
- **Connection management**: socket pools per origin (≈6 for HTTP/1.1); connection reuse; one connection per origin for HTTP/2/3.
- **Resource prioritisation**: HTML, CSS and synchronous JS are high priority; images lower. ▲ `fetchpriority` attribute and Priority Hints let you adjust.
- **Speculative optimisations**: DNS pre-resolve, TCP pre-connect, prefetching and prerendering. You can hint: `dns-prefetch`, `preconnect`, `preload`, `prefetch`, ▲ `modulepreload`, Speculation Rules for prerendering.
- **Security sandbox**: same-origin policy, CORS (preflight requests cost a round trip; cache preflights with `Access-Control-Max-Age`), mixed-content blocking.
- **Caching**: HTTP cache semantics (`Cache-Control`, validators), ▲ plus the Cache API via service workers.

## XMLHttpRequest / fetch
- ▲ `fetch()` is the modern API (promise-based, streams, `AbortController`/`AbortSignal.timeout` for cancellation and timeouts). XHR is still needed only for upload progress events in some setups.
- **Polling vs long-polling**: short polling wastes requests and battery when updates are rare and adds latency up to the poll interval when they're frequent. Long-polling holds a request open until data arrives, but each message still costs a new request and headers. Prefer SSE or WebSocket for real push.
- Streaming responses: ▲ `fetch` with `ReadableStream` lets you process data incrementally.
- Always set timeouts (fetch has none by default) and handle aborts.

## Server-Sent Events (EventSource)
- One-way server→client text event stream over plain HTTP. Built-in **automatic reconnection** and **`Last-Event-ID`** resume; custom event types; simple server implementation.
- Limits: UTF-8 text only (encode binary); one direction (use regular requests for client→server). Under HTTP/1.1, each stream holds one of the ~6 connections per origin; ▲ under HTTP/2/3 it multiplexes cleanly.
- Intermediaries can buffer streams: disable proxy buffering, send periodic comments as heartbeats, set `Cache-Control: no-cache`.
- Good fit: notifications, live feeds, dashboards, progress updates.

## WebSocket
- Full-duplex, message-oriented, low per-message overhead after an HTTP Upgrade handshake.
- You must build: **reconnection** with backoff + jitter; **heartbeats** (ping/pong) to detect dead connections through NATs/proxies; **resume/replay** (sequence numbers, server-side buffer); **authentication** (token at connect, re-auth on expiry); **back pressure** (check `bufferedAmount`, bounded queues server-side); **message framing/versioning** (your own subprotocol); **ordering and delivery guarantees** at the app level.
- Not cacheable; bypasses HTTP semantics (no CDN caching, harder load balancing; needs sticky or connection-aware LBs).
- Binary data supported (ArrayBuffer/Blob). Compression via the permessage-deflate extension (CPU cost; beware compressing secrets alongside attacker-controlled data).
- Use TLS (`wss://`) to avoid broken intermediaries.
- Good fit: chat, collaborative editing, multiplayer, trading UIs, anything needing low-latency bidirectional messages.

## WebRTC
- Peer-to-peer audio, video and arbitrary data over UDP, with mandatory encryption (DTLS, SRTP).
- Needs **signalling** (your own channel, e.g., WebSocket) to exchange session descriptions (SDP) and ICE candidates; **STUN** to discover public addresses; **TURN** relays when direct paths fail (budget for TURN bandwidth).
- **DataChannel** (SCTP over DTLS): configurable ordered/unordered and reliable/partially reliable delivery, good for game state and low-latency messaging.
- Media adapts to bandwidth (congestion control); consider SFUs for multi-party calls instead of a full mesh.
- ▲ For client–server low-latency streams without P2P, **WebTransport** (over HTTP/3) is emerging.

## Choosing quickly
1. Need caching, simplicity, request/response? → `fetch` over HTTP/2/3.
2. Server pushes updates, client rarely sends? → SSE.
3. Frequent messages both ways, low latency? → WebSocket.
4. Peer-to-peer media or lowest latency with unreliable delivery? → WebRTC.
5. Updates are rare and freshness isn't critical? → Polling with a long, adaptive interval, or mobile push notifications.

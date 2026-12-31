# Protocols and networks (paraphrased, with modern updates marked ▲)

## Latency anatomy
- Components: **propagation** (distance ÷ signal speed; light in fibre is roughly a third slower than in a vacuum), **transmission** (size ÷ link rate), **processing** (routers, packet inspection), **queuing** (buffers; bufferbloat).
- The **last mile** (ISP, home Wi-Fi, mobile radio) often dominates.
- Bandwidth keeps improving; latency is bound by physics. Below a few Mbps, page load time improves with bandwidth; beyond that, almost only lower latency helps.
- Humans perceive ~100 ms as instant, ~1 s as a flow interruption, ~10 s as task abandonment.

## TCP
- **Three-way handshake**: one full round trip before any application data. ▲ TCP Fast Open exists but saw little deployment; HTTP/3 (QUIC) sidesteps the problem.
- **Flow control**: receiver window (rwnd); enable window scaling so windows can exceed 64 KB.
- **Slow start**: the congestion window (cwnd) starts small and roughly doubles each round trip. With initcwnd 10 (~14 KB), the first round trip carries little. Small responses still pay several round trips; new connections are expensive.
- **Slow-start restart**: after idle, cwnd resets. Disable for long-lived connections (`net.ipv4.tcp_slow_start_after_idle=0`).
- **Congestion avoidance**: packet loss halves cwnd. ▲ Modern algorithms (CUBIC default, BBR increasingly) change the details, not the principle.
- **Bandwidth-delay product**: the max in-flight data = bandwidth × RTT; windows must be big enough to fill the pipe.
- **Head-of-line blocking**: TCP delivers in order, so one lost packet stalls everything behind it, which hurts multiplexed protocols (HTTP/2) on lossy links. ▲ QUIC fixes this per stream.
- **Server tuning checklist** (from the book): up-to-date kernel; initcwnd = 10; disable slow-start after idle; window scaling on; eliminate redundant transfers; compress; position servers near users; reuse connections.

## UDP and NAT
- UDP has no handshake, no ordering, no retransmission, no congestion control. The application must provide what it needs (or use a protocol on top, like QUIC or WebRTC's SCTP/DTLS stack).
- **NAT** translation tables expire idle UDP mappings quickly; long-lived UDP flows need keep-alives. Traversal needs STUN (discover the public address), TURN (relay when direct fails), and ICE (try candidates).

## TLS
- Adds encryption, authentication and integrity.
- **Handshake cost**: ▲ TLS 1.2 full handshake = 2 extra round trips (1 with False Start); **TLS 1.3 = 1 round trip**, with optional 0-RTT resumption (0-RTT data is replayable, so only for idempotent requests).
- **Session resumption**: session IDs/tickets (▲ PSK in TLS 1.3) skip the full handshake; monitor resumption hit rates; share ticket keys across servers behind a load balancer and rotate them.
- **ALPN** negotiates HTTP/2 or HTTP/3 within the handshake (▲ NPN, mentioned in the book, is obsolete).
- **Certificate chain**: keep it short and don't include the root; a chain that overflows the initial congestion window costs an extra round trip. ▲ ECDSA certificates are smaller than RSA.
- **OCSP stapling**: the server includes revocation status so the client doesn't make a blocking request.
- **HSTS**: tells browsers to go straight to HTTPS, eliminating the http→https redirect (preload list for first visits).
- **Record size**: large records delay first bytes until the whole record arrives; start small (~1 packet) and grow, or let the server adapt dynamically.
- **TLS compression**: disable (CRIME attack).
- **SNI**: required for multiple certificates on one IP.
- **Terminate TLS close to the user** (CDN/edge) to cut handshake RTTs.
- Checklist (from the book): best TCP config; up-to-date TLS libraries; session caching and stateless resumption; monitor hit rates; terminate near users; record size fits a TCP segment initially; chain doesn't overflow initcwnd; minimal chain; no TLS compression; SNI; OCSP stapling; HSTS. ▲ Add: TLS 1.3, modern cipher suites, ECDSA certs, HTTP/3 advertisement (`Alt-Svc`).

## Wireless and mobile
- **Wi-Fi**: shared medium, contention, variable latency and bandwidth; don't assume a stable or unmetered link; adapt to measured throughput (adaptive bitrate).
- **Mobile radio (RRC) states**: idle → connected (high power). Promotion from idle adds noticeable latency (tens to hundreds of ms on 4G, more on older networks), and the radio lingers in a high-power state for seconds after the last packet (tail time). Many small transfers spread over time are the most battery-expensive pattern.
- **Core network latency** varies by carrier and generation; plan for high and variable RTT.
- **Optimising for mobile** (from the book's chapter): preserve battery; eliminate periodic and inefficient data transfers; anticipate network latency overhead; design for variable availability; burst your data then return to idle; offload to Wi-Fi where possible; apply protocol and application best practices.

## HTTP/1.x
- One outstanding request per connection (pipelining is impractical), so browsers open ~6 connections per origin.
- Workarounds of the era: domain sharding, concatenation, sprites, inlining. ▲ Under HTTP/2/3 these mostly hurt (lost caching granularity, extra connections, broken prioritisation). Keep only small critical-CSS inlining.
- Evergreen practices that still apply: fewer DNS lookups, fewer HTTP requests (especially on the critical path), use a CDN, cache headers (Expires/Cache-Control), compress text, avoid redirects; keep-alive; measure.
- Header overhead: cookies ride on every request; keep them small.

## HTTP/2 (▲ RFC 7540, now RFC 9113)
- Binary framing; many streams multiplexed over one connection; stream prioritisation (▲ the original priority tree was replaced by simpler "extensible priorities", RFC 9218); header compression (HPACK); flow control per stream.
- One connection per origin, so connection reuse and coalescing matter. Fewer origins is better.
- **Server push**: ▲ deprecated in practice (removed from Chrome; rarely beneficial). Use `<link rel=preload>` and **103 Early Hints** instead.
- Still suffers TCP head-of-line blocking on lossy networks.

## HTTP/3 and QUIC (▲ beyond the book; RFC 9000/9114)
- Runs over UDP with built-in TLS 1.3; 1-RTT new connections, 0-RTT resumption.
- Independent streams, so no transport-level head-of-line blocking between streams.
- Connection migration across network changes (Wi-Fi ↔ cellular) using connection IDs.
- Advertised via `Alt-Svc` or DNS HTTPS records; falls back to HTTP/2 when UDP is blocked.
- Most CDNs support it; enabling it is usually a configuration switch.

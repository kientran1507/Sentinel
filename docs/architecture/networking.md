# Networking

Sentinel opens no inbound HTTP listener or fixed application service port.

| Path | Network use |
| --- | --- |
| ICMP discovery | System ping to selected addresses |
| ARP discovery | Scapy raw packets on the local link |
| Hostname enrichment | PTR, Windows NetBIOS, mDNS; no implemented LLMNR reverse query |
| ZTE collection | Requests to `ZTE_ROUTER_URL` |
| Discord notifications/commands | Outbound webhook HTTPS, Gateway, application-command API |
| Telegram notifications/commands | Outbound Bot API HTTPS and `getUpdates` long polling |
| PostgreSQL | Outbound database connection when selected |

ARP needs packet access and cannot discover across routers; Windows may require a suitable packet-capture driver. ICMP can be blocked. Hostname enrichment is opt-in. SQLite needs no database network service.

Both integrated startup and device refresh verify HTTPS certificates and router hostnames by default.
Set `ZTE_CA_FILE` to a PEM trust file and use the hostname on the certificate. Plain HTTP remains supported.
Existing self-signed deployments should configure trust before upgrading. Explicit `ZTE_VERIFY_TLS=false`
preserves the old insecure HTTPS behavior when needed. A configured CA requires verification.

Only one Telegram polling consumer should use a token. Discord/Telegram adapters share the monitoring process and normally work behind NAT. There is no REST ingress, reverse-proxy configuration, traffic forwarding, IDS, or firewall enforcement in this implementation.

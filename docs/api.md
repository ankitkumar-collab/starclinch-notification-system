# API documentation

The only implemented endpoint is `GET /api/health/`, which returns `{"status":"ok"}`. Notification management and event APIs are not implemented yet.

## Planned API areas

- Trigger and channel-template management for administrators.
- Template enable/disable and test-send operations.
- Login/logout event intake from website flows.
- Browser push subscription registration.
- Delivery results that distinguish delivered, failed, and not configured states.

Exact routes, request/response schemas, authentication, permissions, and error formats will be documented here when those endpoints are implemented. No provider delivery is simulated by this scaffold.

## Data model

The database relationships and deletion behavior are documented in [architecture.md](architecture.md). Template variable mappings use flat JSON objects whose values are validated dotted field paths; provider response JSON is sanitized before ORM persistence.

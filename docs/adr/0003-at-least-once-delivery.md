# ADR 0003: At-least-once delivery to Telegram

## Status

Accepted

## Context

Telegram Bot API has no idempotency key for `sendMessage` / `sendPhoto`.
When a POST read-times-out or the TCP connection drops after the request left
the client, the bot cannot know whether Telegram already accepted the message.

Automatic retries therefore risk duplicate channel posts. Silent data loss
(skipping the retry) is worse for a news publisher than an occasional
duplicate.

Bot API also provides **no reliable way to confirm** that a channel post was
accepted: bots do not receive their own channel messages via `getUpdates`, so
any confirmation probe is almost always a false negative.

## Decision

- Delivery semantics are **at-least-once**.
- POST `requests.ReadTimeout` / mid-send abort (`ChunkedEncodingError`,
  urllib3 `ProtocolError`) raise `SendUncertainError` (`retryable=True`,
  `uncertain=True`).
- POST `ConnectTimeout` and pre-send `ConnectionError` (DNS / refused) raise
  `TransientError` — no bytes reached Telegram.
- Explicit 5xx and GET timeouts stay `TransientError`.
- Queue status `unknown` allows **one** automatic retry, then
  `needs_manual_review`. Confirmation via Bot API is impossible; the worker
  logs `WARNING … possible duplicate` and resends once.
- `needs_manual_review` exists precisely because the Bot API cannot prove
  delivery after an uncertain POST; operators must triage channel history.
- Long messages are split into **one queue item per part** so a mid-thread
  failure does not resend earlier parts. `reconcile_parts()` repairs
  `waiting_part` stalls after crash between `mark_published` and
  `activate_next_part`.

## Consequences

- Residual duplicate risk on POST read-timeout is accepted and documented.
- Operators triage `needs_manual_review` rows: compare channel history with
  `payload_json` / `message_id`, delete the duplicate if present, then either
  mark published manually or re-queue a single part.
- HTTPAdapter retries remain GET-only; the queue is the only POST retry layer.
- Lifetime `total_attempts` / `max_total_attempts` caps manual `drain_retries`
  loops.

## Cooperative shutdown (SIGINT / SIGTERM)

When the process runs in `--loop` (or a single long run), the first SIGINT or
SIGTERM sets a cooperative shutdown flag so the current pipeline item and queue
job can finish before exit. A **second** signal within 10 seconds forces an
immediate exit (code 130).

If a second signal arrives **after** that 10-second window has elapsed, it is
treated as a **fresh first signal**: it restarts the grace window but does
**not** force an immediate exit. This is deliberate — an accidental double
Ctrl+C minutes apart should not kill a process that is already shutting down
cleanly or sitting idle between cycles.

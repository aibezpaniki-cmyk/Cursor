# ADR 0003: At-least-once delivery to Telegram

## Status

Accepted

## Context

Telegram Bot API has no idempotency key for `sendMessage` / `sendPhoto`.
When a POST times out or the TCP connection drops after the request left the
client, the bot cannot know whether Telegram already accepted the message.

Automatic retries therefore risk duplicate channel posts. Silent data loss
(skipping the retry) is worse for a news publisher than an occasional
duplicate.

## Decision

- Delivery semantics are **at-least-once**.
- POST `requests.Timeout` / connection abort raise `SendUncertainError`
  (`retryable=True`, `uncertain=True`). Explicit 5xx and GET timeouts stay
  `TransientError`.
- Queue status `unknown` allows **one** automatic retry. Before that retry the
  worker attempts best-effort confirmation via `getUpdates` / last known
  `message_id`. If confirmation is impossible it logs
  `WARNING … possible duplicate` and resends.
- After the second uncertain failure the job moves to `needs_manual_review`
  and is never auto-retried (`drain_retries` skips it).
- Long messages are split into **one queue item per part** so a mid-thread
  failure does not resend earlier parts.

## Consequences

- Residual duplicate risk on POST timeout is accepted and documented.
- Operators triage `needs_manual_review` rows: compare channel history with
  `payload_json` / `message_id`, delete the duplicate if present, then either
  mark published manually or re-queue a single part.
- HTTPAdapter retries remain GET-only; the queue is the only POST retry layer.

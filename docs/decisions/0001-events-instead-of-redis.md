# 1. Rebuild calls from events, without Redis

Status: accepted, 31 December 2026

## Context

A call must survive a server restart. Twilio suggests a shared cache such as Redis for this. We also store every call as an append-only list of events, because the reveal and the evidence depend on it.

## Decision

Postgres holds the events, and it is the only store. When Conversation Relay reconnects, the server loads that call's events and rebuilds the state from them. Tests and the simulator use an in-memory store with the same interface.

## Why

- Two copies of a call's state can disagree. One cannot.
- Replaying events is already how we prove that the same questions cause the same damage.
- One less service to run, pay for and keep awake during judging.

## Cost

Each event is written before its effect is sent, which adds a database write to every turn. We measure it. If the write adds more than 20 ms at the median, we revisit this.

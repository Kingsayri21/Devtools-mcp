# Observability

## Structured logging
Services emit JSON log lines with a request id, user id, and severity. Avoid free-form strings and never log secrets or full request bodies.

## Metrics and dashboards
Every service exports latency histograms, error counts and saturation gauges to Prometheus. Standard Grafana dashboards are generated from a shared template.

## Distributed tracing
Trace context is propagated through HTTP headers so a single customer request can be followed across every service it touches. Sampling is set to five percent in production.

## Alert thresholds
Pages fire when the error rate stays above two percent for five minutes or when p99 latency exceeds one second for ten minutes. Lower-priority warnings go to chat.

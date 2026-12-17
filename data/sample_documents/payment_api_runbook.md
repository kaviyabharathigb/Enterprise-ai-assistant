# Northstar Payments API Runbook

This is synthetic demonstration documentation for the fictional Northstar SaaS company.

## HTTP 503 from the payment API

A 503 response means the payment API or one of its upstream dependencies could not handle the request at that time. The response alone does not identify the failing component. Treat the root cause as unconfirmed until logs and dependency health checks support it.

For idempotent payment status reads, retry a temporary 503 with bounded exponential backoff and jitter. Respect `Retry-After` when the upstream provides it. Do not automatically repeat a payment submission unless the request uses the documented idempotency key.

Stop after the configured retry limit. Check the payment gateway health endpoint, compare timestamps across API gateway and worker logs, and review the incident timeline before changing retry policy. Repeated failures may justify evaluating a circuit breaker and an alert on the 5xx rate.

## Incident reporting

An incident report should separate observed facts from hypotheses. Include the affected endpoint, time window, response codes, relevant log excerpts, checks performed, customer impact if known, and follow-up actions. Do not state that service is restored until a health check or successful request confirms recovery.

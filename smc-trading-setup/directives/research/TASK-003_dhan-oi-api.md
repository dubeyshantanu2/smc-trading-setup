# Research Note — Dhan Option Chain API Integration
**Task ID:** TASK-003
**Date:** 2026-03-18
**Researcher:** Research & Creativity Agent

## Problem Context
We need to fetch Open Interest (OI) data for a specific symbol using Dhan's Option Chain v2 API and present it to the user. The Dhan API has a strict 1 request per 3 seconds rate limit for this endpoint.

## Option A: Using the official `dhanhq` Python SDK
**Summary:** Dhan provides an official Python SDK (`dhanhq`) that wraps its REST API. We can check if `dhanhq` supports the v2 Option Chain endpoint.
**Pros:** 
- Handles underlying authentication headers nicely.
- Less boilerplate code to maintain.
- Official support and updates.
**Cons:** 
- Documentation might lag behind the REST API or the v2 endpoints might not be fully implemented in the current SDK version.
**Source:** https://pypi.org/project/dhanhq/

## Option B: Standard Python `requests` Library (Direct API calls)
**Summary:** Build a custom API client using `requests` specifically for the `https://api.dhan.co/v2/optionchain` endpoints as documented.
**Pros:**
- Full control over the request/response cycle.
- Exact match with the provided v2 API documentation.
- No dependency on third-party wrapper libraries which might be outdated.
**Cons:**
- Requires writing boilerplate for headers, authentication, and error handling.

## Option C: Asynchronous Fetching with `aiohttp` or `httpx`
**Summary:** Use async libraries to fetch data without blocking the main thread (useful for web UI or a live dashboard).
**Pros:**
- Prevents UI freezes if the script has a GUI or serves web requests.
**Cons:**
- Overkill for a simple CLI script.
- Rate limit is strictly 1 req/3s, so asynchronous batching won't speed up data retrieval from this specific endpoint.

## Recommendation
Since the v2 option chain endpoint seems specific, my primary recommendation is to use **Option B (Direct API calls with `requests`)** or a lightweight class wrapper for it. This ensures exact compatibility with the provided docs. Furthermore, we must implement a deliberate throttling/rate-limiting mechanism (such as `time.sleep(3)` after each call or a token bucket) to ensure we respect the strict 1 request / 3 seconds limit to avoid bans or 429 Too Many Requests errors.

## Sources
- Dhan Option Chain v2 API Docs: https://dhanhq.co/docs/v2/option-chain/

# Problem Brief — TASK-003
**Date:** 2026-03-18
**Status:** clarified

## Problem Statement (Original)
using dhan api https://dhanhq.co/docs/v2/option-chain/ i want to create a system which gives me OI data for the symbol i select. give me cli output openclaw will read it, probably we can use supabse. an .env file will have token and other details. Regarding rate limit, let the code refresh data every 1 min. Error handeling should be there.

## Problem Statement (Simplified)
Create a Python CLI script to continuously fetch Open Interest (OI) data for a user-selected symbol from the Dhan Option Chain API every 1 minute. The script will output structured data to stdout for consumption by OpenClaw.

## What We Know
- The data source is the Dhan v2 API option chain endpoint (`https://api.dhan.co/v2/optionchain`).
- The API requires `UnderlyingScrip`, `UnderlyingSeg`, and `Expiry` parameters.
- There is a strict rate limit of 1 request per 3 seconds. The script will pull data every 1 minute.
- Credentials (access token, client ID) will be injected via an `.env` file.
- Strict error handling must be implemented.
- Output will be to CLI.

## What We Don't Know (Assumptions to Validate)
- Supabase integration is deferred for later ("lets discuss this later"). We will focus solely on retrieving and printing the data for now.

## Edge Cases Identified
- **Network Issues:** The API request might fail due to timeout or Dhan API downtime. Handled by robust try-except blocks and retries.
- **Rate Limiting:** Safe natively via the 1-minute refresh interval.
- **Invalid Symbols or Expiries:** The selected symbol might not have active options, or the expiry date might be incorrect. Handled by verifying the `expirylist` endpoint.

## Contradictions Found
- None.

## Clarifying Questions (max 3)
*Answers received. No further questions required at this stage.*

## Recommended Next Step
Architectural planning and implementation.

# Chat fallback

Check the current suggestion source and the provider outcome over the same interval. A normal catalog response alone does not establish a provider outage.

- For 429, compare the rate-limited counter, local budget blocks and fallback count. Do not assume why the provider limited a request. Leave retries disabled.
- For timeout, compare latency with the configured timeout and look for transient network symptoms.
- Report catalog success and verified model ranking as different outcomes. An offline fixture cannot prove external availability.

Use synthetic prompts only. Do not include messages, credentials, coordinates or quota account details. Keep external services off during the drill.

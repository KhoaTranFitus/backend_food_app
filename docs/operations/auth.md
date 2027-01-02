# Authentication triage

Check if the affected request path requires authentication. Verify only the presence of credentials in the client flow. Do not print the header, password, account, session ID or OTP.

1. Compare rejection counts with explicit missing-credential events. A single 401 alone cannot prove an identity outage.
2. If identity service failures are explicit, compare the emulator health and API readiness over the same time window. Check whether the issue affects several synthetic sessions.
3. Verify recovery using a fresh test session. Keep the local emulator and real project separate. Do not reset account data or disable verification as a diagnostic shortcut.

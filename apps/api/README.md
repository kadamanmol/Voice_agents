# API

Receives recordings, returns reports, and handles agents, releases, sign-in and accounts.

- `access.py` decides who is asking and for which business. Every endpoint gets its business from there, never from the request.
- Passwords stay with the login service. We store a hash of each session, and it ends after 14 days.
- Each business's Retell key is encrypted and never shown again.
- Owners approve versions, move calls, and manage people and the key. Members do everything else, and can always send calls back.
- Without the login settings the API refuses to start, unless `LOCAL_MODE=1` is set.

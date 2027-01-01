# 3. Login with any OpenID Connect service

**Date:** 1 January 2027

**Decision:** the app speaks OpenID Connect, the common standard for login. It is not tied to one login company.

**Why:** the architecture asks for a hosted login service, but the company is not chosen yet. With the standard, changing it later means changing three settings. People would then have to be matched to their new logins.

**Turned down:** storing passwords ourselves, and using one company's own library.

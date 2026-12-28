# Security and privacy

## Assets and trust boundaries

Protect credentials, session tokens, reader request history, notices, catalogue availability and audit integrity. Browser input is untrusted. Services enforce ownership and role/library permissions; the deployment account controls file-system access to SQLite and its backups.

## Role and library matrix

| Action | Reader | Lender staff | Pickup staff | System admin |
|---|---|---|---|---|
| Search catalogue | Yes | Yes | Yes | Yes |
| Submit reader request | Own identity | No | No | No |
| Review and ship | No | Requests from own library | No | Yes |
| Receive, lend and local return | No | No | Requests at own library | Yes |
| Confirm partner return | No | Requests owned by own library | No | Yes |
| View request/progress | Own only | Participating requests | Participating requests | All |
| Read/mark notice | Own only | No | No | No |
| Staff summaries/audit | No | Scoped | Scoped | All |
| Register librarian/library | No | No | No | Yes |

An account with `library_id=None` and librarian role is an unscoped admin. Test library separation with scoped accounts, not this admin.

## Threats and controls

| Threat | Current control | Evidence or remaining work |
|---|---|---|
| Invalid or replayed session | Random session tokens, server-side session lookup/expiry and logout | Login/expiry tests; sessions are not durable |
| Reader reads another reader's history/notice | Ownership checks and filtered list queries | Service and HTTP privacy tests |
| Wrong-library mutation | Action-specific library authorization | Shipping and receipt refusal tests |
| SQL injection | Values are parameterized; structural identifiers come from code | Code inspection of services and catalogue |
| Script injection through supplied text | Front-end HTML escaping and restrictive CSP | `escapeHtml` and response header configuration |
| Cross-origin state mutation | JSON/custom-header checks, Origin/Host rules, SameSite cookie | Web request validation tests |
| Duplicate delivery or copy contention | State checks, transaction serialization and unique keys | Sequential and concurrent tests |
| Partial write after DB failure | Transaction rollback across location/progress/notice/audit | Injected receipt failure test |
| Local DB or backup disclosure | Git ignore rules, synthetic seeds, POSIX 0600 backup | Windows inherits directory ACLs; ACL validation remains a deployment task |
| Password guessing | PBKDF2-HMAC-SHA256, per-user salt, 600,000 iterations | Login tests; rate limiting/lockout not implemented locally |

## Session and password handling

Passwords use salted PBKDF2 hashes. The local HTTP cookie uses HttpOnly, SameSite=Strict and an eight-hour maximum age. The WSGI HTTPS mode additionally sets Secure and HSTS. SQLite storage permissions are managed at the operating-system level. Use separate credentials for real deployments.

## Privacy

Use synthetic identities and books for demonstrations. Store production reader records outside the repository. The staff audit records actor, library, action and timestamp for business mutations. Set history retention and backup access according to the participating libraries' policy. Waitlist notifications remain within the application.

## Remaining deployment decisions

For a library-hosted deployment, configure campus identity integration, login rate limits, backup ACLs, retention periods and recovery objectives with the participating institutions.

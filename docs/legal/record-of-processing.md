# Record of processing activities

*GDPR article 30. Draft for lawyer review. Controller: Leino Systems Software Design FZCO,
<registered address>, Dubai, United Arab Emirates; trade licence <trade licence number>
(<licensing authority>). Representative in the EU (GDPR art. 27): <representative in the eu>.
Contact: <contact email>. Last updated: <date>.*

*The controller is established outside the EU and operates the service from the UAE, which has no
EU adequacy decision: whether administrative access to the EU-hosted data counts as a transfer
(GDPR chapter V) is to be assessed (last column).*

| # | Processing | Purpose | Legal basis | Data subjects | Data | Recipients | Retention | Transfers |
|---|---|---|---|---|---|---|---|---|
| 1 | User accounts | Sign-in, account recovery | Contract | Users | Name, email, timezone, password hash, Google/Apple identifier | OVHcloud (hosting) | Until account deletion (+7 days grace) | Administrative access from the UAE (to assess) |
| 2 | Service content | Goals, check-ins, artefacts, files, module data (finances, travel) | Contract | Users | Content users enter, uploaded files | OVHcloud (hosting) | Until account deletion (+7 days grace); backups about 6 months | Administrative access from the UAE (to assess) |
| 3 | Transactional email | Sign-up, verification, password reset, security, data rights notices | Contract | Users | Email, name, message content | Postmark | Postmark's message retention (to configure: shortest available) | US, standard contractual clauses |
| 4 | Security | Rate limits, sessions, error monitoring | Legitimate interest | Users, visitors | IP address (rate limits, short-lived), user id, error reports without content | OVHcloud (hosting, self-hosted monitoring) | Rate-limit records: hours; error reports: 30 days | None |
| 5 | Inactivity management | Delete unused accounts (minimisation) | Legitimate interest | Users | Last activity date | OVHcloud | Warnings at 12 and 23 months, deletion at 24 | None |
| 6 | Data portability and erasure | Exports, imports, deletion | Legal obligation (GDPR arts. 15, 17, 20) | Users | Copies of 1 and 2 | OVHcloud | Exports 24 hours; uploaded imports until processed | None |
| 7 | Billing (phase 7, not live) | Subscriptions | Contract, legal obligation (accounting) | Paying users | To be completed with Stripe | Stripe | <accounting retention period> (UAE record-keeping, at least 7 years; accountant to confirm) | To be assessed |

**Security measures:** TLS everywhere; passwords hashed with Argon2; sessions revocable from
Settings; encrypted off-site backups in a second region; logs record identifiers and counts,
never content, emails or tokens; no third-party scripts, fonts or trackers in the app.

**Optional sign-in providers:** Google and Apple receive an authentication request only when the
user chooses them; they act as independent controllers for their own accounts.

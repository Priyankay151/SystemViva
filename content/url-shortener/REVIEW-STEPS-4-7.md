# URL shortener: steps 4 to 7

**Status: approved.** Made by `python -m app.practice_design review`. Change `practice-design.json`, not this file.

Shown with our own numbers. Lines starting with **If** replace the one above them when the learner decided something different.

## 4. Data model: what must you keep for each link?
| Item | We say | Feedback |
|---|---|---|
| Short code | Must have | Every redirect request carries it, so this is how we find the record. |
| Long URL | Must have | This is the redirect's destination. |
| Status (active or disabled) | Not needed yet | You left out disabling URLs, so you don't need this yet. |
| **If** they chose "Disable a short URL." | We include it | You chose to support disabling URLs, so each record needs a status. |
| Created timestamp | We include it | It costs a few bytes, and helps you track growth and investigate abuse. |
| Creator ID, if known | We include it | It helps you stop someone who creates many harmful URLs. |
| Click count | Not needed yet | You left out click analytics, so you don't need this yet. |
| **If** they chose "Click analytics." | We include it | You chose click analytics, so you need it. Record clicks asynchronously and in batches, outside the redirect path. Otherwise every redirect has to wait for a write, and writes grow as fast as reads. |
| Copy of the destination page | Leave it out | We only redirect. The page stays on its own website. |

## 6. High-level design: which components does it need?
| Item | We say | Feedback |
|---|---|---|
| Load balancer | Must have | It spreads requests across the app servers, and stops sending traffic to one that fails. |
| App server | Must have | It generates codes, validates URLs and serves redirects. Keep it stateless, so any server can handle any request. |
| Database | Must have | It stores every URL durably, and its unique constraint rejects a code that is already used. |
| Cache | Not needed yet | It keeps popular URLs in memory. Your database can already handle all your reads, so this would be one more component to operate. Adding it isn't wrong. |
| **If** a cache would save shards | We include it | It keeps popular URLs in memory. With your traffic, it means you need fewer shards. |
| Queue for asynchronous writes | Leave it out | Users would get a URL before it is saved, so it might not work yet. |

## 6. High-level design: how many of each?
With our numbers. Our simulator tests whatever the learner enters.

| Part | Working | Spares | Total |
|---|---|---|---|
| Load balancer | 3,500 ÷ 50,000 QPS, so 1 | 1 | 2 |
| App server | 3,500 ÷ 2,000 QPS, so 2 | 1 | 3 |
| Database | 3,500 ÷ 5,000 QPS, and 1,800 ÷ 2,000 GB, so 1 shard | 1 | 2 |

## Questions
**Data model: What should the primary key be?**

| Option | We say | Feedback |
|---|---|---|
| An auto-increment ID | Also fine | It can work if the code gets its own unique index too. That is one more index to store and maintain. |
| The short code | Our choice | A redirect request carries only the code, so this finds the record in one lookup. The primary key also rejects a duplicate code. |
| The long URL | Poor fit here | A redirect request doesn't include the long URL. That is what we're trying to find. |

**Data model: If the data outgrows one server, what shard key would you use?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| Creation month | Poor fit here | A redirect doesn't say when the URL was created, so we'd have to query every shard. All new writes would also hit the same shard. |
| Short code | Our choice | A redirect carries the code, so we know which shard to query. Random codes also spread evenly across shards. |
| Creator ID | Poor fit here | A redirect doesn't say who created the URL, so we'd have to query every shard. One heavy user could also overload a shard. |

**API calls: Which endpoint should create a short URL?**

| Option | We say | Feedback |
|---|---|---|
| GET /api/urls/new?url=… | Poor fit here | GET must be safe, which means read-only. Browsers may prefetch or reload a GET, and each time would create another URL. |
| POST /api/urls, with the long URL in the body | Our choice | POST is the usual way to create a resource when the server picks its ID. Return 201 with the short URL, or 400 if the long URL isn't valid. |
| PUT /api/urls/{code} | Also fine | This fits when the client chooses the code. In our version the server generates it, so POST is simpler. |
| **If** they chose "Custom aliases." | Also fine | This fits custom aliases, which you included. URLs with a generated code still need POST. |

**API calls: Someone opens a short URL. What should we return?**

| Option | We say | Feedback |
|---|---|---|
| Fetch the page and proxy it | Poor fit here | Every page would travel through our servers. That adds load and latency, and many pages would break. |
| An HTTP redirect to the long URL | Our choice | GET /{code} returns a redirect status with the long URL in the Location header. The browser goes there by itself, so we do very little work. |
| The long URL as plain text | Poor fit here | The user would have to copy it and open it themselves. |

**API calls: Who should be authorized to disable a URL?**

| Option | We say | Feedback |
|---|---|---|
| Anyone who has the URL | Poor fit here | Then anyone could break someone else's URL. |
| The user who created it | Also fine | Useful, but it needs user accounts. You'd still need a trust and safety team for harmful URLs. |
| Only our trust and safety team | Our choice | Everyone else gets 403 Forbidden. Mark the record as disabled instead of deleting it, so its code is never reused. |

**API calls: A client requests a code that doesn't exist. Which status do you return?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| 200, with an error page | Poor fit here | 200 means success. Clients and link checkers would treat this URL as working. |
| 404 Not Found | Our choice | It says that nothing exists here, and every client understands it. |
| 500 Internal Server Error | Poor fit here | 500 means our server failed. Your error-rate alert would fire each time someone mistypes a URL. |

**API calls: A create request times out, so the client retries. What should happen?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| Reject the retry | Poor fit here | The client never received the first short URL, so it would have nothing. |
| Create a second short URL | Our choice | The first one is simply never used. That is harmless here, and it needs no extra work. |
| Return the first short URL again | Also fine | Make the create idempotent: the client sends an idempotency key, and we store it with the result. This is standard for payments. Here a duplicate does no harm, so it adds little. |

**High-level design: When do you confirm a create request?**

| Option | We say | Feedback |
|---|---|---|
| Before the write is saved | Poor fit here | The user may open the URL before it exists. If the write fails, they have shared a URL that never works. |
| After the primary has it | Poor fit here | This is asynchronous replication. Writes are faster, but the standby lags behind. With a lag of 1 second, losing the primary could lose about 35 new URLs at peak. |
| After the primary and a standby have it | Our choice | This is synchronous replication. If the primary fails a moment later, the URL is still safe. The cost is slightly higher write latency. |

**High-level design: Which database server should answer reads?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| Any replica | Poor fit here | Replication lag means a replica can be behind. A user who tests a new URL at once may get a 404. |
| Only the primary | Our choice | The primary always has the latest write, so reads are strongly consistent. The trade-off is that the standby serves no traffic. |
| A replica, then the primary if it isn't found | Also fine | New URLs work, and replicas share the read load. But replication lag still affects any change to a URL, so the change can take a moment to show. |

## 7. Choices
The comparison itself is the one you approved in REVIEW-DESIGNS.md. Only these lines change with the learner's numbers:

- **Which kind of database?**
  - Relational, such as PostgreSQL or MySQL, **if** they need more than one shard: Also fine. It works, but your numbers need {shards_needed} shards, and you would have to build and operate the sharding yourself.
  - Key-value, such as DynamoDB, **if** they need more than one shard: Our choice. Your numbers need {shards_needed} shards, and a key-value store splits data and traffic across servers for you.
  - Wide-column, such as Cassandra, **if** one database can't handle this write QPS: Also fine. It is built for high write throughput, and your peak of {creates_round} write QPS is more than one database in our model can handle.
  - "only 35 write QPS" uses their number
- **How do we generate the short code?** (experienced only)
  - "Yes, 7 characters" uses their number
  - "Yes, up to 6 characters" uses their number
- **Which redirect status code do we use?** (experienced only) Nothing changes.

With our numbers, a learner who picks one of these is told:

**Which kind of database?**

- Document, such as MongoDB: Possible, but others fit better. It works, but our records all have the same few fields, so the flexible schema isn't used.
- In-memory, such as Redis, as the only store: Poor fit here. It breaks our durability requirement, and all the data must fit in memory. It is a good cache.
- Key-value, such as DynamoDB: Also fine. The trade-off: strongly consistent reads cost twice as much as the default ones, and new query patterns need planning.
- Relational, such as PostgreSQL or MySQL: Our choice. It meets every requirement below with standard features, our data fits on one server, and many teams already know how to operate it. The trade-off: you must plan and build sharding yourself.
- Wide-column, such as Cassandra: Possible, but others fit better. Built for very high write throughput, but our peak is only 35 write QPS. It is also more to operate.

**How do we generate the short code?**

- Auto-increment counter in base62: Poor fit here. Anyone can list every URL and see how many we create. Base62 only changes how the number looks. With several shards, the counter must be coordinated.
- Pre-generated codes (key generation service): Possible, but others fit better. One more component that can run out or fail, to save very few retries.
- Random base62 characters: Our choice. App servers don't need to coordinate, and nobody can predict the next code. The trade-off: a rare retry after a collision.
- Time-ordered IDs, such as Snowflake: Possible, but others fit better. The code is too long for a short URL, and truncating it brings collisions back.
- Truncated hash of the long URL: Possible, but others fit better. We want a new short URL each time, but the same input always gives the same hash. We would have to mix in something extra.

**Which redirect status code do we use?**

- 301 or 308 with no-store: Possible, but others fit better. It works, but the status is misleading: our URLs can be disabled.
- 301 or 308, cached for a day: Poor fit here. We can't invalidate a redirect that a browser has cached.
- 302 with no-store: Our choice. Browsers ask us every time, so a disabled URL stops working at once. The trade-off: every redirect reaches our servers.
- 307 with no-store: Also fine. The trade-off: none for us. Opening a short URL is always a GET, so 302 and 307 behave the same.

## Written answers (experienced only)
**Why is each component there, and what breaks without it?**

- I gave a reason for every component, not only its name
- I said what users would notice if it were missing
- I used peak QPS or storage to explain how many I need

**Pick one of your decisions and defend it.**

- I named the requirement that decided it
- I named an alternative, and said when it would be better
- I said what the trade-off is

# URL shortener: the first three steps

**Status: approved.** Made by `python -m app.practice review`. Change `practice.json`, not this file.

## 1. Functional requirements
| Feature | We say | Feedback |
|---|---|---|
| Create a short URL. | Must have | Without this, there is nothing to redirect. |
| Redirect a short URL to its long URL. | Must have | This is most of the traffic, by far. |
| Disable a short URL. | We include it | Easy to forget. Without it, a URL that leads to a harmful page works forever. |
| Custom aliases. | Fine to leave out | If you add it, aliases and generated codes must share one unique constraint, so they never collide. |
| Click analytics. | Fine to leave out | If you add it, click events need far more storage than the URLs themselves. |
| Editing the destination of a short URL. | Fine to leave out | If you add it, a redirect can't be cached for long, or users keep going to the old destination. |

## 2. Non-functional requirements
**Scalability: How many years of data should the design hold?**

| Option | We say | Feedback |
|---|---|---|
| 1 year | Also fine | Little to store, but you must plan again soon. |
| 5 years | Our choice | Long enough to show what grows, without guessing too far ahead. |
| 10 years | Also fine | Safer, but a forecast that far ahead is likely to be wrong. |

**Performance: Is this system read-heavy or write-heavy?**

| Option | We say | Feedback |
|---|---|---|
| Read-heavy | Our choice | A URL is created once and opened many times, so optimise the read path. |
| Write-heavy | Poor fit here | This leads to a design built for write throughput. But a URL is created once and opened many times. |
| Balanced | Poor fit here | Some systems are. Here, a URL is created once and opened many times. |

**Latency: What server-side p95 latency would you target for a redirect?**

| Option | We say | Feedback |
|---|---|---|
| Under 1 second | Poor fit here | Users feel this on every click, before the real page even starts to load. |
| Under 200 ms | Also fine | Still quick, and easier to reach. The destination page adds its own latency. |
| Under 50 ms | Our choice | Users hardly notice it. To meet it, a redirect must need only a few network calls. |

**Availability: What availability target would you set for redirects?**

| Option | We say | Feedback |
|---|---|---|
| 99% | Poor fit here | That allows about 432 minutes of downtime a month, which is over 7 hours. |
| 99.9% | Our choice | That allows about 43 minutes of downtime a month. Every component needs redundancy. |
| 99.99% | Also fine | That allows about 4.3 minutes of downtime a month. One slow failover can use most of it, so it costs much more. |

**Reliability: A server fails at 3 AM. How should the system recover?**

| Option | We say | Feedback |
|---|---|---|
| Page an engineer to fix it | Poor fit here | Redirects stay down until that person is awake and finished. |
| Fail over automatically | Our choice | Nobody has to wake up. This needs redundancy, with no single point of failure. |
| Wait for the morning team | Poor fit here | Redirects are down for hours, far longer than most targets allow. |

**Durability: A create request has succeeded. How much data loss is acceptable?**

| Option | We say | Feedback |
|---|---|---|
| Any, because users can create it again | Poor fit here | They can't. The short URL is already in emails and on posters. |
| The last few seconds of writes | Poor fit here | Fine for click counts. But here, someone may already have shared that URL. |
| None | Our choice | A printed URL can't be fixed, so durability comes first. Replicate each write before you confirm it. In interview terms, the RPO is zero. |

**Consistency: A user creates a short URL and opens it immediately. What must happen?**

| Option | We say | Feedback |
|---|---|---|
| It works within a few minutes | Poor fit here | Most users test a URL immediately, and would think it is broken. |
| It works within a few seconds | Also fine | Eventual consistency makes read replicas easier to use. But the first try may fail, and users may think the URL is broken. |
| It works immediately | Our choice | This needs strong consistency, which limits which database servers can answer reads. |

## 3. Numbers
One estimation sheet. Shown here with our own assumptions. Learners can change them, and every line follows.

| Estimate | About | What it decides |
|---|---|---|
| Peak QPS (reads + writes) | 3,500 QPS | How many app servers you need, and whether one database is enough |
| Peak write QPS | 35 QPS | Whether one primary can take the writes. A cache can't help with these |
| Total storage with indexes | 1,800 GB | Whether the data must be sharded |

The two that matter most here are peak QPS (reads + writes) and total storage. Rough values are enough.

**The working**, one click away:

- Average write QPS: new URLs per day ÷ 86,400 = 1 million ÷ 86,400 = 11.57 QPS
- Average read QPS: average write QPS × redirects per URL = 11.57 × 100 = 1,157 QPS
- Peak write QPS: average write QPS × peak-to-average ratio = 11.57 × 3 = 34.72 QPS
- Peak read QPS: average read QPS × peak-to-average ratio = 1,157 × 3 = 3,472 QPS
- Peak QPS (reads + writes): peak write QPS + peak read QPS = 34.72 + 3,472 = 3,507 QPS
- Total URLs stored: new URLs per day × 365 × years to plan for = 1 million × 365 × 5 = 1.825 billion URLs
- Total storage: total URLs stored × storage per URL ÷ 1 billion = 1.825 billion × 500 ÷ 1 billion = 912.5 GB
- Total storage with indexes: total storage × index multiplier = 912.5 × 2 = 1,825 GB

**What we skip**

- **Bandwidth:** A redirect is a tiny response, so a server reaches its QPS limit long before its bandwidth limit.
- **Cache memory:** You need it only if you add a cache. Then multiply the number of popular URLs by the size of each.
- **Totals per day and per month:** They change no decision. Servers are sized for the peak second.

**Reads and writes together peak at about 3,500 QPS. What does that tell you about the database?**

In our model, one database handles about 5,000 QPS.

| Option | We say | Feedback |
|---|---|---|
| We need more storage | Not this one | QPS says how busy the system is, not how much it stores. Storage comes from the number of URLs and the size of each. |
| One database can handle it | Right | Your peak is below that, so one is enough for this traffic. You don't need a cache yet. |
| One database isn't enough | Not this one | Your peak is below that, so one is enough for this traffic. You don't need a cache yet. |

- Close to the limit: Your peak is close to that. One may be enough for now, but plan for a cache if reads grow, or for sharding if writes grow.
- Over the limit: Your peak is above that, so one can't handle this alone. A cache or read replicas help with reads only, and their copies can be out of date for a moment. Sharding splits both reads and writes, but it is more work.

**After 5 years, the data needs about 1,800 GB with indexes. What does that tell you?**

We allow 2,000 GB on one database server, so that backups and restores stay fast. The total already doubles the data to leave room for indexes.

| Option | We say | Feedback |
|---|---|---|
| The data must be sharded | Close | It is close to the limit. One server may be enough for now, but plan to shard as the data grows. |
| We need more app servers | Not this one | App servers are stateless, so they don't store this data. Storage has no effect on QPS. |
| The data fits on one server | Right | It is close to the limit. One server may be enough for now, but plan to shard as the data grows. |

- Close to the limit: It is close to the limit. One server may be enough for now, but plan to shard as the data grows.
- Over the limit: This is more than one server should hold, so the data must be sharded. The shard key is hard to change later, so choose it with care.

**Writes alone peak at about 35 QPS. What does that tell you?** (experienced only)

Every write goes to the primary. In our model, one primary handles about 5,000 QPS.

| Option | We say | Feedback |
|---|---|---|
| One primary can take the writes | Right | One primary can handle this, so write throughput is no reason to shard. |
| A cache should absorb them | Not this one | A cache serves reads. Each new URL still has to be saved in the primary. |
| The writes must be sharded | Not this one | One primary can handle this, so write throughput is no reason to shard. |

- Close to the limit: This is close to what one primary handles. Plan to shard as writes grow.
- Over the limit: This is more than one primary handles. Read replicas and a cache don't help with writes, so shard them.

**We'll store about 1.8 billion URLs. Is a random 7-character code long enough?** (experienced only)

62 characters in 7 places give about 3.5 trillion possible codes. Aim for fewer than 1 collision in 100 new URLs.

| Option | We say | Feedback |
|---|---|---|
| No, use a longer code | Not this one | 7 characters are enough. By the end, only about 1 new URL in 1,900 collides with an existing code. That still happens, so a create must be able to retry. |
| Yes, and creates retry on a collision | Right | 7 characters are enough. By the end, only about 1 new URL in 1,900 collides with an existing code. That still happens, so a create must be able to retry. |
| Yes, and collisions can't happen | Not this one | Random codes can always collide, even when it's rare. The database must reject a code that is already used. |

- Close to the limit: 7 characters are close to the edge. By the end, about 1 new URL in 100 collides with an existing code. Retries can cope, but one more character is safer.
- Over the limit: 7 characters are too few. By the end, more than 1 new URL in 100 collides with an existing code, so use a longer code.

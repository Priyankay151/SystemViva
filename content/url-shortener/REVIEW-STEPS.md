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
Shown here with our own assumptions. Learners can change them, and every line follows.

**What is the average write QPS?** 12 QPS (beginners do this one)

- Hint 1: A day has 86,400 seconds: 24 × 60 × 60.
- Hint 2: Divide 1 million by 86,400.
- If they answer 277.8: You divided by the seconds in an hour. Use the seconds in a day.
- If they answer 694.4: You divided by the minutes in a day. Use the seconds.
- After: Read QPS and peak QPS both build on this number.

**What is the average read QPS?** 1,157 QPS (beginners do this one)

- Hint 1: Each URL gets 100 redirects.
- Hint 2: Multiply the average write QPS, 12, by 100.
- If they answer 11.57: That's the write QPS. Each URL gets 100 redirects.
- If they answer 100 million: That's the number of redirects in a whole day. QPS is for one second.
- Within the limit: Writes are a big share of the traffic too, so the design must handle both well.
- Over the limit: The system is read-heavy, so make the lookup by code fast.

**What is the peak read QPS?** 3,472 QPS (beginners do this one)

- Hint 1: Peak traffic is 3 times the average.
- Hint 2: Multiply 1,157 by 3.
- If they answer 1,157: That's the average. Size the system for the peak.
- If they answer 34.72: That's the peak write QPS. We need reads.
- Within the limit: In our model, one database handles 5,000 QPS, so one is enough for this traffic. You don't need a cache yet.
- Over the limit: In our model, one database handles 5,000 QPS, so one can't handle this alone. You'll need a cache, read replicas or sharding.

**What is the peak write QPS?** 35 QPS

- Hint 1: Start from the average write QPS, 12.
- Hint 2: Multiply 12 by 3.
- If they answer 11.57: That's the average. We need the peak.
- Within the limit: One primary can handle this, so write throughput is no reason to shard.
- Over the limit: In our model, one database handles 5,000 QPS. This is more, so the writes must be sharded.

**How many URLs will you store after 5 years?** 1.825 billion URLs

- Hint 1: A year has 365 days.
- Hint 2: Multiply 1 million by 365, then by 5.
- If they answer 365 million: That's one year. We plan for 5 years.
- Within the limit: A 7-character code is long enough. By the end, about 1 new URL in 1,930 collides with an existing code, so creating must be able to retry.
- Over the limit: A 7-character code is too short. By the end, more than 1 new URL in 100 would collide with an existing code. Use a longer code.

**How much storage do the URLs need, in GB, without indexes?** 912 GB

- Hint 1: Multiply the number of URLs by the size of one. 1 GB is 1 billion bytes.
- Hint 2: Multiply 1.825 billion by 500, then divide by 1 billion.
- If they answer 912.5 billion: That's in bytes. Divide by 1 billion to get GB.
- If they answer 182.5: That's one year. We plan for 5 years.
- Within the limit: We double it to leave room for indexes. It still fits on one database server, where we allow 2,000 GB.
- Over the limit: We double it to leave room for indexes. That is more than the 2,000 GB we allow on one database server, so the data must be sharded.

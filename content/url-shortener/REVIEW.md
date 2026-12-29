# URL shortener: requirements and numbers

**Status: approved.** Made by `python -m app.packs review`. Change `pack.json`, not this file.

Design a service that turns a long URL into a short URL, and redirects anyone who opens the short URL to the original.

## 1. Functional requirements
**What users can do**

- **Create a short URL.** A client sends a long URL and gets a short one back.
- **Redirect a short URL to its long URL.** Anyone who opens the short URL is redirected.
- **Disable a short URL.** URLs that lead to harmful pages must stop working soon after they are found.

**Left out on purpose**

- **Custom aliases.** A good follow-up, because custom aliases and generated codes must never collide.
- **Click analytics.** A good follow-up, because it affects the redirect status and stores far more data than the URLs do.
- **Editing the destination of a short URL.** It limits how long a redirect may be cached.
- **Multi-region deployment.** Nothing in the requirements needs it.

**Questions a learner should ask first**

| Question | Our answer | If the answer were different |
|---|---|---|
| What traffic should we expect each day? | 1 million new URLs and 100 million redirects. | At 100 times this size, the data no longer fits on one database server, so it must be sharded. |
| Can a short URL be disabled or edited? | It can be disabled, but not edited. | If URLs could never change or be disabled, browsers could cache redirects for a long time, and our QPS would drop. |
| Should the same long URL always return the same short URL? | No. Each request creates a new one. | We would also need an index on the long URL, and people would share a short URL that only one of them controls. |
| Must short codes be hard to predict? | Nobody should be able to work out the next code from the last one. Short URLs are not secret. | Truly private pages need authentication at the destination. A longer code only makes guessing harder. |
| Must a new short URL work immediately? | Yes. | If a short delay were fine, we could read from replicas and accept some replication lag. |
| Who can create short URLs? | Anyone. | If only staff could create them, rate limiting and checks for harmful pages would matter less. |
| What constraints must we work within? | One region, a small team, and widely used tools. | A fixed budget, or a law about where data is stored, can rule out a design. Ask early, then check again at the end. |

## 2. Non-functional requirements
| Goal | Our target | Why | What it decides |
|---|---|---|---|
| **Scalability** | Room for 1.825 billion short URLs after 5 years, with a plan for more. | URLs never expire, so storage only grows. | Whether one database is enough, or we need sharding. |
| **Performance** | 3,472 read QPS and 35 write QPS at peak. | This is the throughput the system must handle. | How many app servers and databases we need. |
| **Latency** | Server-side p95 redirect latency under 50 ms. | Users wait for the redirect before their page even starts to load. | How few steps a redirect can take, and whether a cache is needed. |
| **Availability** | Redirects are available 99.9% of the time. This target is an assumption. | A failed create can be retried, but a failed redirect looks like a dead link. | How much redundancy each component needs. |
| **Reliability** | Losing any one server must not stop redirects for more than a few minutes. | Servers fail. The service must recover without anyone stepping in. | No single point of failure, and automatic failover to a standby. |
| **Durability** | A saved URL is never lost. | People print short URLs and send them in emails, so they can't be corrected later. | Synchronous replication before we confirm a create. Backups cover mistakes. |
| **Consistency** | A new URL works at once. A disabled URL stops at the next request. A code never points to someone else's page. | Going to the wrong page is worse than an error, because nobody notices. | Which database server answers reads, and which redirect status we use. |

## 3. Numbers
**Assumptions.** These are chosen for learning. They are not facts about a real company.

| What | Value | Why |
|---|---|---|
| New URLs per day | 1 million URLs | Large enough to need thought, and smaller than Bitly. |
| Redirects per URL | 100 redirects | This makes the system read-heavy, with 100 reads for each write. |
| Peak-to-average ratio | 3 times | Traffic is not even through the day. Three is a common starting guess. |
| Years to plan for | 5 years | Short URLs should not stop working, so storage only grows. |
| Storage per URL | 500 bytes | A long URL, a short code, timestamps and an owner. |
| Characters available | 62 characters | Base62: 0-9, a-z and A-Z are all safe in a URL. |
| Code length | 7 characters | Short enough to type. The estimates below test whether it is long enough. |

**Calculations**

| What | Working | Result | What it tells us |
|---|---|---|---|
| Average write QPS | new urls per day ÷ 86,400 = 1 million ÷ 86,400 | **11.57 QPS** | Small. There are 86,400 seconds in a day, and the estimates below build on this one. |
| Peak write QPS | average write qps × peak-to-average ratio = 11.57 × 3 | **34.72 QPS** | Very few writes, so write throughput is no reason to shard. |
| Average read QPS | average write qps × redirects per url = 11.57 × 100 | **1,157 QPS** | The system is read-heavy, so make the lookup by code fast. |
| Peak read QPS | average read qps × peak-to-average ratio = 1,157 × 3 | **3,472 QPS** | One well-indexed database may well handle this, but load-test it. A cache is optional here. |
| Total URLs stored | new urls per day × 365 × years to plan for = 1 million × 365 × 5 | **1.825 billion URLs** | This is how many unique codes we need. |
| Total storage | total urls stored × storage per url ÷ 1 billion = 1.825 billion × 500 ÷ 1 billion | **912.5 GB** | Fits on one server, even if indexes double it. Storage is no reason to shard yet. |
| Possible codes | characters available to the power of code length = 62 to the power of 7 | **3.522 trillion codes** | Far more codes than URLs, so 7 characters are enough. |
| New URLs per collision, at the end | possible codes ÷ total urls stored = 3.522 trillion ÷ 1.825 billion | **1,930 URLs** | If codes are random, about 1 new URL in this many collides with an existing code. Collisions are rare but certain to happen, so the design must handle them. |

**Compared with the real world**

- In 2023, Bitly reported about 360 million clicks and QR scans a day, and 6 to 7 million new links or QR codes. That averages about 4,200 read QPS, so our numbers are smaller but realistic. ([Bitly: moving link data from MySQL to Bigtable](https://cloud.google.com/blog/products/databases/bitly-migrates-link-data-from-mysql-to-bigtable-for-scalability), July 2023)
- Bitly had about 40 billion active links in 26 TB, not counting extra copies. That is about 650 bytes for each one, close to our guess of 500. ([Bitly: moving link data from MySQL to Bigtable](https://cloud.google.com/blog/products/databases/bitly-migrates-link-data-from-mysql-to-bigtable-for-scalability), July 2023)

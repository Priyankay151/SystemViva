# URL shortener: designs

**Status: approved.** Made by `python -m app.packs review`. Change `pack.json`, not this file.

This is **one good design, not the only right one.**

## What the sizes are based on
Number needed = the peak load ÷ what one can handle, rounded up. Then we add one spare for every ten servers, and at least one.

| One of these | Handles, in our simulator |
|---|---|
| Load balancer | 50,000 QPS |
| App server | 2,000 QPS |
| Cache | 50,000 QPS |
| Database | 5,000 QPS |

These limits are chosen for teaching. Real ones depend on the machine and the work, so a real team measures them.

| Other assumptions | Value | Why |
|---|---|---|
| Availability target for redirects | 99.9% of the time | The 99.9% target from the approved requirements. |
| Storage with indexes, compared with the data alone | 2 times | A rough estimate for indexes and unused space. |
| Most data we want on one database server | 2,000 GB | Servers can hold more, but backups and restores get slow. |
| Replication lag, if replication is asynchronous | 1 second | A round number for teaching. It can be shorter or much longer. |
| Share of a day's reads to keep in the cache | 20% of reads | A common starting guess. Measure it with real traffic. |
| Cache hit rate | 80% of reads | The simulator uses this too. Real ones vary a lot. |
| Speed of restoring a backup | 0.1 GB a second | A guess, to compare with failover. Real speed must be tested. |
| Load balancer latency, slow case | 2 ms | A guess. Measure it. |
| App server latency, slow case | 5 ms | A guess. It only validates and responds. |
| Database lookup latency, slow case | 15 ms | A guess. Reading from disk is slower than reading from memory. |
| Cache lookup latency, slow case | 2 ms | A guess. Everything is in memory. |
| Network round trip between our servers | 1 ms | A guess for servers in one region. |

## 4. Data model
**URL**

- code: the short code, and the primary key
- long_url: the redirect destination
- status: active or disabled
- created_at: creation timestamp
- creator_id: who created it, if known

The code is the primary key, so the database itself rejects a duplicate.

| What we look up | How often | What makes it fast |
|---|---|---|
| Look up a URL by its code | Very often: 3,472 QPS at peak | The primary key on code |
| Insert a URL if its code is free | 35 QPS at peak | The primary key. A collision is rejected, and the app server retries with another code |
| Disable a URL | Rarely | The primary key |

## 5. API calls
**Create a short URL.** `POST /api/urls with the long URL in the body`

- 201 with the short URL
- 400 if it isn't a valid http or https URL
- 429 if the client exceeds its rate limit

If the response is lost and the client retries, it gets a second short URL. That is harmless here, because every request creates a new one anyway.

**Redirect a short URL to its long URL.** `GET /{code}`

- 302 with the long URL in the Location header, and Cache-Control: no-store
- 404 if the code doesn't exist, or the URL is disabled

The browser then goes to the long URL by itself. We never proxy that page.

**Disable a short URL.** `POST /api/urls/{code}/disable`

- 200 when it is disabled
- 403 if the caller isn't authorized
- 404 if the code doesn't exist

Only our trust and safety team can do this. The record stays, marked as disabled, so its code is never reused.

## 6. High-level design: One relational database with a standby
The simplest design that meets every requirement, with no more components than the estimates ask for.

```mermaid
flowchart LR
    users["Users"]
    lb["Load Balancer<br/>2 copies"]
    app["App Server<br/>3 copies"]
    db["Database<br/>1 primary, 1 standby"]
    users --> lb
    lb --> app
    app --> db
```

#### How many of each, for our peak traffic

| Part | What it must cope with | Needed | Spare | Total |
|---|---|---|---|---|
| Load Balancer | Total QPS: 3,507 ÷ 50,000 QPS = 0.07, so 1 | 1 | 1 | **2** |
| App Server | Total QPS: 3,507 ÷ 2,000 QPS = 1.75, so 2 | 2 | 1 | **3** |
| Database | Total QPS, served by the primary: 3,507 ÷ 5,000 QPS = 0.70, so 1<br/>Storage after 5 years, with indexes: 1,825 ÷ 2,000 GB = 0.91, so 1 | 1 | 1 | **2** |

**Why these spares?** One spare for every ten servers, and at least one, so that one failure doesn't stop the system. It is a rule of thumb: real teams load-test and choose their own.

**Simulator:** passes at this traffic, and still passes after losing any one copy. Database is the first limit, at about 1.4 times our peak traffic.

| Part | Why it is there | Without it |
|---|---|---|
| Load Balancer | Spreads requests across the app servers, and stops sending traffic to one that fails. | Clients would have to know which app server is healthy. |
| App Server | Generates codes, validates URLs and serves redirects. It is stateless, so any server can handle any request. | Nothing would run our application logic. |
| Database | Stores every URL durably, and rejects a code that is already used. The standby holds the same data and takes over if the primary fails. | URLs would be lost. |

### Following each action
**Create a short URL.**

1. Users → Load Balancer: Send the long URL.
2. Load Balancer → App Server: Forward it to a healthy app server.
3. App Server → Database: Validate the URL, generate 7 random base62 characters and insert the record. If the code collides, retry with another.
4. Database → App Server: Confirm only when both the primary and the standby have the write.
5. App Server → Users: Return the short URL.

**Redirect a short URL to its long URL.**

1. Users → Load Balancer: Request the short URL.
2. Load Balancer → App Server: Forward it to a healthy app server.
3. App Server → Database: Look up the code on the primary, so a new URL works immediately.
4. Database → App Server: Return the long URL and its status.
5. App Server → Users: Return 302 with the long URL, or 404.

**Disable a short URL.**

1. Users → Load Balancer: The trust and safety team asks to disable a code.
2. Load Balancer → App Server: Forward it to a healthy app server.
3. App Server → Database: Check that the caller is authorized, then mark the URL as disabled.
4. Database → App Server: Confirm the write.
5. App Server → Users: Confirm that it is disabled. The next request for the URL gets 404.

## 7. Choices
**Which kind of database?** A relational database, such as PostgreSQL or MySQL.

- Why: It meets every requirement below with standard features, our data fits on one server, and many teams already know how to operate it.
- What it costs: We would have to build sharding ourselves later.
- Storage with a primary and a standby: total storage × storage with indexes, compared with the data alone × 2 = 912.5 × 2 × 2 = **3,650 GB**. Ordinary disk space on two servers.
- Memory for one server, if all the data stayed in memory: total storage × storage with indexes, compared with the data alone = 912.5 × 2 = **1,825 GB**. Memory costs far more than disk, and most old URLs are rarely opened. This counts against an in-memory store.
- If every read were for the same URL, compared with one DynamoDB partition: peak read qps ÷ 3,000 = 3,472 ÷ 3,000 = **1.157 times its limit**. One partition gives 3,000 strongly consistent reads a second. A hot key could pass that, so a key-value store may still need a cache.
- Other options: A key-value store is just as right. Say which requirement decided it, not which one is popular.

| Option | Looks up a URL by its code | Enforces unique codes | Durable if a server fails | A new URL works at once | Verdict |
|---|---|---|---|---|---|
| **Relational, such as PostgreSQL or MySQL** | Yes, by primary key | Yes, the primary key is unique | Yes, with synchronous replication to the standby | Yes, when we read from the primary | Our choice |
| **Key-value, such as DynamoDB** | Yes, this is what it is built for | Yes, with a conditional write | Yes, it stores copies in three places | Yes, with a strongly consistent read. The default is eventually consistent | Also right |
| **Document, such as MongoDB** | Yes, with an index | Yes, with a unique index | Yes, with a majority write. This is the usual default | Yes, when we read from the primary | Possible |
| **Wide-column, such as Cassandra** | Yes, with the code as the key | Yes, but with a slower, conditional write | Yes, with a quorum write | Yes, with quorum writes and quorum reads | Possible |
| **In-memory, such as Redis, as the only store** | Yes, very fast | Yes | **No.** With its default settings, new writes can be lost | Yes, when we read from the primary | Wrong here |

| Option | Choose it when | Its problem here |
|---|---|---|
| **Relational, such as PostgreSQL or MySQL** | The data fits on one server, or you will need flexible queries later. | You must plan and build sharding yourself. ([PostgreSQL: unique indexes](https://www.postgresql.org/docs/current/indexes-unique.html); [PostgreSQL: standby servers and synchronous replication](https://www.postgresql.org/docs/current/warm-standby.html)) |
| **Key-value, such as DynamoDB** | The data will outgrow one server, or you want a fully managed service. | Strongly consistent reads cost twice as much as the default ones, and new query patterns need planning. ([DynamoDB: condition expressions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Expressions.ConditionExpressions.html); [DynamoDB: read consistency](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html); [DynamoDB: introduction](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Introduction.html); [DynamoDB: partition limits](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-design.html)) |
| **Document, such as MongoDB** | Your team already runs it, or each record has a different shape. | It works, but our records all have the same few fields, so the flexible schema isn't used. ([MongoDB: unique indexes](https://www.mongodb.com/docs/manual/core/index-unique/); [MongoDB: write concern](https://www.mongodb.com/docs/manual/reference/write-concern/)) |
| **Wide-column, such as Cassandra** | Write throughput is more than one server can take, often across several regions. | Built for very high write throughput, but our peak is only 35 write QPS. It is also more to operate. ([Cassandra: INSERT IF NOT EXISTS](https://cassandra.apache.org/doc/latest/cassandra/developing/cql/dml.html); [Cassandra: consistency levels](https://cassandra.apache.org/doc/latest/cassandra/architecture/dynamo.html)) |
| **In-memory, such as Redis, as the only store** | The data can be lost or rebuilt, such as in a cache. | It breaks our durability requirement, and all the data must fit in memory. It is a good cache. ([Redis: persistence](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/); [Redis: replication](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/)) |

**How do we generate the short code?** Generate 7 random base62 characters, and let the database reject a collision.

- Why: App servers don't need to coordinate, and nobody can predict the next code.
- What it costs: About 1 new URL in 1,930 needs a retry after five years.
- Codes with 5 characters: characters available to the power of 5 = 62 to the power of 5 = **916.1 million codes**. Fewer than our 1.825 billion URLs, so 5 is impossible.
- With 6 characters, one collision in: characters available to the power of 6 ÷ total urls stored = 62 to the power of 6 ÷ 1.825 billion = **31.12 new URLs**. This would work too, but someone trying random codes would find a real URL just as often.
- With 7 characters, one collision in: characters available to the power of 7 ÷ total urls stored = 62 to the power of 7 ÷ 1.825 billion = **1,930 new URLs**. One more character makes collisions and lucky guesses 62 times rarer, so we choose 7.
- Retries a day, after 5 years: new urls per day × total urls stored ÷ characters available to the power of code length = 1 million × 1.825 billion ÷ 62 to the power of 7 = **518.2 retries**. So few that pre-generating codes would save almost nothing.
- Largest time-ordered ID, compared with all 10-character codes: 2 to the power of 63 ÷ 62 to the power of 10 = **10.99 times as many**. So the longest of these codes need 11 characters, not 7.
- Other options: Every option still needs a unique constraint in the database. That is what really keeps codes unique. ([PostgreSQL: INSERT and ON CONFLICT](https://www.postgresql.org/docs/current/sql-insert.html); [PostgreSQL: unique indexes](https://www.postgresql.org/docs/current/indexes-unique.html))

| Option | Codes are unique | Codes are hard to predict | Codes are short | No extra component to run | Verdict |
|---|---|---|---|---|---|
| **Random base62 characters** | Yes, the database rejects a collision | Yes | Yes, 7 characters | Yes | Our choice |
| **Auto-increment counter in base62** | Yes | **No.** The next code is one higher | Yes, up to 6 characters | Yes, one database can count | Wrong here |
| **Truncated hash of the long URL** | Yes, if the database rejects a collision | Mostly. Anyone who knows the long URL can compute its code | Yes, 7 characters | Yes | Possible |
| **Pre-generated codes (key generation service)** | Yes, if each code is claimed atomically | Yes, if they are random | Yes, 7 characters | **No.** Unused codes must be stored and refilled | Possible |
| **Time-ordered IDs, such as Snowflake** | Yes, if each server has its own ID and a correct clock | Partly. Codes created close together look alike | **No.** Up to 11 characters | Partly. Each server needs its own ID | Possible |

| Option | Choose it when | Its problem here |
|---|---|---|
| **Random base62 characters** | You want the simplest option that is hard to predict. | A rare retry after a collision. ([PostgreSQL: INSERT and ON CONFLICT](https://www.postgresql.org/docs/current/sql-insert.html); [PostgreSQL: unique indexes](https://www.postgresql.org/docs/current/indexes-unique.html)) |
| **Auto-increment counter in base62** | Predicting the next code does no harm. | Anyone can list every URL and see how many we create. Base62 only changes how the number looks. With several shards, the counter must be coordinated. ([PostgreSQL: sequences](https://www.postgresql.org/docs/current/sql-createsequence.html)) |
| **Truncated hash of the long URL** | The same long URL must always return the same short URL. | We want a new short URL each time, but the same input always gives the same hash. We would have to mix in something extra. |
| **Pre-generated codes (key generation service)** | Write QPS is so high that retries slow you down. | One more component that can run out or fail, to save very few retries. |
| **Time-ordered IDs, such as Snowflake** | Many servers must generate IDs in rough time order, and length doesn't matter. | The code is too long for a short URL, and truncating it brings collisions back. ([Twitter's Snowflake, archived](https://github.com/twitter-archive/snowflake/blob/snowflake-2010/README.mkd)) |

**Which redirect status code do we use?** 302, with Cache-Control: no-store.

- Why: Browsers ask us every time, so a disabled URL stops working at once.
- What it costs: Every redirect reaches our servers. Our estimate already counts them all.
- Longest a harmful URL could keep working, if browsers cache the redirect for a day: 24 × 60 × 60 ÷ 3,600 = **24 hours**. Far too long for a harmful page, so the redirect must not be cached.
- Other options: The status code says what kind of move it is. Cache-Control says whether the redirect may be cached. They are two separate choices. ([RFC 9110: HTTP status codes](https://www.rfc-editor.org/rfc/rfc9110.txt), June 2022; [RFC 9111: HTTP caching](https://www.rfc-editor.org/rfc/rfc9111.txt), June 2022)

| Option | What the status means | Without a Cache-Control header | A disabled URL stops at the next request | Verdict |
|---|---|---|---|---|
| **302 with no-store** | Temporary redirect | Not cached by default | Yes | Our choice |
| **307 with no-store** | Temporary redirect | Not cached by default | Yes | Also right |
| **301 or 308 with no-store** | Permanent redirect | May be cached | Yes, because no-store forbids caching | Possible |
| **301 or 308, cached for a day** | Permanent redirect | May be cached | **No.** It can keep working for up to a day | Wrong here |

| Option | Choose it when | Its problem here |
|---|---|---|
| **302 with no-store** | URLs can be disabled or edited, or you count clicks. | Every redirect reaches our servers. ([RFC 9110: HTTP status codes](https://www.rfc-editor.org/rfc/rfc9110.txt), June 2022; [RFC 9111: HTTP caching](https://www.rfc-editor.org/rfc/rfc9111.txt), June 2022) |
| **307 with no-store** | You also redirect POST requests, because 307 never changes the HTTP method. | None for us. Opening a short URL is always a GET, so 302 and 307 behave the same. ([RFC 9110: HTTP status codes](https://www.rfc-editor.org/rfc/rfc9110.txt), June 2022) |
| **301 or 308 with no-store** | The move really is permanent. | It works, but the status is misleading: our URLs can be disabled. ([RFC 9110: HTTP status codes](https://www.rfc-editor.org/rfc/rfc9110.txt), June 2022; [RFC 9111: HTTP caching](https://www.rfc-editor.org/rfc/rfc9111.txt), June 2022) |
| **301 or 308, cached for a day** | URLs never change and are never disabled. Caching then removes many requests. | We can't invalidate a redirect that a browser has cached. ([RFC 9110: HTTP status codes](https://www.rfc-editor.org/rfc/rfc9110.txt), June 2022; [RFC 9111: HTTP caching](https://www.rfc-editor.org/rfc/rfc9111.txt), June 2022) |

**Which database server answers reads?** The primary.

- Why: A URL must work immediately after it is created, and one server can handle our QPS in this model.
- What it costs: The standby serves no traffic until failover.
- Utilisation of the primary at peak: (peak write qps + peak read qps) ÷ what one database handles = (34.72 + 3,472) ÷ 5,000 = **70.1% of its limit**. About 70%, so one server is enough, with some headroom.
- Other options: Read replicas help when read QPS outgrows one server, but they have replication lag. ([PostgreSQL: standby servers and synchronous replication](https://www.postgresql.org/docs/current/warm-standby.html))

**When do we confirm a create?** After the primary and the standby both have it.

- Why: A saved URL must never be lost, even if the primary fails a moment later.
- What it costs: Write latency is slightly higher, and creates pause while a failed standby is replaced. Our 99.9% target covers redirects, not creates.
- URLs at risk with asynchronous replication: peak write qps × replication lag, if replication is asynchronous = 34.72 × 1 = **34.72 URLs**. Each one was promised to someone. Losing none is worth slightly higher write latency.
- Other options: Asynchronous replication is faster, but the newest URLs can be lost when the primary fails. ([PostgreSQL: standby servers and synchronous replication](https://www.postgresql.org/docs/current/warm-standby.html))

**Will we meet the latency target?** We should, but only a load test can prove it.

- Why: A redirect takes few steps, and it looks up the record by primary key.
- What it costs: These are estimates for slow cases, so they don't prove the target.
- Server-side latency: load balancer latency, slow case + network round trip between our servers + app server latency, slow case + network round trip between our servers + database lookup latency, slow case = 2 + 1 + 5 + 1 + 15 = **24 ms**. Under half of the 50 ms we allow, so there is headroom.
- Latency on a cache hit: load balancer latency, slow case + network round trip between our servers + app server latency, slow case + network round trip between our servers + cache lookup latency, slow case = 2 + 1 + 5 + 1 + 2 = **11 ms**. Faster, but the target is already met without it.
- Other options: If a test shows p95 above 50 ms, first check that the lookup uses the primary key, then consider a cache. Users far away also wait for network distance, which this leaves out.

**Do we need a cache?** Not at this size.

- Why: One database server can handle every read, and one component less means one less thing to fail or go stale.
- What it costs: The database carries the full load, so monitor its utilisation.
- Growth before the database reaches its limit: what one database handles ÷ (peak write qps + peak read qps) = 5,000 ÷ (34.72 + 3,472) = **1.426 times our peak QPS**. Plan the cache before traffic grows this much.
- Database load with a cache: peak write qps + peak read qps × (1 - cache hit rate) = 34.72 + 3,472 × (1 - 0.8) = **729.2 QPS**. A cache would help a lot, but it solves a problem we don't have yet.
- Cache memory needed, at most: new urls per day × redirects per url × share of a day's reads to keep in the cache × storage per url ÷ 1 billion = 1 million × 100 × 0.2 × 500 ÷ 1 billion = **10 GB**. Fits on one server. This is a high estimate, because it treats every read as a different URL.
- Other options: Adding one early is not wrong. It lowers read latency, but a disabled URL must then be removed from two places. ([Amazon Builders' Library: caching challenges](https://aws.amazon.com/builders-library/caching-challenges-and-strategies/))

**Do we need sharding?** Not in the five years we plan for.

- Why: The data fits on one server, and write QPS is low.
- What it costs: After five years the server is nearly full, so plan the split before then.
- Storage after 5 years, with indexes: total storage × storage with indexes, compared with the data alone = 912.5 × 2 = **1,825 GB**. Just under the 2,000 GB we allow on one server.
- Database utilisation from writes alone: peak write qps ÷ what one database handles = 34.72 ÷ 5,000 = **0.694% of its limit**. Under 1%, so write throughput is no reason to shard.
- Other options: Sharding from the start avoids moving data later, but it is more operational work every day until then.

**Is one standby enough?** Yes, with automatic failover.

- Why: Repairing a database by hand would use up the whole month's allowed downtime.
- What it costs: A second server that serves no traffic.
- Allowed downtime a month: 30 × 24 × 60 × (1 - availability target for redirects) = 30 × 24 × 60 × (1 - 0.999) = **43.2 minutes**. This is what 99.9% allows.
- Time to restore from a backup instead: total storage × storage with indexes, compared with the data alone ÷ speed of restoring a backup ÷ 60 = 912.5 × 2 ÷ 0.1 ÷ 60 = **304.2 minutes**. About 5 hours, far more than we allow. Failover to a standby takes about 1 to 2 minutes.
- Other options: Two standbys would keep creates working even while one is down. That is worth it if creates also need 99.9% availability. ([Amazon RDS: failover times](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.Failover.html))

## Other good designs
Learners who draw one of these are not marked wrong.

### Add a cache
App servers check the cache first, and read the database only on a cache miss. Sized for the same URLs with twice the reads, because at our traffic a cache isn't needed.

```mermaid
flowchart LR
    users["Users"]
    lb["Load Balancer<br/>2 copies"]
    app["App Server<br/>5 copies"]
    cache["Cache<br/>2 copies"]
    db["Database<br/>1 primary, 1 standby"]
    users --> lb
    lb --> app
    app --> db
    app --> cache
```

#### How many of each, for 2 times our peak traffic

| Part | What it must cope with | Needed | Spare | Total |
|---|---|---|---|---|
| Load Balancer | Total QPS: 7,014 ÷ 50,000 QPS = 0.14, so 1 | 1 | 1 | **2** |
| App Server | Total QPS: 7,014 ÷ 2,000 QPS = 3.51, so 4 | 4 | 1 | **5** |
| Cache | Read QPS: 6,944 ÷ 50,000 QPS = 0.14, so 1 | 1 | 1 | **2** |
| Database | Write QPS, plus cache misses: 1,458 ÷ 5,000 QPS = 0.29, so 1<br/>Storage after 5 years, with indexes: 1,825 ÷ 2,000 GB = 0.91, so 1 | 1 | 1 | **2** |

**Why these spares?** One spare for every ten servers, and at least one, so that one failure doesn't stop the system. It is a rule of thumb: real teams load-test and choose their own.

**Simulator:** passes at this traffic, and still passes after losing any one copy. App Server is the first limit, at about 2.9 times our peak traffic.

- Right when: Read QPS outgrows one database, or load tests show high read latency.
- What it costs: A disabled URL can keep working until it leaves the cache, so delete it from the cache too. At this size the database can't handle the load alone, so losing both cache servers causes an outage. ([Amazon Builders' Library: caching challenges](https://aws.amazon.com/builders-library/caching-challenges-and-strategies/))

### Shard the database
The database is sharded by code, with a primary and a standby for each shard. Sized for ten times the URLs and reads, because at our size one shard is enough. Many key-value stores work in a similar way.

```mermaid
flowchart LR
    users["Users"]
    lb["Load Balancer<br/>2 copies"]
    app["App Server<br/>20 copies"]
    db["Link Store<br/>10 shards, each with 1 primary, 1 standby"]
    users --> lb
    lb --> app
    app --> db
```

#### How many of each, for 10 times our peak traffic

| Part | What it must cope with | Needed | Spare | Total |
|---|---|---|---|---|
| Load Balancer | Total QPS: 35,069 ÷ 50,000 QPS = 0.70, so 1 | 1 | 1 | **2** |
| App Server | Total QPS: 35,069 ÷ 2,000 QPS = 17.53, so 18 | 18 | 2 | **20** |
| Link Store | Total QPS, served by the primary: 35,069 ÷ 5,000 QPS = 7.01, so 8<br/>Storage after 5 years, with indexes: 18,250 ÷ 2,000 GB = 9.12, so 10 | 10 | 1 for each shard | **10 shards × 2 copies = 20** |

**Why these spares?** One spare for every ten servers, and at least one, so that one failure doesn't stop the system. It is a rule of thumb: real teams load-test and choose their own.

**Simulator:** passes at this traffic, and still passes after losing any one copy. App Server is the first limit, at about 11.5 times our peak traffic.

- Right when: Storage, write QPS or restore time outgrows one database. By our estimate that starts just after five years, or sooner if growth is faster.
- What it costs: More to operate, and more ways to fail. It must still enforce unique codes atomically, and a new URL needs a strongly consistent read. ([Bitly: moving link data from MySQL to Bigtable](https://cloud.google.com/blog/products/databases/bitly-migrates-link-data-from-mysql-to-bigtable-for-scalability), July 2023)

## 8. Failures and growth
**What can go wrong**

| What happens | What users see | What helps | What that costs |
|---|---|---|---|
| An app server fails | Almost nothing. The other two carry the traffic. | Run one more app server than peak QPS needs. | One server is mostly idle. |
| The primary database fails | Reads and writes both fail until failover finishes. Amazon RDS says this typically takes 1 to 2 minutes. The simulator shows it as instant. ([Amazon RDS: failover times](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.Failover.html)) | Automatic failover to a standby. Our 99.9% target allows about 43 minutes of downtime a month. | A second database server. |
| The standby fails | Redirects still work. Creates pause, because replication is synchronous. The simulator doesn't show this. ([PostgreSQL: standby servers and synchronous replication](https://www.postgresql.org/docs/current/warm-standby.html)) | Replace the standby quickly, or run two standbys and wait for either one. | A pause in creates, or a third database server. |
| Someone deletes URLs by mistake | Those URLs stop working. Replication copies the mistake, so the standby doesn't help. | Backups with point-in-time recovery, and regular restore tests. | Storage, and time to test. |
| Two new URLs get the same code | Nothing. ([PostgreSQL: INSERT and ON CONFLICT](https://www.postgresql.org/docs/current/sql-insert.html)) | The database rejects the second one, and the app server retries with another code. | One retry, very rarely. |
| One URL becomes a hot key | Nothing at first, because the database already handles our whole read load. If this one URL outgrows it, redirects slow down for everyone. | Cache hot URLs in each app server with a TTL of a few seconds. Sharding doesn't help, because one URL lives on one shard. | A disabled URL may work for a few more seconds. |
| Someone tries random codes to find URLs | Nothing, but private pages may be found. In a study published in 2016, 42% of random 6-character bit.ly codes led to a real URL. ([Princeton CITP: scanning short links](https://blog.citp.princeton.edu/?p=11871)) | Rate-limit clients with many 404s, and tell users that a short URL is not access control. | Limits need care, because many real users can share one IP address. |

**When it grows**

- **Read QPS reaches the database's limit:** Add a cache, or read replicas if some replication lag is fine. Redirects are 99 of every 100 requests, so scale reads first.
- **Restoring a backup takes longer than you can accept, or the data outgrows one server:** Shard the database by code. Every redirect already carries the code, so it goes straight to the right shard.
- **Users around the world need lower latency:** Serve redirects from regions close to them. Network distance adds latency that a faster database can't remove.

**Designs that look fine but aren't**

| Design | What is wrong | Who catches it |
|---|---|---|
| URLs stored only in a cache | A cache may evict data. When it restarts or fills up, URLs disappear. | The simulator. Create a link: 0% succeed. Open a link: 0% succeed. |
| A single database server | It is a single point of failure. When it fails, every redirect fails, and URLs saved since the last backup are lost. | The simulator, when one Database dies. Create a link: 0% succeed. Open a link: 0% succeed. |
| App servers with no redundancy | Two servers handle normal peak traffic. When one fails, the other can't carry the full load. | The simulator, when one App Server dies. Create a link: 57% succeed. Open a link: 57% succeed. |
| Redirects served from a lagging replica | With replication lag, a URL opened right after it was created may return 404. | **Not the simulator.** We need a question for this one. |
| Asynchronous creates through a queue | Users get a URL before it is saved, so it may not work yet. With 35 write QPS at peak, there is nothing to gain. | **Not the simulator.** We need a question for this one. |

## 9. Running it
| Watch | What to measure | Act when |
|---|---|---|
| Latency | p95 redirect latency | It goes over 50 ms |
| Traffic | Read and write QPS | It nears 1.4 times our peak, where the database reaches its limit |
| Errors | Redirect error rate. A 404 for an unknown code is not our error | More than 1 in 1,000 fail, which is all that 99.9% allows |
| Fullness | Database CPU and disk utilisation | Either passes about 80%, because adding capacity takes time. The 80% is our choice |
| Copies | Health of each spare server and the standby, and the age of the last good backup | Any of them is unhealthy. Redirects still work, but the next failure could stop them |

- **Releasing a change:** Use a rolling deployment, one app server at a time. Two of the three can carry peak traffic. If the error rate rises, roll back.
- **Recovering data:** Take a backup every day, keep the database's change log for point-in-time recovery, and test restores. A backup that was never restored is only a hope.
- **Cost:** 7 servers: 2 load balancers, 3 app servers and 2 databases. The databases are likely to cost the most, because they need the most disk and memory. Check real prices with a provider.

## 10. Security and constraints
| What could happen | How we protect against it | What that costs |
|---|---|---|
| Someone hides a harmful page behind our URL | Scan new long URLs against a list of known harmful pages, and scan again later, because a page can turn harmful. Accept abuse reports, and disable harmful URLs. ([OWASP: redirects](https://cheatsheetseries.owasp.org/cheatsheets/Unvalidated_Redirects_and_Forwards_Cheat_Sheet.html)) | Scans take time and miss some pages. |
| Someone creates URLs far too fast | Rate-limit by account or IP address, and return 429. ([OWASP: API security top 10](https://owasp.org/API-Security/editions/2023/en/0x11-t10/)) | Limits can also stop real users who share one IP address. |
| Someone disables a URL without permission | Authenticate the caller and check their authorization on every request. Hiding the button is not enough. ([OWASP: API security top 10](https://owasp.org/API-Security/editions/2023/en/0x11-t10/)) | Authentication for the trust and safety team, and an audit log. |
| Someone guesses short codes | Use random codes, rate-limit clients with many 404s, and never call a short URL private. ([Princeton CITP: scanning short links](https://blog.citp.princeton.edu/?p=11871)) | None of this makes a short URL secret. |
| Someone saves a dangerous URL | Accept only http and https URLs, and refuse URLs that point to our own domain, which could cause a redirect loop. ([OWASP: redirects](https://cheatsheetseries.owasp.org/cheatsheets/Unvalidated_Redirects_and_Forwards_Cheat_Sheet.html)) | Some unusual but honest URLs are refused. |
| Someone reads or changes traffic in transit | Use TLS everywhere, and encrypt disks and backups. | Certificates and keys must be managed. |
| We leak personal data | Store as little as possible. An IP address can identify a person, so delete it soon. | Less detail when investigating abuse. |

| Constraint | What it changes |
|---|---|
| One region | If the whole region fails, redirects stop until it is back. We accept that at 99.9%. |
| A small team runs it | Fewer components are better. This is one more reason to leave out the cache and sharding. |
| Widely used tools | A relational database fits. A new kind of database would need a strong reason. |

## Recap: the last minute
- **Main choice:** One relational database with a standby, and random base62 codes.
- **What it gives up:** The standby serves no traffic, and creates pause if it fails.
- **Known weakness:** The database is about 70% utilised at peak. It is the first bottleneck.
- **What comes next:** Add a cache when read QPS grows, then shard when storage grows.

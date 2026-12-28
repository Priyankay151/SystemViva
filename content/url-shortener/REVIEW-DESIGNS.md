# URL shortener: designs

**Status: approved.** Made by `python -m app.packs review`. Change `pack.json`, not this file.

This is **one good design, not the only right one.**

## What the sizes are based on
Number needed = the work at the busiest time ÷ what one can handle, rounded up. Then we add spares until the design meets the 99.9% target.

| One of these | Handles, in our simulator |
|---|---|
| Load balancer | 50,000 requests a second |
| App server | 2,000 requests a second |
| Cache | 50,000 requests a second |
| Database | 5,000 requests a second |

These limits are chosen for teaching. Real ones depend on the machine and the work, so a real team measures them.

| Other assumptions | Value | Why |
|---|---|---|
| Time that opening must work | 99.9% of the time | The 99.9% target from the approved requirements. |
| Time that one server works | 99% of the time | Low on purpose: about 7 hours broken each month. We also assume servers fail separately, but real ones can fail together. |
| Space with indexes, compared with the links alone | 2 times | A rough guess for the index and unused space. |
| Most data we want on one database server | 2,000 GB | Servers can hold more, but backups and restores get slow. |
| How far a copy may be behind, if we don't wait for it | 1 second | A round number for teaching. It can be shorter or much longer. |
| Part of a day's opens to keep in the cache | 20% of them | A common starting guess. Measure it with real traffic. |
| Opens the cache answers | 80% of them | The simulator uses this too. Real ones vary a lot. |
| Speed of restoring a backup | 0.1 GB a second | A guess, to compare with the standby. Real speed must be tested. |
| Slow case for a load balancer | 2 ms | A guess. Measure it. |
| Slow case for our own code | 5 ms | A guess. It only checks and answers. |
| Slow case for a database lookup | 15 ms | A guess. Reading from disk is slower than reading from memory. |
| Slow case for a cache lookup | 2 ms | A guess. Everything is in memory. |
| One trip there and back between our servers | 1 ms | A guess for servers in one region. |

## 4. Data model
**Link**

- code: the short code, and the key we look links up by
- long_address: where the link goes
- status: on, or turned off
- created_at: when it was made
- made_by: who made it, if known

The code is the primary key, so the database itself refuses two links with the same code.

| What we look up | How often | What makes it fast |
|---|---|---|
| Find one link by its code | Very often: 3,472 a second at the busiest time | The primary key on code |
| Save a link if its code is free | 35 a second at the busiest time | The same key. A clash is refused, and the app tries another code |
| Turn a link off | Rarely | The same key |

## 5. API calls
**Create a short link.** `POST /api/links with the long address`

- 201 with the short link
- 400 if the address isn't a valid http or https address
- 429 if someone creates too many too fast

If the reply is lost and the person tries again, they get a second link. That is harmless here, because every request makes a new link anyway.

**Open a short link.** `GET /{code}`

- 302 with the long address, and Cache-Control: no-store
- 404 if there is no such link, or it is turned off

The browser then goes to the long address by itself. We never load that page.

**Turn a link off.** `POST /api/links/{code}/turn-off`

- 200 when it is off
- 403 if the caller isn't allowed
- 404 if there is no such link

Only our safety team can do this. The link stays in the database as turned off, so its code is never given to someone else.

## 6. High-level design: One database with a standby
The simplest design that meets every requirement, with no more parts than the numbers ask for.

```mermaid
flowchart LR
    users["Users"]
    lb["Load Balancer<br/>2 copies"]
    app["App Server<br/>3 copies"]
    db["Database<br/>1 main, 1 standby"]
    users --> lb
    lb --> app
    app --> db
```

#### How many of each, for our busiest traffic

| Part | What it must cope with | Needed | Spare | Total |
|---|---|---|---|---|
| Load Balancer | All requests: 3,507 ÷ 50,000 a second = 0.07, so 1 | 1 | 1 | **2** |
| App Server | All requests: 3,507 ÷ 2,000 a second = 1.75, so 2 | 2 | 1 | **3** |
| Database | All requests, answered by the main copy: 3,507 ÷ 5,000 a second = 0.70, so 1<br/>Links after 5 years, with indexes: 1,825 ÷ 2,000 GB = 0.91, so 1 | 1 | 1 | **2** |

**Why these spares?** We assume each server works 99% of the time. This is how often too few would be running:

| Part | With one spare fewer | With these spares |
|---|---|---|
| Load Balancer | 1.00% | 0.010% |
| App Server | 1.99% | 0.030% |
| Database | 1.00% | 0.010% |

Together, enough parts are running **99.95%** of the time. The target is 99.9%. Taking one spare away from any part would miss it. This leaves out the minute or two a standby needs to take over.

**Simulator:** passes at this traffic, and still passes after losing any one copy. Database is the first limit, at about 1.4 times our busiest traffic.

| Part | Why it is there | Without it |
|---|---|---|
| Load Balancer | Spreads requests over the app servers and stops using one that dies. | Users would have to know which app server is working. |
| App Server | Makes codes, checks addresses and answers with the redirect. It keeps no links itself, so any copy can answer any request. | Nothing would run our rules. |
| Database | Keeps every link safely and refuses a code that is already used. The standby holds the same links and takes over if the main copy dies. | Links would be lost. |

### Following each action
**Create a short link.**

1. Users → Load Balancer: Send the long address.
2. Load Balancer → App Server: Pass it to a working app server.
3. App Server → Database: After checking the address, pick 7 random symbols and save the link. If the code is taken, pick again.
4. Database → App Server: Confirm only when both the main copy and the standby have the link.
5. App Server → Users: Return the short link.

**Open a short link.**

1. Users → Load Balancer: Ask for the short link.
2. Load Balancer → App Server: Pass it to a working app server.
3. App Server → Database: Look up the code in the main copy, so a new link works straight away.
4. Database → App Server: Return the long address and whether the link is on.
5. App Server → Users: Answer 302 with the long address, or 404.

**Turn a link off.**

1. Users → Load Balancer: The safety team asks to turn off a code.
2. Load Balancer → App Server: Pass it to a working app server.
3. App Server → Database: After checking they are allowed, mark the link as turned off.
4. Database → App Server: Confirm that it is saved.
5. App Server → Users: Say it is off. The next person to open the link gets 404.

## 7. Choices
**Which kind of database?** A relational database, such as PostgreSQL or MySQL.

- Why: It meets every need below with its normal features, our links fit on one server, and many teams already know how to run it.
- What it costs: Splitting it into shards later is work we would have to do ourselves.
- Storage with a main copy and a standby: space for all links × space with indexes, compared with the links alone × 2 = 912.5 × 2 × 2 = **3,650 GB**. Ordinary disk space on two servers.
- Memory for one copy, if every link stayed in memory: space for all links × space with indexes, compared with the links alone = 912.5 × 2 = **1,825 GB**. Memory costs far more than disk, and most old links are rarely opened. This counts against an in-memory store.
- If every open were for the same link, compared with one DynamoDB partition: opens at the busiest time ÷ 3,000 = 3,472 ÷ 3,000 = **1.157 times its limit**. One partition gives 3,000 up-to-date reads a second. A very popular link could pass that, so a key-value store may still need a cache.
- Other options: A key-value store is just as right. Say which need made you choose, not which one is popular.

| Option | Finds a link by its code | Refuses a used code | Keeps a saved link if a server dies | New link works at once | Verdict |
|---|---|---|---|---|---|
| **Relational, such as PostgreSQL or MySQL** | Yes, with the primary key | Yes, with the primary key | Yes, if we wait for the standby | Yes, from the main copy | Our choice |
| **Key-value, such as DynamoDB** | Yes, this is what it is made for | Yes, if we ask it to check | Yes, it keeps copies in three places | Yes, if we ask for an up-to-date read. The default may be slightly old | Also right |
| **Document, such as MongoDB** | Yes, with an index | Yes, with a unique index | Yes, if most copies confirm. This is the usual default | Yes, from the main copy | Possible |
| **Wide-column, such as Cassandra** | Yes, with the code as the key | Yes, but with a slower kind of write | Yes, if most copies confirm | Yes, if most copies answer both writes and reads | Possible |
| **In-memory, such as Redis, as the only store** | Yes, very fast | Yes | **No.** With its usual settings, new links can be lost | Yes, from the main copy | Wrong here |

| Option | Choose it when | Its problem here |
|---|---|---|
| **Relational, such as PostgreSQL or MySQL** | The data fits on one server, or you will want to search it in new ways later. | Splitting it into shards takes planning. ([PostgreSQL: unique indexes](https://www.postgresql.org/docs/current/indexes-unique.html); [PostgreSQL: standby servers and synchronous replication](https://www.postgresql.org/docs/current/warm-standby.html)) |
| **Key-value, such as DynamoDB** | Links will outgrow one server, or you want the cloud provider to run it. | Up-to-date reads cost twice as much as the default ones, and new kinds of search need planning. ([DynamoDB: condition expressions](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Expressions.ConditionExpressions.html); [DynamoDB: read consistency](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.ReadConsistency.html); [DynamoDB: introduction](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Introduction.html); [DynamoDB: partition limits](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-design.html)) |
| **Document, such as MongoDB** | Your team already runs it, or each record has a different shape. | It works, but our links all have the same few fields, so its main strength isn't used. ([MongoDB: unique indexes](https://www.mongodb.com/docs/manual/core/index-unique/); [MongoDB: write concern](https://www.mongodb.com/docs/manual/reference/write-concern/)) |
| **Wide-column, such as Cassandra** | There are far more writes than one server can take, often in several regions. | Made for heavy writing, but we have only 35 creates a second. It is also more to run. ([Cassandra: INSERT IF NOT EXISTS](https://cassandra.apache.org/doc/latest/cassandra/developing/cql/dml.html); [Cassandra: consistency levels](https://cassandra.apache.org/doc/latest/cassandra/architecture/dynamo.html)) |
| **In-memory, such as Redis, as the only store** | The data can be lost or rebuilt, such as in a cache. | It breaks our rule that a saved link is never lost, and every link must fit in memory. It is a good cache. ([Redis: persistence](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/); [Redis: replication](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/)) |

**How do we make a code?** Pick 7 random symbols and let the database refuse a clash.

- Why: App servers don't need to agree with each other, and nobody can guess the next code.
- What it costs: About 1 new link in 1,930 needs a second try after five years.
- Codes with 5 symbols: symbols in a code to the power of 5 = 62 to the power of 5 = **916.1 million codes**. Fewer than our 1.825 billion links, so 5 is impossible.
- With 6 symbols, one clash in: symbols in a code to the power of 6 ÷ links after the planned years = 62 to the power of 6 ÷ 1.825 billion = **31.12 new links**. This would work too, but someone trying random codes would find a real link just as often.
- With 7 symbols, one clash in: symbols in a code to the power of 7 ÷ links after the planned years = 62 to the power of 7 ÷ 1.825 billion = **1,930 new links**. One more symbol makes clashes and lucky guesses 62 times rarer, so we choose 7.
- Second tries a day, after 5 years: new links a day × links after the planned years ÷ symbols in a code to the power of length of a code = 1 million × 1.825 billion ÷ 62 to the power of 7 = **518.2 tries**. So few that making codes in advance would save almost nothing.
- Largest time-based ID, compared with all 10-symbol codes: 2 to the power of 63 ÷ 62 to the power of 10 = **10.99 times as many**. So the longest of these codes need 11 symbols, not 7.
- Other options: Every option still needs the database to refuse a used code. That rule is what really keeps codes unique. ([PostgreSQL: INSERT and ON CONFLICT](https://www.postgresql.org/docs/current/sql-insert.html); [PostgreSQL: unique indexes](https://www.postgresql.org/docs/current/indexes-unique.html))

| Option | No two links share a code | The next code can't be worked out | Short | No extra part to keep running | Verdict |
|---|---|---|---|---|---|
| **Random symbols** | Yes, the database refuses a clash | Yes | Yes, 7 symbols | Yes | Our choice |
| **A counter, written in 62 symbols** | Yes | **No.** It is one higher | Yes, up to 6 symbols | Yes, one database can count | Wrong here |
| **A hash of the long address, cut short** | Yes, if the database refuses a clash | Mostly. Anyone who knows the long address can work out its code | Yes, 7 symbols | Yes | Possible |
| **Codes made in advance** | Yes, if each code is taken in one step | Yes, if they are random | Yes, 7 symbols | **No.** Unused codes must be stored and refilled | Possible |
| **Time-based IDs, such as Snowflake** | Yes, if each server has its own number and a correct clock | Partly. Codes made close together look alike | **No.** Up to 11 symbols | Partly. Servers need their own numbers | Possible |

| Option | Choose it when | Its problem here |
|---|---|---|
| **Random symbols** | You want the simplest option that is hard to predict. | A rare second try. ([PostgreSQL: INSERT and ON CONFLICT](https://www.postgresql.org/docs/current/sql-insert.html); [PostgreSQL: unique indexes](https://www.postgresql.org/docs/current/indexes-unique.html)) |
| **A counter, written in 62 symbols** | Guessing the next link does no harm. | Anyone can walk through every link and see how many we make. Writing the number in 62 symbols hides nothing. With many databases, the counter must be shared. ([PostgreSQL: sequences](https://www.postgresql.org/docs/current/sql-createsequence.html)) |
| **A hash of the long address, cut short** | The same address must always give the same link. | We want a new link each time, but the same address always gives the same code. Something extra must be mixed in. |
| **Codes made in advance** | Creates are so frequent that second tries slow you down. | One more part that can run out or break, to save very few second tries. |
| **Time-based IDs, such as Snowflake** | Many servers must make IDs in rough time order, and length doesn't matter. | The code is too long for a short link, and cutting it brings clashes back. ([Twitter's Snowflake, archived](https://github.com/twitter-archive/snowflake/blob/snowflake-2010/README.mkd)) |

**Which redirect do we use?** 302, with Cache-Control: no-store.

- Why: Browsers ask us every time, so a link we turn off stops working at once.
- What it costs: More requests reach us. Our numbers already allow for this, because they count every open.
- Longest a harmful link could keep working, if browsers remember it for a day: 24 × 60 × 60 ÷ 3,600 = **24 hours**. Far too long for a harmful page, so browsers must not remember it.
- Other options: The number says what kind of move it is. Cache-Control says whether browsers may remember it. They are two separate choices. ([RFC 9110: HTTP status codes](https://www.rfc-editor.org/rfc/rfc9110.txt), June 2022; [RFC 9111: HTTP caching](https://www.rfc-editor.org/rfc/rfc9111.txt), June 2022)

| Option | What it means | If we send no caching rule | A turned-off link stops at the next open | Verdict |
|---|---|---|---|---|
| **302 with no-store** | Moved for now | Browsers shouldn't reuse it | Yes | Our choice |
| **307 with no-store** | Moved for now | Browsers shouldn't reuse it | Yes | Also right |
| **301 or 308 with no-store** | Moved for good | Browsers may remember it | Yes, because no-store forbids remembering | Possible |
| **301 or 308, remembered for a day** | Moved for good | Browsers may remember it | **No.** It can keep working for up to a day | Wrong here |

| Option | Choose it when | Its problem here |
|---|---|---|
| **302 with no-store** | Links can be turned off or changed, or you count opens. | Every open reaches us. ([RFC 9110: HTTP status codes](https://www.rfc-editor.org/rfc/rfc9110.txt), June 2022; [RFC 9111: HTTP caching](https://www.rfc-editor.org/rfc/rfc9111.txt), June 2022) |
| **307 with no-store** | You also redirect forms, because 307 never changes the kind of request. | Nothing for us. Opening a link is always a simple GET, so 302 and 307 act the same. ([RFC 9110: HTTP status codes](https://www.rfc-editor.org/rfc/rfc9110.txt), June 2022) |
| **301 or 308 with no-store** | The move really is for good. | It works, but it says something untrue: our links can be turned off. ([RFC 9110: HTTP status codes](https://www.rfc-editor.org/rfc/rfc9110.txt), June 2022; [RFC 9111: HTTP caching](https://www.rfc-editor.org/rfc/rfc9111.txt), June 2022) |
| **301 or 308, remembered for a day** | Links never change and are never turned off. It then saves many requests. | We can't reach into someone's browser to remove it. ([RFC 9110: HTTP status codes](https://www.rfc-editor.org/rfc/rfc9110.txt), June 2022; [RFC 9111: HTTP caching](https://www.rfc-editor.org/rfc/rfc9111.txt), June 2022) |

**Which copy of the database answers opens?** The main copy.

- Why: A link must work straight after it is made, and one copy can handle our traffic in this model.
- What it costs: The standby does no useful work until something breaks.
- How busy the main copy is: (creates at the busiest time + opens at the busiest time) ÷ what one database handles = (34.72 + 3,472) ÷ 5,000 = **70.1% of its limit**. About 70%, so one copy is enough, with some room left.
- Other options: Read copies help when opens outgrow one database, but they can be slightly behind. ([PostgreSQL: standby servers and synchronous replication](https://www.postgresql.org/docs/current/warm-standby.html))

**When do we tell someone their link is saved?** After the main copy and the standby both have it.

- Why: A saved link must never be lost, even if the main copy dies a moment later.
- What it costs: Creating is a little slower, and it pauses while a broken standby is replaced. Our 99.9% target covers opening, not creating.
- Links we could lose if we didn't wait: creates at the busiest time × how far a copy may be behind, if we don't wait for it = 34.72 × 1 = **34.72 links**. Each one was promised to someone. Losing none is worth a slightly slower create.
- Other options: Not waiting is faster, but the newest links can be lost when the main copy dies. ([PostgreSQL: standby servers and synchronous replication](https://www.postgresql.org/docs/current/warm-standby.html))

**Will opening feel instant?** It should, but only a test can prove it.

- Why: An open takes few steps, and it finds the link by its key.
- What it costs: These are guesses for slow cases, so they don't prove the target.
- Time on our side: slow case for a load balancer + one trip there and back between our servers + slow case for our own code + one trip there and back between our servers + slow case for a database lookup = 2 + 1 + 5 + 1 + 15 = **24 ms**. Under half of the 50 ms we allow, so there is room for surprises.
- Time with a cache, when it has the link: slow case for a load balancer + one trip there and back between our servers + slow case for our own code + one trip there and back between our servers + slow case for a cache lookup = 2 + 1 + 5 + 1 + 2 = **11 ms**. Faster, but the target is already met without it.
- Other options: If a test shows more than 50 ms, first check that the lookup uses the key, then consider a cache. People far away also wait for distance, which this leaves out.

**Do we need a cache?** Not at this size.

- Why: One database copy can answer every open, and one part less means one thing less to break or go out of date.
- What it costs: The database does all the work, so watch how busy it is.
- How much busier before the database is full: what one database handles ÷ (creates at the busiest time + opens at the busiest time) = 5,000 ÷ (34.72 + 3,472) = **1.426 times our busiest traffic**. Plan the cache before traffic grows this much.
- What the database would do with a cache: creates at the busiest time + opens at the busiest time × (1 - opens the cache answers) = 34.72 + 3,472 × (1 - 0.8) = **729.2 requests a second**. A cache would help a lot, but it solves a problem we don't have yet.
- Memory it would need, at most: new links a day × opens for each link × part of a day's opens to keep in the cache × space for one link ÷ 1 billion = 1 million × 100 × 0.2 × 500 ÷ 1 billion = **10 GB**. Fits on one server. This is a high guess, because it treats every open as a different link.
- Other options: Adding one early is not wrong. It makes opens faster, but a turned-off link must then be removed from two places. ([Amazon Builders' Library: caching challenges](https://aws.amazon.com/builders-library/caching-challenges-and-strategies/))

**Do we need shards?** Not in the five years we plan for.

- Why: The links fit on one server, and there are few writes.
- What it costs: After five years the server is nearly full, so plan the split before then.
- Space after 5 years, with indexes: space for all links × space with indexes, compared with the links alone = 912.5 × 2 = **1,825 GB**. Just under the 2,000 GB we allow on one server.
- How busy writes keep the database: creates at the busiest time ÷ what one database handles = 34.72 ÷ 5,000 = **0.694% of its limit**. Under 1%, so writes are no reason to split.
- Other options: Splitting from the start avoids moving data later, but it is more work every day until then.

**Is one standby enough?** Yes, if it takes over by itself.

- Why: Fixing a database by hand would use up the whole month's allowance.
- What it costs: A second server that mostly waits.
- Time opening may fail each month: 30 × 24 × 60 × (1 - time that opening must work) = 30 × 24 × 60 × (1 - 0.999) = **43.2 minutes**. This is what 99.9% allows.
- Time to restore from a backup instead: space for all links × space with indexes, compared with the links alone ÷ speed of restoring a backup ÷ 60 = 912.5 × 2 ÷ 0.1 ÷ 60 = **304.2 minutes**. About 5 hours, far more than we allow. A standby takes over in about 1 to 2 minutes.
- Other options: Two standbys would keep creating links even while one is broken. That is worth it if creating must also work 99.9% of the time. ([Amazon RDS: failover times](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.Failover.html))

## Other good designs
Learners who draw one of these are not marked wrong.

### Add a cache
App servers look in a cache first, and in the database only if the link isn't there. Sized for the same links opened twice as often, because at our traffic a cache isn't needed.

```mermaid
flowchart LR
    users["Users"]
    lb["Load Balancer<br/>2 copies"]
    app["App Server<br/>6 copies"]
    cache["Cache<br/>2 copies"]
    db["Database<br/>1 main, 1 standby"]
    users --> lb
    lb --> app
    app --> db
    app --> cache
```

#### How many of each, for 2 times our busiest traffic

| Part | What it must cope with | Needed | Spare | Total |
|---|---|---|---|---|
| Load Balancer | All requests: 7,014 ÷ 50,000 a second = 0.14, so 1 | 1 | 1 | **2** |
| App Server | All requests: 7,014 ÷ 2,000 a second = 3.51, so 4 | 4 | 2 | **6** |
| Cache | All opens: 6,944 ÷ 50,000 a second = 0.14, so 1 | 1 | 1 | **2** |
| Database | All creates, and the opens the cache misses: 1,458 ÷ 5,000 a second = 0.29, so 1<br/>Links after 5 years, with indexes: 1,825 ÷ 2,000 GB = 0.91, so 1 | 1 | 1 | **2** |

**Why these spares?** We assume each server works 99% of the time. This is how often too few would be running:

| Part | With one spare fewer | With these spares |
|---|---|---|
| Load Balancer | 1.00% | 0.010% |
| App Server | 0.10% | 0.002% |
| Cache | 1.00% | 0.010% |
| Database | 1.00% | 0.010% |

Together, enough parts are running **99.97%** of the time. The target is 99.9%. Taking one spare away from any part would miss it. This leaves out the minute or two a standby needs to take over.

**Simulator:** passes at this traffic, and still passes after losing any one copy. App Server is the first limit, at about 3.5 times our busiest traffic.

- Right when: Opens outgrow what one database can answer, or tests show it is too slow.
- What it costs: A turned-off link can keep working until it leaves the cache, so remove it from the cache too. At this size the database can't cope alone, so losing both cache copies takes the service down. ([Amazon Builders' Library: caching challenges](https://aws.amazon.com/builders-library/caching-challenges-and-strategies/))

### Split the links into shards
A database split by code, with a main copy and a standby for each shard. Sized for ten times the links and opens, because at our size one shard is enough. Many key-value stores work in a similar way.

```mermaid
flowchart LR
    users["Users"]
    lb["Load Balancer<br/>2 copies"]
    app["App Server<br/>21 copies"]
    db["Link Store<br/>10 shards, each with 1 main, 1 standby"]
    users --> lb
    lb --> app
    app --> db
```

#### How many of each, for 10 times our busiest traffic

| Part | What it must cope with | Needed | Spare | Total |
|---|---|---|---|---|
| Load Balancer | All requests: 35,069 ÷ 50,000 a second = 0.70, so 1 | 1 | 1 | **2** |
| App Server | All requests: 35,069 ÷ 2,000 a second = 17.53, so 18 | 18 | 3 | **21** |
| Link Store | All requests, answered by the main copy: 35,069 ÷ 5,000 a second = 7.01, so 8<br/>Links after 5 years, with indexes: 18,250 ÷ 2,000 GB = 9.12, so 10 | 10 | 1 for each shard | **10 shards × 2 copies = 20** |

**Why these spares?** We assume each server works 99% of the time. This is how often too few would be running:

| Part | With one spare fewer | With these spares |
|---|---|---|
| Load Balancer | 1.00% | 0.010% |
| App Server | 0.10% | 0.005% |
| Link Store | 1.00% | 0.010% |

Together, enough parts are running **99.97%** of the time. The target is 99.9%. Taking one spare away from any part would miss it. This leaves out the minute or two a standby needs to take over.

**Simulator:** passes at this traffic, and still passes after losing any one copy. App Server is the first limit, at about 12.1 times our busiest traffic.

- Right when: Storage, writes or restore time outgrow one database. By our numbers that starts just after five years, or sooner if links grow faster.
- What it costs: More to run and more ways to fail. It must still refuse a used code in one step, and a new link must be read from an up-to-date copy. ([Bitly: moving link data from MySQL to Bigtable](https://cloud.google.com/blog/products/databases/bitly-migrates-link-data-from-mysql-to-bigtable-for-scalability), July 2023)

## 8. Failures and growth
**What can go wrong**

| What happens | What users see | What helps | What that costs |
|---|---|---|---|
| An app server dies | Almost nothing. The other two carry the traffic. | Keep one more app server than the busiest time needs. | One server is mostly spare. |
| The main database copy dies | Creating and opening both fail while the standby takes over. One cloud provider says this usually takes 1 to 2 minutes. The simulator shows it as instant. ([Amazon RDS: failover times](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.Failover.html)) | A standby that takes over by itself. Our 99.9% target allows about 43 minutes a month. | A second database server. |
| The standby dies | Opening still works. Creating pauses, because we promised to save every link in two places. The simulator doesn't show this. ([PostgreSQL: standby servers and synchronous replication](https://www.postgresql.org/docs/current/warm-standby.html)) | Replace the standby quickly, or keep two standbys and wait for either one. | A pause in creating, or a third database server. |
| Someone deletes links by mistake | Those links stop working. The standby copies the mistake, so it doesn't help. | Backups, and practice at restoring them. | Storage, and time to test. |
| Two new links get the same code | Nothing. ([PostgreSQL: INSERT and ON CONFLICT](https://www.postgresql.org/docs/current/sql-insert.html)) | The database refuses the second one, and the app tries another code. | One extra try, very rarely. |
| One link becomes very popular | Nothing at first, because the database already copes with all our opens. If this one link outgrows it, opening gets slow for everyone. | Let each app server remember popular links for a few seconds. Adding shards doesn't help, because one link lives on one shard. | A turned-off link may work for a few more seconds. |
| Someone tries random codes to find links | Nothing, but private pages may be found. In one study, 42% of random 6-symbol bit.ly codes led to a real address. ([Princeton CITP: scanning short links](https://blog.citp.princeton.edu/?p=11871)) | Limit people who hit many missing links, and tell users that a short link is not a lock. | Limits need care, because many real people can share one address. |

**When it grows**

- **Opens reach the database's limit:** Add a cache, or read copies if a short delay is fine. Opens are 99 of every 100 requests, so help reading first.
- **Restoring a backup takes longer than you can accept, or the links outgrow one server:** Split the links into shards by code. Every open already has the code, so it goes straight to the right shard.
- **People around the world need faster opens:** Answer from places close to them. Distance adds delay that a faster database can't remove.

**Designs that look fine but aren't**

| Design | What is wrong | Who catches it |
|---|---|---|
| Links kept only in a cache | A cache is allowed to forget. When it restarts or fills up, links disappear. | The simulator. Create a link: 0% succeed. Open a link: 0% succeed. |
| One copy of the database | When it dies, nobody can open any link, and links saved since the last backup are gone. | The simulator, when one Database dies. Create a link: 0% succeed. Open a link: 0% succeed. |
| Just enough app servers | Two servers cope on a normal day. When one dies, the other can't carry all the traffic. | The simulator, when one App Server dies. Create a link: 57% succeed. Open a link: 57% succeed. |
| Opening links from a delayed copy | The read copy is slightly behind, so a link opened straight after it was made may not be found. | **Not the simulator.** We need a question for this one. |
| Saving links later, through a queue | People get their link before it is saved, so it may not work yet. With 35 creates a second there is nothing to gain. | **Not the simulator.** We need a question for this one. |

## 9. Running it
| Watch | What to measure | Act when |
|---|---|---|
| Latency | How long opens take, for 95 of every 100 | It goes over 50 ms |
| Traffic | Opens and creates a second | It nears 1.4 times our busiest time, where the database reaches its limit |
| Errors | Opens that fail because of us. A missing link is not our error | More than 1 in 1,000 fail, which is all that 99.9% allows |
| Fullness | How busy the database is, and how full its disk is | Either passes about 80%, because a fix takes time. The 80% is our choice |
| Copies | Whether each spare and the standby are healthy, and the age of the last good backup | Any spare is missing. Links still open, but the next failure could stop them |

- **Releasing a change:** Change one app server at a time. Two of the three can carry the busiest traffic. If errors rise, go back to the old version.
- **Recovering data:** Make a backup every day, keep the database's change log, and practise restoring. A backup that was never restored is only a hope.
- **Cost:** 7 servers: 2 load balancers, 3 app servers and 2 databases. The databases are likely to cost the most, because they need the most disk and memory. Check real prices with a provider.

## 10. Security and constraints
| What could happen | How we protect against it | What that costs |
|---|---|---|
| Someone hides a harmful page behind our link | Check new addresses against a list of known harmful pages, and check again later, because a page can turn bad. Let people report links, and turn them off. ([OWASP: redirects](https://cheatsheetseries.owasp.org/cheatsheets/Unvalidated_Redirects_and_Forwards_Cheat_Sheet.html)) | Checks take time and miss some pages. |
| Someone creates links far too fast | Limit how many each person or network address can make, and answer 429. ([OWASP: API security top 10](https://owasp.org/API-Security/editions/2023/en/0x11-t10/)) | Limits can also stop real people who share one address. |
| Someone turns off a link without permission | Check who is asking, and what they are allowed to do, on every call. Hiding the button is not enough. ([OWASP: API security top 10](https://owasp.org/API-Security/editions/2023/en/0x11-t10/)) | A login for the safety team, and a record of who did what. |
| Someone guesses links | Use random codes, slow down people who hit many missing links, and never call a link private. ([Princeton CITP: scanning short links](https://blog.citp.princeton.edu/?p=11871)) | None of this makes a link secret. |
| Someone saves a dangerous address | Accept only http and https addresses, and refuse links back to ourselves, which could loop. ([OWASP: redirects](https://cheatsheetseries.owasp.org/cheatsheets/Unvalidated_Redirects_and_Forwards_Cheat_Sheet.html)) | Some unusual but honest links are refused. |
| Someone reads or changes traffic on the way | Use HTTPS everywhere, and encrypt disks and backups. | Certificates and keys must be looked after. |
| We leak personal details | Store as little as possible. A network address can point to a person, so delete it soon. | Less detail when looking into abuse. |

| Constraint | What it changes |
|---|---|
| One region | If the whole region fails, links stop opening until it is back. We accept that at 99.9%. |
| A small team runs it | Fewer parts is better. This is one more reason to leave out the cache and shards. |
| Common, well-known tools | A relational database fits. A new kind of database would need a strong reason. |

## Recap: the last minute
- **Main choice:** One relational database with a standby, and random codes.
- **What it gives up:** The standby mostly waits, and creating pauses if it breaks.
- **Known weakness:** The database is about 70% busy at the busiest time. It is the first part to run out.
- **What comes next:** Add a cache when opens grow, then shards when storage grows.

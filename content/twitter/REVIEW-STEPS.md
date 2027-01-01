# Twitter app: the first three steps

**Status: approved.** Made by `python -m app.practice review`. Change `practice.json`, not this file.

## 1. Functional requirements
| Feature | We say | Feedback |
|---|---|---|
| Create a post. | Must have | Without posts, there is nothing to read. |
| Follow and unfollow an account. | Must have | Following decides whose posts appear in each feed. |
| Load the home feed. | Must have | This is most of the traffic, by far. |
| Delete a post. | We include it | Easy to forget. A post can be in many feeds, and a deleted one must not be shown again. |
| Ranking the feed. | Fine to leave out | If you add it, each feed load needs more work, because the best order depends on the reader. |
| Likes, replies and reposts. | Fine to leave out | If you add them, popular posts get many writes to the same counter. |
| Direct messages. | Fine to leave out | If you add them, you need a separate design for private delivery. |
| Search and trends. | Fine to leave out | If you add them, you need a separate search system for all posts. |

## 2. Non-functional requirements
**Scalability: How many years of posts should the design hold?**

| Option | We say | Feedback |
|---|---|---|
| 1 year | Also fine | Less to store, but you must plan again soon. |
| 5 years | Our choice | Long enough to show what grows, without guessing too far ahead. |
| 10 years | Also fine | Safer, but a forecast that far ahead is likely to be wrong. |

**Performance: We expect about 5 million new posts and 100 million feed loads a day. Is this app read-heavy or write-heavy?**

| Option | We say | Feedback |
|---|---|---|
| Read-heavy | Our choice | People open their feed far more often than they post, so make each feed load cheap. |
| Write-heavy | Poor fit here | People open their feed far more often than they post. But one post must reach many feeds, so keep an eye on the work behind each write. |
| Balanced | Poor fit here | Some systems are. Here, people open their feed far more often than they post. |

**Latency: What server-side p95 latency would you target for the first page of a feed?**

| Option | We say | Feedback |
|---|---|---|
| Under 3 seconds | Poor fit here | Users open their feed many times a day, and would wait each time. |
| Under 1 second | Also fine | Users notice it, but it is easier to reach. It leaves more time to build each feed. |
| Under 300 ms | Our choice | The feed feels quick. To meet it, a load must need few queries, or run them in parallel. |

**Availability: What availability target would you set for loading the feed?**

| Option | We say | Feedback |
|---|---|---|
| 99% | Poor fit here | That allows about 432 minutes of downtime a month, which is over 7 hours. |
| 99.9% | Our choice | That allows about 43 minutes of downtime a month. Every component needs redundancy. |
| 99.99% | Also fine | That allows about 4.3 minutes of downtime a month. One slow failover can use most of it, so it costs much more. |

**Reliability: One server fails at peak. What should users see?**

| Option | We say | Feedback |
|---|---|---|
| An error, until it is repaired | Poor fit here | One failed server would stop the feed for everyone who depends on it. |
| A feed that still loads, even if it is slightly old | Our choice | A slightly old feed is better than an error. This needs redundancy, with no single point of failure. |
| Nothing, until every post is up to date | Poor fit here | Users would rather see most of the posts now than wait for all of them. |

**Durability: A user sees that their post was published. Can that post be lost?**

| Option | We say | Feedback |
|---|---|---|
| Yes, they can write it again | Poor fit here | Users expect a published post to stay. Many don't keep a copy. |
| Only the last few seconds of posts | Poor fit here | Followers may already have seen that post. Losing it looks like a serious fault. |
| No | Our choice | A feed can be rebuilt from posts, but nothing can rebuild a post. Replicate each post before you confirm it. In interview terms, the RPO for posts is zero. |

**Consistency: How soon must followers see a new post?**

| Option | We say | Feedback |
|---|---|---|
| Immediately | Also fine | Fan-out on read can do this, because it builds each feed from the latest posts. With fan-out on write, updating every feed takes time, and the author shouldn't wait for it. |
| Within about 5 seconds | Our choice | Followers hardly notice the delay, so this work can happen after the post is saved. This is eventual consistency. Authors must still see their own post at once, which is called read-your-writes consistency. |
| Within an hour | Poor fit here | People follow news and conversations as they happen, so an hour is too old. |

## 3. Numbers
One estimation sheet. Shown here with our own assumptions. Learners can change them, and every line follows.

| Estimate | About | What it decides |
|---|---|---|
| Peak QPS (reads + writes) | 3,600 QPS | How many app servers you need. In our model, one handles about 2,000 QPS |
| Database queries with fan-out on read | 69,000 QPS | Whether the database can build each feed when it is opened |
| Cache QPS with fan-out on write | 42,000 QPS | How many cache servers you need to update feeds and load them |
| Storage for posts | 9,100 GB | Whether the posts must be sharded |

The second and third lines are two ways to fill a feed. Fan-out on read builds a feed when a user opens it. Fan-out on write adds each new post to its followers' feeds. Compare each line with what one server can handle, not with each other, because a cache handles far more QPS than a database.

**The working**, one click away:

- Average write QPS: new posts per day ÷ 86,400 = 5 million ÷ 86,400 = 57.87 QPS
- Peak write QPS: average write QPS × peak-to-average ratio = 57.87 × 3 = 173.6 QPS
- Peak feed loads: peak write QPS × feed loads per post = 173.6 × 20 = 3,472 QPS
- Peak QPS (reads + writes): peak write QPS + peak feed loads = 173.6 + 3,472 = 3,646 QPS
- Database queries with fan-out on read: peak feed loads × database queries to build one feed = 3,472 × 20 = 69,444 QPS
- Feed updates with fan-out on write: peak write QPS × average followers per post = 173.6 × 200 = 34,722 updates per second
- Cache QPS with fan-out on write: feed updates with fan-out on write + 2 × peak feed loads = 34,722 + 2 × 3,472 = 41,667 QPS
- Total posts stored: new posts per day × 365 × years to plan for = 5 million × 365 × 5 = 9.125 billion posts
- Storage for posts: total posts stored × storage per post ÷ 1 billion = 9.125 billion × 1,000 ÷ 1 billion = 9,125 GB

**What we skip**

- **Photo storage:** Photos need far more room than text, so they go to object storage whatever the exact number is.
- **Cache memory:** You need it only if you keep feeds in a cache. Then multiply the number of active users by the size of one feed.
- **Totals per month:** They change no decision. Servers are sized for the peak second.

**With fan-out on read, the database gets about 69,000 QPS at peak. What does that tell you?**

We assume about 20 database queries for each feed, whatever the number of followers. In our model, one database handles about 5,000 QPS.

| Option | We say | Feedback |
|---|---|---|
| We need more storage | Not this one | QPS says how busy the database is, not how much it stores. Storage comes from the number of posts and the size of each. |
| One database can handle the queries | Not this one | That is more than one database can handle. You could add shards and a cache, or use fan-out on write. Each has a cost. |
| One database can't handle the queries | Right | That is more than one database can handle. You could add shards and a cache, or use fan-out on write. Each has a cost. |

- Close to the limit: That is close to one database's limit. It may be enough for now, but plan for more feed loads.
- Over the limit: That is more than one database can handle. You could add shards and a cache, or use fan-out on write. Each has a cost.

**With fan-out on write, the cache gets about 42,000 QPS at peak. What does that tell you?**

That is one update for each follower of each new post, plus two lookups for each feed load. In our model, one cache server handles about 50,000 QPS.

| Option | We say | Feedback |
|---|---|---|
| One cache server can handle it | Right | That is close to one cache server's limit. One may be enough for now, but plan to split the feeds across more. You also need a spare in case one fails. |
| We need more app servers | Not this one | App servers are sized by the requests that users send. This is the work that the cache does behind them. |
| The feeds need several cache servers | Close | That is close to one cache server's limit. One may be enough for now, but plan to split the feeds across more. You also need a spare in case one fails. |

- Close to the limit: That is close to one cache server's limit. One may be enough for now, but plan to split the feeds across more. You also need a spare in case one fails.
- Over the limit: That is more than one cache server can handle, so split the feeds across several.

**After 5 years, the posts need about 9,100 GB. What does that tell you?**

We allow 2,000 GB on one database server, so that backups and restores stay fast. The total is for one copy. Each replica needs the same space again, on another server.

| Option | We say | Feedback |
|---|---|---|
| The posts must be sharded | Right | This is more than one server should hold, so the posts must be sharded. The shard key is hard to change later, so choose it with care. |
| We need more app servers | Not this one | App servers are stateless, so they don't store posts. Storage has no effect on QPS. |
| The posts fit on one server | Not this one | This is more than one server should hold, so the posts must be sharded. The shard key is hard to change later, so choose it with care. |

- Close to the limit: That is close to the limit. One server may be enough for now, but plan to shard as posts grow.
- Over the limit: This is more than one server should hold, so the posts must be sharded. The shard key is hard to change later, so choose it with care.

**One account has 5 million followers. With fan-out on write, can one cache server update all their feeds within 5 seconds?** (experienced only)

We use our own 5-second target here, whatever you chose earlier. In our model, one cache server can do about 250,000 feed updates in that time.

| Option | We say | Feedback |
|---|---|---|
| Yes, like any other account | Not this one | It would need about 100 seconds, and other posts would wait behind this one. More servers would help, but only a few accounts need them. So very large accounts usually get a different plan. |
| No, very large accounts need another plan | Right | It would need about 100 seconds, and other posts would wait behind this one. More servers would help, but only a few accounts need them. So very large accounts usually get a different plan. |
| Yes, if we add app servers | Not this one | App servers aren't the limit here. The time goes into updating 5 million feeds. |

- Close to the limit: One cache server can only just do that in time.
- Over the limit: It would need about 100 seconds, and other posts would wait behind this one. More servers would help, but only a few accounts need them. So very large accounts usually get a different plan.

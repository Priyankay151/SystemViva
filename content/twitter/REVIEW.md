# Twitter app: requirements and numbers

**Status: approved.** Made by `python -m app.packs review`. Change `pack.json`, not this file.

Design a service where people publish short posts, follow other accounts, and read a home feed of the newest posts from the accounts they follow.

## 1. Functional requirements
**What users can do**

- **Create a post.** A short text, sometimes with a photo.
- **Follow and unfollow an account.** Following decides whose posts appear in the feed.
- **Load the home feed.** The newest posts from the accounts a user follows, one page at a time.
- **Delete a post.** A user can take back their own post, and it must disappear for everyone.

**Left out on purpose**

- **Ranking the feed.** A good follow-up. We show the newest posts first, and ranking would need more work on every load.
- **Likes, replies and reposts.** A good follow-up, because their counters receive many writes.
- **Direct messages.** A different system, with its own delivery rules.
- **Search and trends.** They need a separate search system for all posts.
- **Multi-region deployment.** Nothing in the requirements needs it.

**Questions a learner should ask first**

| Question | Our answer | If the answer were different |
|---|---|---|
| What traffic should we expect each day? | 5 million new posts and 100 million feed loads. | With a few thousand users, one database could build each feed when it is opened. |
| Is the feed in time order, or ranked? | Newest first. | Ranking depends on the reader and changes often, so a feed prepared earlier is less useful. |
| How many followers can one account have? | About 200 on average, and up to 5 million. | With a limit of a few thousand, one method would work for every account. |
| How soon must followers see a new post? | Within about 5 seconds for most followers. The author sees it at once. | If a minute were fine, fewer servers could spread the work over a longer time. |
| Who can read a post? | Anyone. All posts are public. | With private accounts, each load must also check who may see the post. |
| Can posts include photos or videos? | Photos, but not videos. | Video needs processing and streaming, which is a much bigger design. |
| Can users delete or edit a post? | They can delete it, but not edit it. | With editing, every stored copy of the text must be updated too. |
| What constraints must we work within? | One region, a small team, and widely used tools. | A fixed budget, or a law about where data is stored, can rule out a design. |

## 2. Non-functional requirements
| Goal | Our target | Why | What it decides |
|---|---|---|---|
| **Scalability** | Room for 9.1 billion posts after 5 years, with a plan for more. | Posts are kept, so storage only grows. | Whether one database is enough, or we need sharding. |
| **Performance** | 3,500 read QPS and 174 write QPS at peak. | This is the throughput the system must handle. | How many app servers we need, and when each feed is built. |
| **Latency** | Server-side p95 latency under 300 ms for the first page of a feed. This target is an assumption. | Loading the feed is what users do most. | Whether we build a feed when it is opened, or prepare it earlier. |
| **Availability** | The feed loads 99.9% of the time. This target is an assumption. | A slightly old feed is better than an error page. | How much redundancy each component needs. |
| **Reliability** | Losing any one server must not stop the feed for more than a few minutes. | Servers fail. The service must recover without anyone stepping in. | No single point of failure, and a way to rebuild a lost feed. |
| **Durability** | A published post is never lost. | A feed can be rebuilt from posts, but nothing can rebuild a post. | Synchronous replication before we confirm a post. |
| **Consistency** | Authors see their own post at once. Most followers see it within about 5 seconds. A deleted post is not shown again. | A short delay in a feed is hard to notice, but a missing post of your own looks like lost data. | The feed can use eventual consistency, so the work after a post can be asynchronous. |

## 3. Numbers
**Assumptions.** These are chosen for learning. They are not facts about a real company.

| What | Value | Why |
|---|---|---|
| New posts per day | 5 million posts | About one post for every two daily users, if 10 million people use the app each day. |
| Feed loads per post | 20 loads | This makes the system read-heavy, with 100 million feed loads a day. |
| Peak-to-average ratio | 3 times | Traffic is not even through the day. Three is a common starting guess. |
| Average followers per post | 200 followers | Each post must reach this many feeds. Real accounts vary widely. |
| Followers of the largest account | 5 million followers | A few accounts are far above the average, and they need a separate plan. |
| Daily users | 10 million users | We keep a prepared feed for each of them, not for inactive users. |
| Post IDs kept in each feed | 500 posts | Few people scroll further. Older posts can come from the database. |
| Storage per feed entry | 20 bytes | A post ID, its author ID and a little extra. |
| Database queries to build one feed | 20 queries | A feed needs recent posts from about 200 accounts. We assume that they are grouped into about 20 queries. |
| Years to plan for | 5 years | Posts are kept, so storage only grows. |
| Storage per post | 1,000 bytes | The text, IDs, timestamps and indexes. Photos are stored separately. |
| Posts with a photo | 0.2 of all posts | One post in five. |
| Storage per photo | 1 MB | Including the smaller versions that we make of it. |

**Calculations**

| What | Working | Result | What it tells us |
|---|---|---|---|
| Average write QPS | new posts per day ÷ 86,400 = 5 million ÷ 86,400 | **57.87 QPS** | Small. There are 86,400 seconds in a day, and the estimates below build on this one. |
| Peak write QPS | average write qps × peak-to-average ratio = 57.87 × 3 | **173.6 QPS** | Few writes, so saving posts is not the bottleneck. |
| Peak feed loads | peak write qps × feed loads per post = 173.6 × 20 | **3,472 QPS** | The system is read-heavy, so make loading a feed cheap. |
| Database queries with fan-out on read | peak feed loads × database queries to build one feed = 3,472 × 20 | **69,444 QPS** | Far more than one database server can handle, so this method needs many servers. |
| Feed updates with fan-out on write | peak write qps × average followers per post = 173.6 × 200 | **34,722 updates per second** | A lot of small writes, but a cache can handle them, and each load needs only two lookups. |
| Memory for prepared feeds | daily users × post ids kept in each feed × storage per feed entry ÷ 1 billion = 10 million × 500 × 20 ÷ 1 billion | **100 GB** | It fits in the memory of a few cache servers, because a feed holds post IDs and not the posts. |
| Total posts stored | new posts per day × 365 × years to plan for = 5 million × 365 × 5 | **9.125 billion posts** | Each one needs a unique ID that sorts by time. |
| Storage for posts | total posts stored × storage per post ÷ 1 billion = 9.125 billion × 1,000 ÷ 1 billion | **9,125 GB** | More than one database server should hold, so plan to shard. |
| New photos per day | new posts per day × posts with a photo × storage per photo ÷ 1,000 = 5 million × 0.2 × 1 ÷ 1,000 | **1,000 GB** | Far more than the text, so photos go to object storage, not the database. |

**Compared with the real world**

- A 2013 summary of a Twitter engineering talk gives 150 million active users and 300,000 feed reads a second. Our numbers are much smaller. ([High Scalability: the architecture Twitter uses to deal with 150M active users](https://highscalability.com/the-architecture-twitter-uses-to-deal-with-150m-active-users/), July 2013)
- The same summary gives 400 million tweets and 30 billion feed deliveries a day. That is about 75 deliveries for each tweet, so our 200 is on the high side. ([High Scalability: the architecture Twitter uses to deal with 150M active users](https://highscalability.com/the-architecture-twitter-uses-to-deal-with-150m-active-users/), July 2013)
- Twitter prepared feeds in advance for years. In 2023 it wrote that it had stopped using that service for posts from accounts you follow. Both methods have been used at very large scale. ([Twitter: the recommendation algorithm](https://web.archive.org/web/20240102032358id_/https://blog.twitter.com/engineering/en_us/topics/open-source/2023/twitter-recommendation-algorithm), March 2023)

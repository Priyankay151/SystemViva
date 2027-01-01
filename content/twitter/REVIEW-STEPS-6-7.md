# Twitter app: steps 6 and 7

**Status: approved.** Made by `python -m app.practice_feed review`. Change `practice-feed.json`, not this file.

Shown with our own numbers. Lines starting with **If** replace the one above them. Lines starting with **Also if** are added to it.

## 6. High-level design: how feeds are filled
**High-level design: One new post must appear in about 200 feeds. When do you do that work?**

At peak, building feeds when they are opened needs about 69,000 database QPS, and one database server handles about 5,000. Updating feeds when someone posts needs about 42,000 cache QPS, and one cache server handles about 50,000. Your largest account has 5 million followers.
**Also if** followers must see a post immediately: You also chose that followers see a new post immediately.

| Option | We say | Feedback |
|---|---|---|
| When a user opens their feed (fan-out on read) | Also fine | It is the simplest method, and new posts appear at once. The trade-off is about 20 database queries for each feed load, which makes it harder to keep latency low. With your traffic, one database server can't handle them, so you need more shards, or a cache in front of the database. |
| **If** the queries are close to one database server's limit | Our choice | It is the simplest method, and new posts appear at once. The queries are right around what one database server can handle, so you can start here with no queue and no workers. The trade-off is that you have little room to grow, so plan for a cache or more shards. |
| **If** one database server can build every feed | Our choice | It is the simplest method, and new posts appear at once. One database server can handle these queries, so you need no queue and no workers. The trade-off is that each load does more work, so plan to change this if feed loads grow. |
| **If** followers must see a post immediately | Our choice | It builds each feed from the latest posts, so it is the only one of the three that meets your target. The trade-off is about 20 database queries for each feed load. With your traffic, one database server can't handle them, so you need more shards, or a cache in front of the database. |
| **Also if** they chose "Ranking the feed." | | You chose a ranked feed. The best order depends on the reader, so you still rank the posts when the feed is opened. |
| When someone posts (fan-out on write) | Also fine | Each feed is ready before it is opened, so a load needs only about two lookups, which keeps latency low. The trade-off is one update for each follower, and a delay of a few seconds. An account with 5 million followers needs 5 million updates for one post, so you need a plan for such accounts. |
| **If** followers must see a post immediately | Possible, but others fit better | Each feed is ready before it is opened, so a load needs only about two lookups. |
| **If** one database server can build every feed | Also fine | Loads are fast. But your traffic is low enough to build each feed when it is opened, so a queue, workers and prepared feeds are extra components to operate. |
| **Also if** they chose "Ranking the feed." | | You chose a ranked feed. The best order depends on the reader, so you still rank the posts when the feed is opened. |
| **Also if** followers must see a post immediately | | But you chose that followers see a post immediately, and this method adds a delay of a few seconds. You would have to change that target. |
| Both: when someone posts, except for very large accounts | Our choice | Most feeds are ready before they are opened, so a load needs only a few lookups, which keeps latency low. An account with 5 million followers would need 5 million updates for one post. So you add posts from such accounts when a feed is opened. The trade-off is two code paths, and a delay of a few seconds for most posts. |
| **If** followers must see a post immediately | Possible, but others fit better | Most feeds are ready before they are opened, so a load needs only a few lookups. |
| **If** one database server can build every feed | Also fine | It works at very large scale. But your traffic is low enough to build each feed when it is opened, so this is more to build and operate than you need. |
| **Also if** they chose "Ranking the feed." | | You chose a ranked feed. The best order depends on the reader, so you still rank the posts when the feed is opened. |
| **Also if** followers must see a post immediately | | But you chose that followers see a post immediately, and this method adds a delay of a few seconds. You would have to change that target. |

## 6. High-level design: which components does it need?
| Item | We say | Feedback |
|---|---|---|
| Load balancer | Must have | It spreads requests across the app servers, and stops sending traffic to one that fails. |
| App server | Must have | It saves posts and returns feeds. Keep it stateless, so any server can handle any request. |
| Database | Must have | It stores every post and follow durably. Feeds and cached copies can be rebuilt from it. |
| Cache | Must have | It holds the prepared feeds in memory, and recent posts. Workers write to it, and each feed load reads from it. |
| **If** they chose fan-out on read, and a cache saves shards | We include it | It keeps recent posts in memory. Without it, the database gets about 69,000 QPS at peak, so you would need more shards. Users read the same recent posts again and again, so most lookups are cache hits. |
| **If** they chose fan-out on read | Not needed yet | It would keep recent posts in memory. Your database can already build every feed, so this can wait. Adding it isn't wrong. |
| Message queue | Must have | It holds each new post until a worker is free, so the author doesn't wait for the feed updates. |
| **If** they chose fan-out on read | Not needed yet | You build each feed when it is opened, so there are no feed updates to queue. |
| Worker | Must have | It takes a post from the queue, looks up the author's followers, and adds the post to their feeds. |
| **If** they chose fan-out on read | Not needed yet | You build each feed when it is opened, so there is no work to do after a post is saved. |
| Object storage | We include it | It stores the photos. They need about 1,000 GB each day, far more than the text, and a database is an expensive place for large files. |
| CDN | We include it | It serves photos from a location near each user, so most downloads never reach your servers. |
| Search index | Not needed yet | You left out search, so you don't need this yet. |
| **If** they chose "Search and trends." | We include it | You chose to support search. It finds posts by their words, which your database is slow at. It needs its own sizing, so we leave it out of the counts. |

## 6. High-level design: how many of each?
With our numbers. The learner's own counts are tested, whatever they are.

**Fan-out on write, or both**

| Part | Working | Spares | Total |
|---|---|---|---|
| Load balancer | 3,600 ÷ 50,000 QPS, so 1 | 1 | 2 |
| App server | 3,600 ÷ 2,000 QPS, so 2 | 1 | 3 |
| Queue | 170 ÷ 50,000 posts per second, so 1 | 1 | 2 |
| Worker | 350 ÷ 500 jobs per second, so 1 | 1 | 2 |
| Cache | 42,000 ÷ 50,000 QPS, and 100 ÷ 200 GB, so 1 | 1 | 2 |
| Database | 1,200 ÷ 5,000 QPS, and 9,100 ÷ 2,000 GB, so 5 shards | 1 | 2 for each shard |

Its test says:

- It handles your peak traffic, about 3,600 QPS, and about 35,000 feed updates a second behind it.
- No single point of failure. If a primary database fails, requests that need it fail for a minute or two, until failover to the standby.
- The posts need about 9,100 GB, and you have room for about 10,000 GB.

**What if**

- **Feed loads grow 10 times:** The feeds are already prepared, so each load needs only a few lookups. App servers are stateless, so you add more of them. The cache answers most of the extra reads, so it needs more servers. The database still has room for the cache misses. The workers do nothing extra, because nobody posts more. (App server 3 servers → 20 servers, Cache 2 servers → 4 servers)
- **New posts grow 10 times, feed loads stay the same:** Each new post must reach many feeds, so this is where fan-out on write costs most. You need more workers and cache servers. More posts also need more storage, so the database needs more shards. App servers also handle these requests, so you add more of them. (App server 3 servers → 4 servers, Worker 2 servers → 8 servers, Cache 2 servers → 17 servers, Database 5 shards, 2 servers each → 46 shards, 2 servers each)
- **Each account has 10 times more followers:** The same number of posts must now reach 10 times as many feeds. You need more workers and cache servers. Users send no extra requests, so the load balancers and app servers stay the same. (Worker 2 servers → 8 servers, Cache 2 servers → 17 servers)
- **You keep posts 10 times longer:** Only the database changes, because it has more posts to store. Storage has no effect on QPS, and prepared feeds hold only recent posts. (Database 5 shards, 2 servers each → 46 shards, 2 servers each)
- **The availability target rises to 99.99%:** The traffic is the same, so you don't need more capacity. 99.99% allows only about 4 minutes of downtime a month, so failover must be fast and automatic. A second standby keeps you protected while a failed server is replaced. Both cost more. (Database 5 shards, 2 servers each → 5 shards, 3 servers each)

**Fan-out on read, with a cache**

| Part | Working | Spares | Total |
|---|---|---|---|
| Load balancer | 3,600 ÷ 50,000 QPS, so 1 | 1 | 2 |
| App server | 3,600 ÷ 2,000 QPS, so 2 | 1 | 3 |
| Cache | 69,000 ÷ 50,000 QPS, so 2 | 1 | 3 |
| Database | 14,000 ÷ 5,000 QPS, and 9,100 ÷ 2,000 GB, so 5 shards | 1 | 2 for each shard |

Its test says:

- It handles your peak traffic, about 3,600 QPS.
- No single point of failure. If a primary database fails, requests that need it fail for a minute or two, until failover to the standby.
- The posts need about 9,100 GB, and you have room for about 10,000 GB.

**What if**

- **Feed loads grow 10 times:** Every load builds a feed, so the work behind it also grows 10 times. App servers are stateless, so you add more of them. Your cache answers most of the extra queries, so it needs more servers. The cache misses need more shards. At this size, fan-out on write is worth considering, because each load gets much cheaper. (App server 3 servers → 20 servers, Cache 3 servers → 16 servers, Database 5 shards, 2 servers each → 28 shards, 2 servers each)
- **New posts grow 10 times, feed loads stay the same:** There are no feeds to update, so a new post is only one write. More posts also need more storage, so the database needs more shards. App servers also handle these requests, so you add more of them. (App server 3 servers → 4 servers, Database 5 shards, 2 servers each → 46 shards, 2 servers each)
- **Each account has 10 times more followers:** There are no feeds to update, so a new post costs the same as before. Our estimate stays the same, because it assumes a fixed number of queries for each load. In real life, users would also follow more accounts, so each load would read more and get slower. (no change)
- **You keep posts 10 times longer:** Only the database changes, because it has more posts to store. Storage has no effect on QPS, so nothing else changes. (Database 5 shards, 2 servers each → 46 shards, 2 servers each)
- **The availability target rises to 99.99%:** The traffic is the same, so you don't need more capacity. 99.99% allows only about 4 minutes of downtime a month, so failover must be fast and automatic. A second standby keeps you protected while a failed server is replaced. Both cost more. (Database 5 shards, 2 servers each → 5 shards, 3 servers each)

**Fan-out on read, without a cache**

| Part | Working | Spares | Total |
|---|---|---|---|
| Load balancer | 3,600 ÷ 50,000 QPS, so 1 | 1 | 2 |
| App server | 3,600 ÷ 2,000 QPS, so 2 | 1 | 3 |
| Database | 70,000 ÷ 5,000 QPS, and 9,100 ÷ 2,000 GB, so 14 shards | 1 | 2 for each shard |

Its test says:

- It handles your peak traffic, about 3,600 QPS.
- No single point of failure. If a primary database fails, requests that need it fail for a minute or two, until failover to the standby.
- The posts need about 9,100 GB, and you have room for about 28,000 GB.

**What if**

- **Feed loads grow 10 times:** Every load builds a feed, so the work behind it also grows 10 times. App servers are stateless, so you add more of them. The cache in our sizing answers most of the extra queries, so it needs more servers. The cache misses need more shards. At this size, fan-out on write is worth considering, because each load gets much cheaper. (App server 3 servers → 20 servers, Cache 3 servers → 16 servers, Database 5 shards, 2 servers each → 28 shards, 2 servers each)
- **New posts grow 10 times, feed loads stay the same:** There are no feeds to update, so a new post is only one write. More posts also need more storage, so the database needs more shards. App servers also handle these requests, so you add more of them. (App server 3 servers → 4 servers, Database 5 shards, 2 servers each → 46 shards, 2 servers each)
- **Each account has 10 times more followers:** There are no feeds to update, so a new post costs the same as before. Our estimate stays the same, because it assumes a fixed number of queries for each load. In real life, users would also follow more accounts, so each load would read more and get slower. (no change)
- **You keep posts 10 times longer:** Only the database changes, because it has more posts to store. Storage has no effect on QPS, so nothing else changes. (Database 5 shards, 2 servers each → 46 shards, 2 servers each)
- **The availability target rises to 99.99%:** The traffic is the same, so you don't need more capacity. 99.99% allows only about 4 minutes of downtime a month, so failover must be fast and automatic. A second standby keeps you protected while a failed server is replaced. Both cost more. (Database 5 shards, 2 servers each → 5 shards, 3 servers each)

## Questions
**High-level design: When do you tell the author that the post is published?**

Copying a post from the primary database to its standby takes a moment. We assume about 1 second.

| Option | We say | Feedback |
|---|---|---|
| After the primary database has it | Poor fit here | This is asynchronous replication. Writes are faster, but there is replication lag. With a lag of 1 second, losing one primary could lose about 35 new posts at peak, and nothing can rebuild a post. |
| **If** there is less than one new post a second | Poor fit here | This is asynchronous replication. Writes are faster, but there is replication lag. If the primary fails, you lose any post from the last second, and nothing can rebuild it. |
| After the primary and a standby have it | Our choice | This is synchronous replication. If the primary fails a moment later, the post is still safe. The trade-off is slightly higher write latency. And if the only standby fails, new posts must wait until you replace it, or you accept the risk of losing some. |
| **Also if** feeds are prepared (fan-out on write, or both) | | The feeds can be updated after that, because you can rebuild them from the posts. |
| After it is in every follower's feed | Poor fit here | The author would wait for every feed update, and the more followers they have, the longer they wait. Feeds can be rebuilt from the posts, so update them after you confirm. |
| **If** they chose fan-out on read | Poor fit here | You build each feed when it is opened, so the author would wait until every follower opens the app. |

**High-level design: An author publishes a post and opens their feed at once. The workers haven't reached it yet. What do you do?** (experienced only) Asked only if feeds are prepared (fan-out on write, or both).

| Option | We say | Feedback |
|---|---|---|
| Nothing, it appears within a few seconds | Poor fit here | An author who can't see their own post may think that it was lost, and post it again. |
| Add it to the author's own feed before you confirm | Our choice | This is read-your-writes consistency. It is one extra feed update, and the followers' feeds are still updated later. The trade-off is a little more write latency. If this update fails, still confirm the post, because it is already saved. |
| Let the client show the post that it just sent | Also fine | It looks instant, with no extra work on the server. But if the author opens the app on another device, the post may be missing for a few seconds. |

**High-level design: Suppose the photos are in object storage. How should they reach users?**

| Option | We say | Feedback |
|---|---|---|
| Through the app servers | Poor fit here | Every download would use the app servers' bandwidth. They are sized for small requests, not for large files. |
| Through a CDN | Our choice | A CDN keeps copies near users, so photos load faster and most downloads never reach the object storage. The trade-off is one more service to pay for. |
| **Also if** they chose "Delete a post." | | When a post is deleted, remove its photo from the CDN too. |
| Directly from object storage | Also fine | This works, and it keeps large files away from the app servers. But users who are far away get higher latency, and a popular photo is downloaded from there each time. |

**Choices: An account with 5 million followers publishes a post. What would you do about it?** Asked only if they chose fan-out on write for every account.

One cache server handles about 50,000 updates a second. It would need about 100 seconds for this post alone, while other posts wait.

| Option | We say | Feedback |
|---|---|---|
| Add more workers and cache servers | Possible, but others fit better | More servers finish sooner. But you would pay for them all day, for a few posts from a few accounts. |
| Add their posts when a feed is opened | Our choice | Leave very large accounts out of fan-out on write. Keep their recent posts in a cache, and merge them into a feed when a follower opens it. The trade-off is two code paths, and a little more work on each load. |
| Give large accounts their own queue | Also fine | Other posts no longer wait behind this one. But its followers may see the post a minute or two late, and every feed update must still be done. |

**Choices: Which accounts do you leave out of fan-out on write?** (experienced only) Asked only if they chose both.

We use our own target here: a post reaches its followers within 5 seconds. In that time, one cache server can do about 250,000 feed updates.

| Option | We say | Feedback |
|---|---|---|
| Every account with more followers than average | Poor fit here | Most feeds would then need posts from many such accounts. Each load would do almost as much work as fan-out on read. |
| Accounts with too many followers to update in time | Our choice | Work back from the target. The cache is also busy with other posts, so set the limit well below 250,000 followers for each cache server. Adjust it when you can measure the delay. The trade-off is that someone must keep checking this limit. |
| Only the largest account | Poor fit here | An account with 1 million followers has the same problem. One cache server would need about 20 seconds for each of its posts. |

**Choices: An account with 5 million followers publishes a post. What changes in your design?** Asked only if they chose fan-out on read.

At peak, users load about 3,500 feeds a second, and many of them may follow this account. One database server handles about 5,000 QPS.

| Option | We say | Feedback |
|---|---|---|
| Nothing, because there are no feeds to update | Poor fit here | Publishing the post costs nothing extra. But many followers open the app soon after, and every load reads the same few posts. That can overload the shard that holds them, which is called a hot shard. |
| **If** one shard can also handle the reads of a popular account | Our choice | Publishing the post costs nothing extra. Many loads then read the same few posts, but one shard can handle that with your traffic. The trade-off is that you must watch for a hot shard as feed loads grow. |
| Cache this account's recent posts | Our choice | Many loads read the same few posts, so a cached copy takes that work away from the database. The trade-off is one more copy to keep up to date. |
| **If** one shard can also handle the reads of a popular account | Also fine | It works. But one shard can already handle these reads with your traffic, so this can wait. |
| **Also if** they chose "Delete a post." | | When a post is deleted, remove the cached copy too. |
| Add the post to every follower's feed | Poor fit here | This is the account where that costs most: 5 million updates for one post. Designs that use both methods do the opposite, and leave such accounts out of fan-out on write. |

**Choices: Each feed load needs the results of about 20 queries. How do you keep its latency low?** (experienced only) Asked only if they chose fan-out on read.

Suppose that a typical query takes about 10 ms, and a slow one takes 200 ms. We use our own target here: a server-side p95 under 300 ms for the whole load.

| Option | We say | Feedback |
|---|---|---|
| Run the queries one after another | Poor fit here | The times add up, so 20 typical queries take about 200 ms. One slow query then takes you past the target. |
| Run the queries in parallel | Our choice | The load takes about as long as its slowest query, and not the sum of them all. The trade-off is that one slow query delays the whole feed. So set a timeout, and return the feed without the posts that are missing. |
| Show the last feed, and refresh it later | Also fine | The screen fills at once, even if a query is slow. But users first see old posts, and you must store the last feed for each of them. |
| **If** followers must see a post immediately | Possible, but others fit better | The screen fills at once, even if a query is slow. But users first see old posts, and you chose that followers see a post immediately. |
| **Also if** they chose "Delete a post." | | Also check the stored feed for deleted posts before you show it. |

**Choices: Which kind of database would you choose for the posts?**

Your posts need about 9,100 GB, and we allow 2,000 GB on one database server. With your traffic, your design needs 5 shards.

| Option | We say | Feedback |
|---|---|---|
| Relational, such as PostgreSQL or MySQL | Also fine | It is well known, and it handles every lookup with indexes. The trade-off is that your posts need 5 shards, and you would have to plan and operate the sharding. |
| **If** the posts fit on one server | Our choice | One server is enough, and a relational database handles every lookup with indexes. It also has transactions and joins. The trade-off is that you must plan the sharding yourself if the posts outgrow one server. |
| Wide-column, such as Cassandra | Our choice | It keeps each author's posts together in time order, and it splits them across servers for you. The trade-off is that it has no joins or unique constraints, so you plan a table for each lookup. Cassandra also has no primary and standby. It usually keeps three copies and confirms a write when two have it, so plan for three servers where you had two. |
| **If** the posts fit on one server | Also fine | It works. But one server is enough, so you don't need what it does best. The trade-off is that it has no joins, so you must plan a table for each lookup. |
| **Also if** they chose another shard key than the author ID | | This needs the author ID as the key, and not the shard key that you chose in step 4. |
| Key-value, such as DynamoDB | Also fine | With the author as the partition key and the time as the sort key, it finds an author's newest posts, and it splits the data for you. The trade-off is that you can search only by key, so each new lookup needs planning. DynamoDB is also tied to one cloud provider. |
| **Also if** they chose another shard key than the author ID | | This needs the author ID as the key, and not the shard key that you chose in step 4. |
| Document database, such as MongoDB | Possible, but others fit better | It works. But each post is small and has the same few fields, so flexible documents add little here. |
| In-memory only, such as Redis | Poor fit here | It is very fast, but the newest posts can be lost when a server fails. It suits the prepared feeds, because you can rebuild them. |
| **If** they chose fan-out on read | Poor fit here | It is very fast, but the newest posts can be lost when a server fails. It suits cached copies, because the database still has the posts. |

| | Relational, such as PostgreSQL or MySQL | Wide-column, such as Cassandra | Key-value, such as DynamoDB | Document database, such as MongoDB | In-memory only, such as Redis |
|---|---|---|---|---|---|
| **Finds one author's newest posts quickly** | Yes, with an index on author and time | Yes, each author's posts are stored together in time order | Yes, if the key has both the author and the time | Yes, with an index on author and time | Yes, but every post must fit in memory |
| **Never loses a confirmed post** | Yes, with synchronous replication | Yes, with quorum writes | Yes, it keeps copies in several data centres | Yes, with quorum writes | No, the newest writes can be lost |
| **Splits the data across servers for you** | No. You do it yourself, or use an add-on such as Citus or Vitess | Yes | Yes | Yes, once you choose a shard key | Yes, in cluster mode |
| **Choose it when** | The posts fit on one server, or you need joins and transactions. | There is a lot of data, and you know the lookups in advance. | You want a managed service, and every lookup uses a key. | Records have many different shapes. | You can rebuild the data from somewhere else. |

**Choices: What does a prepared feed store for each post?** Asked only if feeds are prepared (fan-out on write, or both).

We keep about 500 posts in each feed. We assume about 1,000 bytes for a whole post, and 20 bytes for its IDs.

| Option | We say | Feedback |
|---|---|---|
| A full copy of the post | Possible, but others fit better | A load needs no second lookup. But it takes about 50 times the memory. |
| **Also if** they chose "Delete a post." | | A deleted post would also stay in many feeds. |
| The post ID and the author ID | Our choice | Each entry is only about 20 bytes. A load reads the IDs, then fetches the posts in one batch. The author ID tells you which shard has the post, if you shard by author. The trade-off is the second lookup. |
| Only the author ID | Poor fit here | Each load would still have to find the newest posts of every author. That is the work that a prepared feed should avoid. |

**Choices: A user deletes a post that is already in many feeds. How do you make sure that nobody sees it again?** (experienced only) Asked only if feeds are prepared, and they chose "Delete a post.".

| Option | We say | Feedback |
|---|---|---|
| Remove it from every feed before you confirm | Poor fit here | The user would wait for every feed update, and the more followers they have, the longer they wait. |
| Remove it from every feed in the background | Possible, but others fit better | This cleans up the feeds. But until the work is done, some followers still see the post, so a load must also check it. |
| Mark it as deleted, and check on each load | Our choice | Mark it in the database, and remove its cached copy. If your feeds store only IDs, each load fetches the posts and skips the deleted ones. The trade-off is that every load needs this check, and some pages are one post shorter. |
| **If** their feeds store full copies | Our choice | Mark it in the database, and check that mark on each load, because your feeds hold full copies of the post. The trade-off is that this lookup takes away the main benefit of full copies. That is a reason to store only IDs. |

**Choices: Many users haven't opened the app for months. What do you do with their feeds?** (experienced only) Asked only if feeds are prepared (fan-out on write, or both).

| Option | We say | Feedback |
|---|---|---|
| Keep updating them like any other feed | Possible, but others fit better | Their feed is ready if they return. But you pay for updates and memory that most of them never use. |
| Stop updating them, and build a feed when they return | Our choice | This saves feed updates and cache memory. For example, stop after 30 days. The trade-off is one slower load when a user returns. |
| Delete who they follow | Poor fit here | You couldn't rebuild their feed when they return. Feeds can be rebuilt, but follows can't. |

## Written answers (experienced only)
**Follow one new post and one feed load through your design. Why is each component there, and what breaks without it?**

- I gave a reason for every component, not only its name
- I followed one new post and one feed load through the design
- I said what users would notice if a component were missing

**Defend how you get a post into feeds, including a post from a very large account.**

- I compared how often people post with how often they open their feed
- I said what my method costs
- I said what happens when a very large account posts

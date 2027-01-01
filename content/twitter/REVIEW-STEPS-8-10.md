# Twitter app: following a request, and steps 8 to 10

**Status: approved.** Made by `python -m app.practice_feed_run review`. Change `practice-feed-run.json`, not this file.

Shown with our own numbers and design. Lines starting with **If** apply when the learner decided something different.

## 6. Trace a request (the end of High-level design)
The learner chooses the next component each time, in their own design. After the first request, we fill in the load balancer and app server.

**Trace a new post**: A user writes a post and sends it.

| Component | We ask | We say | If they choose another |
|---|---|---|---|
| Load balancer | Where does the request go first? | It picks a healthy app server. App servers are stateless, so any of them can handle this request. **If** they have one app server, instead: It passes the request to your only app server. With a second one, it could avoid a server that fails. |  |
| App server | Where does the load balancer send the request? | It checks who the user is, and that the text isn't empty or too long. If there is a photo, the client has already uploaded it, and sends only its URL. |  |
| Database | The post is valid. Where must the app server save it first? | The database stores the post durably. Nothing else can rebuild it, so it is saved before anything else happens. **If** they have a standby, and they wait for the standby before confirming, and they didn't choose a wide-column database: With synchronous replication, the write is confirmed only when a standby has it too. **If** they have a standby, and they confirm before the standby has it, and they didn't choose a wide-column database: You confirm before a standby has it. This is asynchronous replication, so a failure now could lose the post. **If** they have a standby, and they chose a wide-column database, and they wait for the standby before confirming: You chose Cassandra, so there is no primary. The write is confirmed when most of the copies have it. **If** they have a standby, and they chose a wide-column database, and they confirm before the standby has it: You chose Cassandra, and you confirm when one copy has it. A failure now could lose the post. **If** they have no standby: This is the only live copy, because your database has no second server. **If** they use shards by created date: Your shard key is the created date, so every new post goes to the same shard. | Cache: A cache can lose its data, so it can't be the only place that has the post. Queue: Save the post first. Some designs do confirm after a durable queue has the post on several servers. But then the author can't read it back yet, so here we save it first. |
| Queue (only if they chose fan-out on write, or both methods) | The post is saved. Where does the app server send the work of updating the followers' feeds? | The app server adds a message with the post ID, and then tells the author that the post is published. The feed updates happen later. **If** they confirm after every feed is updated, instead: The app server adds a message with the post ID. You chose to confirm only after every feed is updated, so the author is still waiting. **If** they add the post to the author's own feed first, and they don't wait for every feed: It adds the post to the author's own feed before it confirms, so the author sees it at once. | Cache: The app server can add the post to the author's own feed there. But updating every follower's feed is too slow for one request, so that work goes somewhere else. |
| Worker (only if they chose fan-out on write, or both methods) | Who does the work in the queue? | A worker takes the message, and looks up the author's followers in the database. Large lists are split into jobs of 100 followers. **If** posts from very large accounts are added on load: For a very large account, the worker stops here. That account's recent posts stay in a cached list of their own, and are added when a follower opens their feed. | Cache: The message is still in the queue. Something must take it out and do the work. |
| Cache (only if they chose fan-out on write, or both methods) | The worker knows the followers. Where does it add the post? | The worker adds the post to each follower's prepared feed, with the newest posts first. **If** their feeds store full copies: You chose to store a full copy of the post in every feed, so each update is larger. |  |
| Cache (only if they chose fan-out on read, and they use a cache) | The post is saved. Which component may now hold an old list of this author's posts? | The app server deletes the cached list of this author's recent posts, so the next load gets a new one. Without this, followers may miss the post until the TTL expires. |  |

At the end: The post appears in most followers' feeds a few seconds later. **If** they chose fan-out on write, or both methods, and they confirm after every feed is updated, instead: The post is in the feeds, and only now does the author see that it is published. **If** they chose fan-out on read, instead: The author sees that the post is published. Followers see it the next time they open their feed.

What it teaches: One small write causes many updates. Saving the post is quick, and the queue keeps the slow part away from the author. **If** they chose fan-out on write, or both methods, and they confirm after every feed is updated, instead: One small write causes many updates. You chose to make the author wait for all of them, so publishing is slow, and it fails if the workers fail. **If** they chose fan-out on read, instead: A new post is cheap here, because there are no feeds to update. The work comes later, when a feed is opened.

**Trace a feed load**: A user opens the app to read their home feed.

| Component | We ask | We say | If they choose another |
|---|---|---|---|
| Load balancer | Where does the request go first? | It picks a healthy app server. App servers are stateless, so any of them can handle this request. **If** they have one app server, instead: It passes the request to your only app server. With a second one, it could avoid a server that fails. |  |
| App server | Where does the load balancer send the request? | It checks who the user is. Now it needs their feed. **If** they chose fan-out on read, instead: It checks who the user is. Now it needs the newest posts of every account that they follow. |  |
| Cache (only if they chose fan-out on write, or both methods) | Where does the app server find the prepared feed? | The app server reads the list of post IDs for this user. Then it gets those posts, all in one batch. **If** their feeds store full copies, instead: The app server reads the prepared feed, which already holds full copies of the posts. **If** posts from very large accounts are added on load: It also gets recent posts from the very large accounts that this user follows, and merges them in. | Database: The database has the posts, but building the feed there would take many queries. The feed is already prepared somewhere faster. Queue: The queue is only for work after a new post. A user can't wait for an answer from it. |
| Cache (only if they chose fan-out on read, and they use a cache) | Where does the app server look first for those posts? | The app server looks for each account's recent posts here first. Many users follow the same accounts, so those posts are often in memory. We assume that about 80% of these lookups are hits. | Database: That works, but it is slower and adds load to the database. There is a faster place to look first. |
| Database (only if they chose fan-out on write, or both methods, and their feeds store post IDs) | Some posts are not in the cache. Where does the app server get them? | Some posts are not in the cache. The app server finds them in the database by their IDs, and puts copies in the cache with a TTL. This pattern is called cache-aside. **If** they use shards by created date: Your shard key is the created date, so most of these reads go to the same shard. | Cache: The cache doesn't have them. The app server must get them from somewhere else. Queue: The queue is only for work after a new post. It doesn't store posts for reading. |
| Database (only if they chose fan-out on write, or both methods, and their feeds store full copies, and they chose "Delete a post") | Your feeds hold full copies. Where does the app server check whether a post was deleted since then? | A full copy in a feed doesn't change when the post is deleted. So the app server looks up the status of each post. Statuses can be cached too, and only the misses reach the database. | Cache: The feed there holds an old copy of the text. Something else knows the newest status. Queue: The queue is only for work after a new post. It doesn't know which posts were deleted. |
| Database (only if they chose fan-out on write, or both methods, and their feeds store full copies, and they left out deleting posts) | This user has been away, and has no prepared feed. Where does the app server find posts to build one? | It reads the newest posts of each account that the user follows, and saves the new feed in the cache. This is slower, but it happens only once for each return. | Cache: This user's feed isn't there any more. The app server must build it from somewhere else. Queue: The queue is only for work after a new post. It doesn't store posts for reading. |
| Database (only if they chose fan-out on read, and they use a cache) | Some of them are not in the cache. Where does the app server look now? | Some posts are not in the cache. The app server finds them in the database by author, and puts copies in the cache with a TTL. This pattern is called cache-aside. **If** they use shards by post ID, with fan-out on read: Your shard key is the post ID, so it must ask every shard. **If** they use shards by created date: Your shard key is the created date, so most of these reads go to the same shard. | Cache: The cache doesn't have them. The app server must get them from somewhere else. |
| Database (only if they chose fan-out on read, and they have no cache) | Where does the app server find those posts? | The app server runs about 20 queries for this one load, in parallel. An index on author and time keeps each one fast. **If** they use shards by post ID, with fan-out on read: Your shard key is the post ID, so each query must ask every shard. **If** they use shards by created date: Your shard key is the created date, so most of these reads go to the same shard. |  |

At the end: The app server returns the first 20 posts, newest first, and a cursor for the next page. **If** they chose "Ranking the feed", instead: The app server ranks the posts, and returns the first 20 with a cursor for the next page. **If** they chose "Delete a post": It skips any post that was deleted.

What it teaches: The feed was prepared earlier, so this load needed only a few lookups. That is what the work after each post pays for. **If** they chose fan-out on read, and they use a cache, instead: Every load builds the feed again, so feed loads create most of the work. The cache takes most of it away from the database. **If** they chose fan-out on read, instead: Every load builds the feed again, so feed loads create most of the work, and all of it reaches the database.

**Trace a request to delete a post** (experienced only) (only if they chose "Delete a post"): A user deletes one of their own posts.

| Component | We ask | We say | If they choose another |
|---|---|---|---|
| Load balancer | Where does the request go first? | It picks a healthy app server. App servers are stateless, so any of them can handle this request. **If** they have one app server, instead: It passes the request to your only app server. With a second one, it could avoid a server that fails. |  |
| App server | Where does the load balancer send the request? | It reads the post's author, and checks that this user wrote the post. If not, it returns 403. |  |
| Database | The request is authorized. Where must the app server save the change first? | The app server marks the post as deleted. **If** they have a standby, and they wait for the standby before confirming, and they didn't choose a wide-column database: This write also waits for a standby. **If** they have a standby, and they wait for the standby before confirming, and they chose a wide-column database: This write also waits for most of the copies. | Cache: Save the change in the database first. If you delete only the cached copy, the next load can put the old one back. Queue: Deleting it from feeds can wait, but the change must be saved first. |
| Queue (only if they remove deleted posts from feeds) | The change is saved. You chose to remove the post from every feed. Where does the app server send that work? | The app server adds a message with the post ID, and removes the cached copy of the post itself. **If** they remove a deleted post from every feed first: You chose to remove it from every feed before you confirm, so this user is still waiting. **If** they remove deleted posts from feeds in the background: Then it confirms the delete. The feeds are cleaned up later. | Cache: The app server can remove one cached post there itself. But the post is in many feeds, and that work is too slow for one request. |
| Worker (only if they remove deleted posts from feeds) | Who does the work in the queue? | A worker takes the message, and looks up the author's followers again. | Cache: The message is still in the queue. Something must take it out and do the work. |
| Cache (only if they remove deleted posts from feeds) | The worker knows the followers. Where does it remove the post? | The worker removes the post from each follower's prepared feed. |  |
| Cache (only if they use a cache, and not: they remove deleted posts from feeds) | The change is saved. Where must the app server now remove a copy? | The app server removes the cached copy of the post, so the next load gets the deleted status from the database. **If** their feeds store full copies, instead: The app server removes the cached copy of the post. But you chose full copies, so the text is also in many feeds, and each load must check the status of every post. **If** they chose fan-out on read, instead: The app server removes the post from the cached list of this author's recent posts, so the next load doesn't show it. | Queue: You could remove the post from every feed later, through the queue. But until that is done, something else still serves a copy. |

At the end: The app server confirms that the post is deleted. **If** they remove a deleted post from every feed first, instead: Only now does the app server confirm that the post is deleted. The more followers the author has, the longer this takes. **If** they remove deleted posts from feeds in the background, instead: The user saw the confirmation earlier. Until the worker finishes, each load must still skip this post. **If** they chose fan-out on write, or both methods, and their feeds store post IDs, and not: they remove deleted posts from feeds: Its ID may stay in many feeds for a while, but each load skips it. **If** they use object storage, and they use a CDN: If the post has a photo, delete it from object storage and remove it from the CDN too. **If** they use object storage, and they use no CDN: If the post has a photo, delete it from object storage too.

What it teaches: Each copy of the data is one more place where a deleted post can live on. That is why feeds should store IDs, and why each load checks them. **If** they chose fan-out on read, and they use a cache, instead: Each copy of the data is one more place where a deleted post can live on. You have no prepared feeds, so there are fewer places to clean up. Backups still hold the post until they expire. **If** they chose fan-out on read, instead: You have no prepared feeds and no cache, so there are fewer places to clean up. Backups still hold the post until they expire.

## 8. Failures and growth

**A primary database fails at peak. What do users see?** (only if they didn't choose a wide-column database)

| Option | We say | Feedback |
|---|---|---|
| Nothing, because the standby already serves reads | Not this one | The standby only waits. It serves no traffic until failover. |
| **If** they have no standby | Not this one | Your design has no standby, so nothing can take over. |
| Some requests fail for a minute or two | Right | Requests that need this server fail until failover to the standby finishes. Amazon RDS says this typically takes 1 to 2 minutes. Your target allows about 43 minutes of downtime a month. |
| **If** they have no standby | Not this one | Your design has no standby to fail over to. Requests that need this server fail until you restore a backup. |
| **If** they chose fan-out on write, or both methods, we add | | Prepared feeds still load from the cache, but posts that aren't cached may be missing. |
| **If** they chose fan-out on read, and they use a cache, we add | | Posts that are in the cache can still be shown. |
| **If** not: they use shards, we add | | Until then, nobody can publish a post. |
| **If** they use shards, and not: they use shards by created date, we add | | New posts that go to the other shards still work. |
| **If** they use shards, and they chose fan-out on read, and not: they use shards by created date, we add | | Most loads read from several shards, so many feeds miss some posts. |
| **If** they use shards by created date, we add | | Your shard key is the created date, so if this shard has the newest posts, every new post fails. |
| **If** they have a standby, and they confirm before the standby has it, we add | | You confirm a post before the standby has it, so the newest posts may be lost. |
| They wait until you restore a backup | Not this one | The standby has a copy of the posts, so you don't need the backup for this. |
| **If** they have no standby | Right | Your design has no standby. Restoring a backup takes about 5.1 hours by our estimate, and posts that weren't copied yet are lost. Add a standby to avoid this. We assume 0.1 GB a second, and the data after 5 years. |

**One database server fails at peak. What do users see?** (only if they chose a wide-column database)

| Option | We say | Feedback |
|---|---|---|
| Almost nothing | Right | You chose Cassandra, which has no primary, so nothing has to fail over. Each post is on 2 servers, and most of them still work. A few requests may fail and be tried again. Replace the server soon. |
| **If** they have no standby | Not this one | You drew one server for each shard, so there is only one copy of each post. Nothing else can answer for it. |
| **If** they have a standby, and they confirm before the standby has it, we add | | But you confirm when one copy has the post, so the newest posts may be lost. |
| Some requests fail for a minute or two, until a standby takes over | Not this one | That is how a database with a primary and a standby behaves. In Cassandra, every copy can serve reads and writes. |
| Its posts wait until you restore a backup | Not this one | Other servers have copies of the same posts, so you don't need the backup for this. |
| **If** they have no standby | Right | There is only one copy of each post. Restoring a backup takes about 5.1 hours by our estimate, and posts that weren't copied yet are lost. Keep three copies to avoid this. We assume 0.1 GB a second, and the data after 5 years. |

**One cache server fails at peak. What happens to feed loads?** (only if they use a cache)

| Option | We say | Feedback |
|---|---|---|
| They keep working | Not this one | The cache servers that are left can't carry all the work, and the database can't replace them. |
| **If** they chose fan-out on write, or both methods, and the other cache servers can carry the load | Right | Each feed is kept on two servers, and the ones that are left can handle the work. Replace the failed server soon, because those feeds now have only one copy. |
| **If** they chose fan-out on read, and the other cache servers can carry the load | Right | The other cache servers can handle the lookups. For a short time, more of them are misses, so the database gets extra queries and latency goes up. |
| **If** they chose fan-out on write, or both methods, and the database copes without a cache | Right | Your design has no other cache server that can carry the load. But your database can build the feeds, so they still load, with higher latency. |
| **If** the database copes without a cache | Right | Your database can handle all the feed queries without this server, so feeds still load, with higher latency. |
| **If** they have one cache server | Not this one | It was your only cache server, and the database can't replace it. |
| **If** they chose fan-out on read, and the other cache servers can carry the load, and the lost server's share of lookups overloads the database, and the database can't cope without a cache, we add | | Until those posts are cached again, the database can get more queries than it can handle, so a few loads may fail. |
| Feed loads start to fail | Right | The cache servers that are left can't carry all the work at peak, so some requests to the cache fail. Add a cache server. |
| **If** they chose fan-out on read, and they have one cache server, and the database can't cope without a cache | Right | It was your only cache server. Every query now goes to your database, which can't handle that many. Add a second cache server. |
| **If** they chose fan-out on read, and not: the other cache servers can carry the load, and the database can't cope without a cache | Right | The cache servers that are left can't carry all the lookups. The rest go to the database, which is then overloaded. Add a cache server. |
| **If** they chose fan-out on write, or both methods, and they have one cache server, and the database can't cope without a cache | Right | It was your only cache server, so the prepared feeds are gone. Building them needs about 69,000 database QPS, which overloads your database. Add a second cache server. |
| **If** they chose fan-out on read, and the other cache servers can carry the load, and the lost server's share of lookups overloads the database | Close | For a short time, some can fail, because the lost server's lookups go to the database until they are cached again. But the cache servers that are left can handle the work, so it recovers. |
| **If** the other cache servers can carry the load | Not this one | The cache servers that are left can handle the work at peak. |
| **If** the database copes without a cache | Not this one | Your database can build the feeds at your peak traffic, so loads get slower but don't fail. |
| The posts on that server are lost | Not this one | The cache holds only copies. Every post is still in the database, so you can rebuild what was lost. |

**All your workers stop for ten minutes. What do users see?** (only if they chose fan-out on write, or both methods)

| Option | We say | Feedback |
|---|---|---|
| Publishing a post fails | Not this one | The app server saves each post and adds it to the queue, and neither step needs a worker. |
| **If** they confirm after every feed is updated | Right | You chose to confirm a post only after every feed is updated, so authors wait and see an error. That is the cost of that choice. |
| New posts appear in feeds late | Right | Posts are saved, and they wait in the queue. Feeds still load, so nobody sees an error, only older posts. About 100,000 posts wait after ten minutes at peak. When the workers return, they must catch up, so add more workers for a while. |
| **If** they confirm after every feed is updated | Close | Posts do reach feeds late. But because of your choice in step 6, authors also see an error. |
| The posts from those ten minutes are lost | Not this one | The posts are in the database, and the queue keeps their messages until a worker finishes them. Use a queue that saves messages to disk. |

**A worker updates half of the feeds for a post, and then crashes. What should happen to its job?** (experienced only) (only if they chose fan-out on write, or both methods)

| Option | We say | Feedback |
|---|---|---|
| Nothing, because the job was already taken from the queue | Poor fit here | Half of the followers would never see the post, and nobody would know. |
| Another worker repeats the job, and skips feeds that have the post | Our choice | Keep the message in the queue until the job is finished, so that another worker can take it. Some feeds are then updated twice, so make the update idempotent: add a post ID only if it isn't there. The trade-off is one extra check for each update. |
| Another worker repeats the job, and adds the post again | Poor fit here | Every follower gets the post, but some of them see it twice. |

**The app server saves a post, and then crashes before it adds the message to the queue. How do you make sure that the post still reaches feeds?** (experienced only) (only if they chose fan-out on write, or both methods)

| Option | We say | Feedback |
|---|---|---|
| Do nothing, because the post is saved | Poor fit here | No worker ever hears about this post. Its followers never see it, and no error tells you. |
| Mark the post as not sent yet, and let a small job send every marked post | Our choice | Save the mark together with the post, so that one can't exist without the other. This is called the outbox pattern. The job may send the same post twice, so the feed update must be idempotent. The trade-off is one more job to run and monitor. |
| Add the message to the queue first, and then save the post | Possible, but others fit better | Then a crash leaves a message for a post that doesn't exist. Each worker would have to check for that, and decide how long to wait. |

**All your prepared feeds are lost at once. How do you recover?** (experienced only) (only if they chose fan-out on write, or both methods)

| Option | We say | Feedback |
|---|---|---|
| Rebuild every feed immediately | Poor fit here | Building every feed at once would overload the database just when users need it. Many users aren't even online, so much of that work would be wasted. |
| Rebuild each feed when its user returns, with a limit | Our choice | Only feeds that someone opens are rebuilt. A limit on how many are rebuilt at the same time protects the database. The trade-off is that some users wait, or see a shorter feed at first. |
| Restore last night's copy of the cache | Possible, but others fit better | It brings back old feeds quickly. But it misses every post since then, so you still need a way to add those. |

**The cached posts of a popular account expire. Then thousands of feed loads ask the database for them at once. This is called a cache stampede. What helps?** (experienced only) (only if they chose fan-out on read, and they use a cache)

| Option | We say | Feedback |
|---|---|---|
| Cache them for a longer time | Possible, but others fit better | It happens less often, but it still happens. Each time, the database gets the same burst of queries. |
| Let one request refill the cache while the others wait | Our choice | The database gets one query, and not thousands. This is sometimes called request coalescing. The trade-off is that the other loads wait a moment, or show slightly older posts. |
| Add more app servers | Poor fit here | More app servers can send even more of the same queries to the database. |

**A very large account publishes a post, and a large share of all feed loads now read that account's cached posts. What helps?** (experienced only) (only if posts from very large accounts are added on load)

| Option | We say | Feedback |
|---|---|---|
| Add more cache servers | Poor fit here | This is a hot key. The list is on one or two cache servers, so new servers take other keys, but not this one. |
| Keep a copy in each app server for a few seconds | Our choice | Most loads then find the posts in the app server's own memory, and never reach the cache. The trade-off is that a new post can take a few seconds to show. |
| **If** they chose "Delete a post", we add | | A deleted post must not show, so each load still checks the status of every post. |
| Copy the list to several cache servers | Also fine | The reads are split across the copies. The trade-off is that every change must reach all of them. |

**An engineer deletes many posts by mistake. How do you recover them?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| Use another copy of the database | Not this one | Replication copies the delete too, almost at once. |
| **If** they have no standby | Not this one | Your design has only one copy. Even with more, replication would copy the delete too. |
| Restore from a backup | Right | Restore a backup from before the mistake to a separate server, and replay the saved change log up to just before the delete. This is called point-in-time recovery. Then copy the deleted posts back. |
| Read them from the cache | Not this one | The cache holds only some recent posts, and it can drop them at any time. It is not a backup. |
| **If** they have no cache | Not this one | Your design has no cache. Even with one, it would hold only some recent posts. |

**Posts and feed loads grow together. Which component in your design becomes the bottleneck first?** (worked out from their own design. This is ours for fan-out on read)

| Option | We say | Feedback |
|---|---|---|
| The load balancers | Not this one | Overloaded above about 27 times your peak QPS. |
| The app servers | Right | Overloaded above about 1.6 times your peak QPS. |
| The cache servers | Not this one | Overloaded above about 2.1 times your peak QPS. |
| The database | Close | Overloaded above about 1.7 times your peak QPS. It comes just after the first bottleneck, and with rough numbers either could be first. |

**Posts and feed loads grow together. Which component in your design becomes the bottleneck first?** (worked out from their own design. This is ours for fan-out on write)

| Option | We say | Feedback |
|---|---|---|
| The load balancers | Not this one | Overloaded above about 27 times your peak QPS. |
| The app servers | Close | Overloaded above about 1.6 times your peak QPS. It comes just after the first bottleneck, and with rough numbers either could be first. |
| The queue servers | Not this one | Overloaded above about 576 times your peak QPS. |
| The workers | Not this one | Overloaded above about 2.8 times your peak QPS. |
| The cache servers | Right | Overloaded above about 1.3 times your peak QPS. |
| The database | Not this one | Overloaded above about 20 times your peak QPS. |

**Posts and feed loads grow together. Which component in your design becomes the bottleneck first?** (worked out from their own design. This is ours for fan-out on write, except for very large accounts)

| Option | We say | Feedback |
|---|---|---|
| The load balancers | Not this one | Overloaded above about 27 times your peak QPS. |
| The app servers | Close | Overloaded above about 1.6 times your peak QPS. It comes just after the first bottleneck, and with rough numbers either could be first. |
| The queue servers | Not this one | Overloaded above about 576 times your peak QPS. |
| The workers | Not this one | Overloaded above about 2.8 times your peak QPS. |
| The cache servers | Right | Overloaded above about 1.3 times your peak QPS. |
| The database | Not this one | Overloaded above about 20 times your peak QPS. |

**Only new posts grow, until followers see them minutes late. What do you add first in your design?** (only if they chose fan-out on write, or both methods)

| Option | We say | Feedback |
|---|---|---|
| More workers | Poor fit here | Your worker group is full when posts reach about 2.8 times your peak, but something else is full before that. More workers would only give that component more work. |
| **If** their workers are full first | Our choice | Your worker group is full when posts reach about 2.8 times your peak, before the cache and the database. So jobs wait in the queue. After you add workers, check the cache, because each update also goes there. The trade-off is paying for capacity that you need only at peak. |
| **If** the workers are full at about the same time | Also fine | Your worker group is full when posts reach about 2.8 times your peak. That is close to the first limit, and with rough numbers either could be first. |
| More cache servers | Poor fit here | Your cache is full when posts reach about 1.3 times your peak, but something else is full before that. |
| **If** their cache is full first | Our choice | Your cache is full when posts reach about 1.3 times your peak, before the workers and the database. Each new post causes many feed updates there, so the workers must wait for it. Add cache servers, and split the feeds across them. The trade-off is paying for memory that you may not need. |
| **If** the cache is full at about the same time | Also fine | Your cache is full when posts reach about 1.3 times your peak. That is close to the first limit, and with rough numbers either could be first. |
| More database shards | Poor fit here | The busiest shard is full when posts reach about 46 times your peak, but something else is full before that. More posts do need more storage in time. |
| **If** their database is full first, and time_key | Our choice | The busiest shard is full when posts reach about 46 times your peak, before the workers and the cache. But your shard key is the created date, so all new posts would still go to one shard. Change the key to the author ID first. The trade-off is moving the data. |
| **If** their database is full first | Our choice | The busiest shard is full when posts reach about 46 times your peak, before the workers and the cache. Workers look up followers there, so they must wait for it. The trade-off is moving data to the new shards. |
| **If** the database is full at about the same time | Also fine | The busiest shard is full when posts reach about 46 times your peak. That is close to the first limit, and with rough numbers either could be first. |

**Feed loads grow until the database is the bottleneck. What do you do first?** (only if they chose fan-out on read)

| Option | We say | Feedback |
|---|---|---|
| Add a cache | Our choice | Most loads read the same recent posts, and a cache can answer most of these queries. It is far less work than the other two. The trade-off is one more component to operate, and copies that can be out of date. |
| **If** they use a cache | Possible, but others fit better | You already have one, and it already has the hit rate that we assume. |
| Split the reads better across shards | Also fine | More shards work, but moving data to them is a lot of work. |
| **If** their shard key spreads the work badly, and they use a cache | Our choice | You already have a cache. With your shard key, more shards don't help much, so change the key to the author ID first. The trade-off is moving the data once. |
| **If** they use a cache, and followers must see a post immediately | Our choice | You already have a cache, and fan-out on write can't meet your target that followers see a post immediately. So split the reads across more shards. The trade-off is moving data to the new shards. |
| **If** their shard key spreads the work badly | Also fine | With your shard key, more shards don't help much. Change the key to the author ID first, which is a lot of work. |
| Change to fan-out on write | Also fine | Each load becomes cheap, but you must add a queue, workers and prepared feeds. Try a cache first. |
| **If** they use a cache, and followers must see a post immediately | Possible, but others fit better | Each load becomes cheap. But followers would see a post a few seconds later, and you chose that they see it immediately. |
| **If** their shard key spreads the work badly, and they use a cache | Also fine | This makes each load cheap, and it is a good step later. But your shard key puts too much work on each shard, and changing it is less work than a queue, workers and prepared feeds. |
| **If** they use a cache | Our choice | You already have a cache, so the next step is to do the work once for each post, and not on every load. The trade-off is a queue, workers and a delay of a few seconds. Leave very large accounts out of it. |

**Pick one failure. What does your fix not solve?** (experienced only)

- I said what users see when it happens
- I said how the fix helps
- I named something that can still go wrong

## 9. Running it

**Which metrics would you monitor?**

| Item | We say | Feedback |
|---|---|---|
| p95 feed latency | Yes | Watch p95, not the average. Act when it passes your target. |
| Feed error rate | Yes | Your target allows about 1 failure in 1,000 loads. |
| Time until a new post appears in a feed | Yes | A feed can load without errors and still be old. This is the only metric here that shows it from the user's side. |
| Age of the oldest job in the queue | Yes | It shows how far the feed updates are behind. If it keeps growing, add workers. |
| **If** they chose fan-out on read | Not needed | You have no queue, because you build each feed when it is opened. |
| QPS and utilisation of each component | Yes | Add capacity before you reach 1.3 times your peak QPS, because your bottleneck is full at that point. |
| Health of every server, including the spares | Yes | Users don't notice when a spare fails. The next failure is the one that hurts. |
| **If** they have no standby | Yes | Users don't notice when a spare fails. Your database has no second copy yet, so add one first. |
| Average latency over a month | Leave it out | A monthly average hides a bad hour. |
| Which posts each user reads | Leave it out | It doesn't show whether the system works, and it is private data. |

**Which alert should page an engineer at night?**

| Option | We say | Feedback |
|---|---|---|
| One server has failed, but no requests are failing | Possible, but others fit better | Users notice nothing, so a ticket for the morning is usually enough. If you page people for problems that can wait, they learn to ignore pages. |
| Too many feed loads are failing | Our choice | Users are affected right now. Your target allows about 1 failure in 1,000 loads. |
| **If** they chose fan-out on write, or both methods, we add | | Also page when new posts reach feeds very late, because that causes no errors. |
| The database disk is half full | Poor fit here | That takes a long time to become a problem. Plan more capacity during the day. |

**How do you deploy a new version to your app servers?**

| Option | We say | Feedback |
|---|---|---|
| All servers at once | Poor fit here | If the new version is broken, everything breaks together. |
| In a one-hour maintenance window at night | Poor fit here | People read their feed at night too. Your target allows only about 43 minutes of downtime a month. |
| In a rolling deployment | Our choice | Update the servers in small groups, while the others keep serving. Never take out more servers than you have spare. In your design, that is 1. If the error rate rises, roll back. The trade-off is that two versions run side by side for a while. |
| **If** they have one app server | Our choice | You have only one app server, so the system stops while you update it. Add a second one first. Then update one at a time, and roll back if the error rate rises. |
| **If** they have no spare app server | Our choice | Update one server at a time. You have no spare app server, so add one first, or deploy when traffic is low. If the error rate rises, roll back. |

**When can you trust a backup?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| When the backup job succeeds | Poor fit here | It may still be missing data, or nobody may know how to restore it. |
| After a successful restore test | Our choice | Practise restoring, and time it. By our estimate, restoring one of your database servers takes about 5.1 hours. We assume 0.1 GB a second, and the data after 5 years. Check that this meets your recovery time objective (RTO). |
| When it is as big as the last one | Poor fit here | The size doesn't show that the data inside can be read. |

**You must cut the running cost. What do you do first?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| Run only one server of each type | Poor fit here | Then the next failure is an outage, and you would miss your availability target. |
| Find the largest cost, such as photos, and start there | Our choice | Photos grow by about 360 TB a year by our estimate, far more than the text. Old photos are rarely opened, so move them to a cheaper storage class. The trade-off is that opening an old photo can be slower or cost more. Check real prices with a provider. |
| Migrate to a cheaper database | Possible, but others fit better | It may pay off later, but a migration takes engineering time and adds risk. Measure first. |

## 10. Security and constraints

**Which other security measures would you include? (experienced only)**

| Item | We say | Feedback |
|---|---|---|
| TLS in transit, and encryption for disks and backups | Yes | It stops others from reading or changing data. Someone must manage the certificates and keys. |
| Check on the server who may change each post | Yes | Hiding a button doesn't stop anyone from calling the API directly. |
| Remove the location from uploaded photos | Yes | Many phones save the place where a photo was taken. Users may not know that they are sharing it. |
| Use secret post IDs to protect the posts | Leave it out | All posts are public here, so a secret ID protects nothing. It isn't access control either. |

**One client creates thousands of posts a minute. What do you do?**

| Option | We say | Feedback |
|---|---|---|
| Add more servers | Poor fit here | You would pay to help someone misuse your service. |
| Add rate limiting for each account | Our choice | Return 429 Too Many Requests above a limit. One person can have many accounts, so also limit new accounts and each IP address. The trade-off is that many real users can share one IP address, so keep that limit higher. |
| **If** they chose fan-out on write, or both methods, we add | | Each post that you stop also saves many feed updates. |
| Block their IP address permanently | Possible, but others fit better | It stops them for now, but many real users can share one IP address, and an attacker can move to another. |

**Someone publishes a harmful post, and it spreads quickly. What should the design already have?**

| Option | We say | Feedback |
|---|---|---|
| Nothing, because users are responsible for their posts | Poor fit here | People get hurt, and nobody can stop the post from spreading. |
| An automatic scan of each new post | Possible, but others fit better | A good start, but a scan misses some posts and blocks some good ones. |
| A scan, a way to report posts, and people who review them | Our choice | Each one catches what the others miss. A reviewer can then remove the post for everyone. The trade-off is the cost of the review team. |
| **If** they left out deleting posts, we add | | You left out deleting posts in step 1. This is one more reason to include it. |

**Clients upload photos directly to object storage. How do you keep that safe?** (experienced only) (only if they use object storage)

| Option | We say | Feedback |
|---|---|---|
| Let anyone upload to the storage | Poor fit here | Strangers could fill it with any files, and you would pay for them. |
| Give out a pre-signed URL for one file | Our choice | The app server checks who the user is, and returns a URL that allows one upload and expires after a few minutes. Limit the size and the file type, and check the file before you show it. The trade-off is one more request for each photo. |
| Send every photo through the app servers | Also fine | You can check each photo before you store it. But large files then use the bandwidth of servers that are sized for small requests. |

**Someone publishes a post that contains JavaScript code. What do you do?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| Show it as plain text | Our choice | Escape the text when you display it, so that a browser never runs it. Running it in other users' browsers is an attack called cross-site scripting (XSS). The trade-off is that every screen that shows a post must do this. |
| Reject posts that contain code | Possible, but others fit better | Developers do share code in posts, and a filter can miss some attacks. You would still have to escape the text. |
| Nothing, because browsers are safe | Poor fit here | The code would run as if it came from your site. It could then act as the user who is reading the post. |

**The whole region goes down. What is your plan?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| Use another copy of the database | Poor fit here | All the servers in this design are in one region, so every copy goes down together. |
| Accept the risk, and say so | Our choice | Feeds stop until the region is back. We accept that, because a small team would have to operate the second region, and your target allows about 43 minutes of downtime a month. |
| **If** their target is 99.99% | Possible, but others fit better | One region is simpler to operate, but your target allows only about 4.3 minutes of downtime a month. One region failure could use far more. |
| Run in a second region too | Also fine | It protects you, but it is much more to operate. We left it out for a small team. |
| **If** their target is 99.99% | Our choice | Your target allows only about 4.3 minutes of downtime a month, so a single region is a real risk. Multi-region is much more to operate, so check that you truly need that target. |

**Summarise your design, as if to an interviewer.** (experienced only)

- I said how a post gets into feeds, and which requirement decided it
- I said what the trade-offs are
- I named the bottleneck, with a number
- I said what I would change first as traffic grows

## Sources
- [Amazon RDS: failover times](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.Failover.html)
- [OWASP: redirects](https://cheatsheetseries.owasp.org/cheatsheets/Unvalidated_Redirects_and_Forwards_Cheat_Sheet.html)

## Recap
Worked out from their own design.

With ours, and both methods:

- **How posts reach feeds:** You update feeds when someone posts (fan-out on write). Loads are cheap, but each post causes many updates, and followers see it a few seconds later. Posts from very large accounts are added when a feed is opened.
- **What you built:** 2 load balancers, 3 app servers, 2 queue servers, 2 workers, 2 cache servers, 10 database servers (5 shards, 2 in each). That is 21 servers in all.
- **The trade-offs:** The prepared feeds are copies, so a deleted post must be skipped on each load. The standby databases serve no traffic. New posts wait if the only standby fails, because replication is synchronous.
- **The bottleneck:** The cache servers, overloaded above about 1.3 times your peak QPS.
- **When storage runs out:** After about 5.5 years, if new posts keep coming at the same rate.
- **What to do next as it grows:** Add more cache servers first, and split the feeds across them.

With ours, and fan-out on read:

- **How posts reach feeds:** You build each feed when it is opened (fan-out on read). Posts appear at once, but each load needs many queries.
- **What you built:** 2 load balancers, 3 app servers, 3 cache servers, 10 database servers (5 shards, 2 in each). That is 18 servers in all.
- **The trade-offs:** The standby databases serve no traffic. New posts wait if the only standby fails, because replication is synchronous.
- **The bottleneck:** The app servers, overloaded above about 1.6 times your peak QPS.
- **When storage runs out:** After about 5.5 years, if new posts keep coming at the same rate.
- **What to do next as it grows:** Add more app servers first. That is easy, because they are stateless.

It also lists every choice they made that we call a poor fit, so they can go back and change it.

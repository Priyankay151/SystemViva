# URL shortener: the changed retry problem

**Status: approved.** Made by `python -m app.practice_retry review`. Change `practice-retry.json`, not this file.

Shown with our own numbers. The app uses the learner's numbers and design. Lines starting with **If** apply when they decided something different.

## Reads grow 10 times

Interviewer: Our short URLs are getting popular. Across all of them, people open each one 10 times more often. How does your design change?

People create the same number of URLs, so write QPS and storage stay the same.

**Without a cache**

| Component | Before | Our new size | Right answer | We say |
|---|---|---|---|---|
| Load balancer | 2 load balancers | 2 load balancers | Stays the same | Every redirect passes through a load balancer. It only forwards requests, so one handles far more traffic than an app server. At peak, about 35,000 QPS arrives. Your 2 load balancers can handle about 100,000. |
| App server | 3 app servers | 20 app servers | Needs more | Every redirect needs an app server, so the load on them grows with the reads. App servers are stateless, so you can add more. At peak, about 35,000 QPS arrives. Your 3 app servers can handle about 6,000. |
| Database | 1 shard | 2 shards | Needs more | Without a cache, every read reaches the database. Adding a cache would absorb about 80% of them. If that isn't enough, shards split the rest. The database gets about 35,000 QPS at peak and can handle about 5,000. The data needs about 1,800 GB, and you have room for about 2,000 GB. |

Our new design has 2 cache servers.
**Which component is the bottleneck, and why?** (experienced only) The bottleneck is the database. Database: The database gets about 35,000 QPS at peak and can handle about 5,000. The data needs about 1,800 GB, and you have room for about 2,000 GB. For the database, the reason is QPS. Its storage still has room.

**With a cache**

| Component | Before | Our new size | Right answer | We say |
|---|---|---|---|---|
| Load balancer | 2 load balancers | 2 load balancers | Stays the same | Every redirect passes through a load balancer. It only forwards requests, so one handles far more traffic than an app server. At peak, about 35,000 QPS arrives. Your 2 load balancers can handle about 100,000. |
| App server | 3 app servers | 20 app servers | Needs more | Every redirect needs an app server, so the load on them grows with the reads. App servers are stateless, so you can add more. At peak, about 35,000 QPS arrives. Your 3 app servers can handle about 6,000. |
| Cache | 2 cache servers | 2 cache servers | Stays the same | Every redirect checks the cache first, so its traffic grows with the reads. At peak, about 35,000 QPS arrives. Your 2 cache servers can handle about 100,000. |
| Database | 1 shard | 2 shards | Needs more | The cache absorbs about 80% of the reads, but the reads it misses still grow. Shards split them. The database gets about 7,000 QPS at peak and can handle about 5,000. The data needs about 1,800 GB, and you have room for about 2,000 GB. |


**Which component is the bottleneck, and why?** (experienced only) The bottleneck is the app servers. App server: At peak, about 35,000 QPS arrives. Your 3 app servers can handle about 6,000.

- Database, **if** their cache is overloaded: Your cache is overloaded, so the reads go to the database instead.
- Database, **if** they use a cache: The cache absorbs about 80% of the reads, but the reads it misses still grow.
- Database, when it needs more and **if** only their storage is too small: More reads don't add data, but your storage is already full. Add shards.
- Database, when it needs more and **if** their cache is overloaded: Add cache servers first, because a cache that can keep up absorbs about 80% of the reads.
- Database, when it needs more and **if** they use a cache, and their shard key isn't the short code: Your shard key isn't the short code, so more shards don't reduce the reads on each one. Change the shard key.
- Database, when it needs more and **if** their shard key isn't the short code, and they have no cache: Your shard key isn't the short code, so more shards don't reduce the reads on each one. Add a cache, and change the shard key.
- Database, when it needs more and **if** they use a cache: Shards split them.

## Writes grow 10 times

Interviewer: Companies now create short URLs in bulk through our API, so we create 10 times more. Most are rarely opened, so total reads stay the same. How does your design change?

The total number of redirects stays the same, so read QPS doesn't change.

**Without a cache**

| Component | Before | Our new size | Right answer | We say |
|---|---|---|---|---|
| Load balancer | 2 load balancers | 2 load balancers | Stays the same | Creates pass through a load balancer too. They add about 9% to its total load. At peak, about 3,800 QPS arrives. Your 2 load balancers can handle about 100,000. |
| App server | 3 app servers | 3 app servers | Stays the same | Creates need an app server too. They add about 9% to the total load. At peak, about 3,800 QPS arrives. Your 3 app servers can handle about 6,000. |
| Database | 1 shard | 10 shards | Needs more | Every new URL is another record to store and another write to the primary. A cache reduces neither. Shards split both. The database gets about 3,800 QPS at peak and can handle about 5,000. The data needs about 18,000 GB, and you have room for about 2,000 GB. |


**Which component is the bottleneck, and why?** (experienced only) The bottleneck is the database. Database: The database gets about 3,800 QPS at peak and can handle about 5,000. The data needs about 18,000 GB, and you have room for about 2,000 GB. For the database, the reason is storage. Its QPS is within the limit.

**With a cache**

| Component | Before | Our new size | Right answer | We say |
|---|---|---|---|---|
| Load balancer | 2 load balancers | 2 load balancers | Stays the same | Creates pass through a load balancer too. They add about 9% to its total load. At peak, about 3,800 QPS arrives. Your 2 load balancers can handle about 100,000. |
| App server | 3 app servers | 3 app servers | Stays the same | Creates need an app server too. They add about 9% to the total load. At peak, about 3,800 QPS arrives. Your 3 app servers can handle about 6,000. |
| Cache | 2 cache servers | 2 cache servers | Stays the same | A cache absorbs only reads, and the reads stay the same. Our simulator also sends each create to the cache, which adds about 9% to its load. At peak, about 3,800 QPS arrives. Your 2 cache servers can handle about 100,000. |
| Database | 1 shard | 10 shards | Needs more | Every new URL is another record to store and another write to the primary. A cache reduces neither. Shards split both. The database gets about 1,000 QPS at peak and can handle about 5,000. The data needs about 18,000 GB, and you have room for about 2,000 GB. |


**Which component is the bottleneck, and why?** (experienced only) The bottleneck is the database. Database: The database gets about 1,000 QPS at peak and can handle about 5,000. The data needs about 18,000 GB, and you have room for about 2,000 GB. For the database, the reason is storage. Its QPS is within the limit.

- Database, when it needs more and **if** they shard by date: More shards add storage. But your shard key is a date, so all new writes still go to the same shard. To split the writes too, change the shard key.


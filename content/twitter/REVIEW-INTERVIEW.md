# Twitter app: what the interviewer asks

**Status: approved.** Made by `python -m app.interview review`. Change `interview.json`, not this file.

## The opening

The learner goes from requirements to a sized design. Nothing is marked here. What they say counts later, so a point they cover isn't asked again. They can skip any of these.

**Clarify: "Design an app like Twitter. Before you draw anything: what must it do, and what would you ask me?"**

- **Hint:** What do users write, and what do they read? Then ask about anything that could change your design.
- **Bigger hint:** Ask how much traffic to expect, whether the feed is in time order, how many followers one account can have, and how soon they must see a new post.
- **Our answer:** Users create posts, follow accounts, and load a home feed with the newest posts from those accounts. I would ask how much traffic to expect each day, whether the feed is in time order or ranked, how many followers the largest account has, and how soon followers must see a new post. Likes, search and direct messages can wait.

**Estimate: "Roughly how much traffic and storage should we plan for? Say what you assume."**

- **Hint:** Start with new posts per day, then ask how often people open their feed.
- **Bigger hint:** Divide the daily total by about 100,000 seconds, then allow for the peak. For storage, multiply the number of posts by the size of each.
- **Our answer:** I assume 5 million new posts a day, 20 feed loads for each post, and a peak of 3 times the average. That is about 174 write QPS and 3,500 read QPS at peak, so the system is read-heavy. At about 1 KB for each post, storage is about 9,100 GB after 5 years. That is more than the 2,000 GB we allow on one database server, so I would plan to shard.

**Design: "Now walk me through your design, from the user to the data. Start simple. We'll decide how many of each next."**

- **Hint:** Which component receives the request first, and where is each post saved?
- **Bigger hint:** Follow one new post and one feed load. Which component does the work, which one stores the data, and where does each feed come from?
- **Our answer:** A user's request goes to a load balancer, then to an app server. The app server saves posts in a database, and puts a job on a queue. Workers take the job, look up the followers in the database, and add the post to each follower's feed in a cache. To load a feed, the app server reads that cache, and uses the database for anything missing.

**How many: "How many of each component do you need, and why? Use your own estimate, or about 3,600 QPS and 9,100 GB. One app server handles about 2,000 QPS, one load balancer, cache or queue 50,000, and one database server 5,000, with up to 2,000 GB. If you use workers, one does 500 jobs a second."**

- **Hint:** For each component, divide the peak work that reaches it by what one can handle, and round up. Then check storage, and ask what happens when one fails. If you use workers, one job can update 100 feeds. If you keep feeds in a cache, assume that a large cache server holds about 200 GB.
- **Bigger hint:** With our estimate, 3,600 ÷ 2,000 is a little under 2, so 2 app servers can handle it, plus one in case of a failure. If you update feeds when someone posts, multiply about 174 posts a second by 200 followers. If you build feeds when they are opened, multiply 3,500 loads by about 20 queries. Which component gets that work?
- **Our answer:** At about 3,600 QPS, 2 app servers can handle the traffic, so I run 3 in case one fails. The cache gets about 42,000 QPS, mostly feed updates, and the feeds need about 100 GB of memory. One large cache server could handle that, so I run 2 and keep each feed on both. If each job updates 100 feeds, there are fewer than 500 jobs a second. One worker could do that, so I run 2 in case one fails. I run 2 load balancers and 2 queue servers, so neither is a single point of failure. Posts need about 9,100 GB, so I use 5 database shards, each with a standby. The trade-off is paying for spare capacity.

When they clarify, the interviewer answers with what you approved in the requirements. Beginners can pick from the same questions:

- What traffic should we expect each day? *5 million new posts and 100 million feed loads.*
- Is the feed in time order, or ranked? *Newest first.*
- How many followers can one account have? *About 200 on average, and up to 5 million.*
- How soon must followers see a new post? *Within about 5 seconds for most followers. The author sees it at once.*
- Who can read a post? *Anyone. All posts are public.*
- Can posts include photos or videos? *Photos, but not videos.*
- Can users delete or edit a post? *They can delete it, but not edit it.*
- What constraints must we work within? *One region, a small team, and widely used tools.*

## The follow-up questions

The learner leads. Then the interviewer asks up to 6 follow-up questions, about the first points in this list that they missed or left vague. Beginners can be asked about 14 points, and experienced learners about 18.

A point is **covered** when the answer says everything it needs, and **vague** when it says only some of it.

## The order

| | Point | Practise | Why it is here |
|---|---|---|---|
| 1 | **Loading the home feed**<br>Must cover | Step 6: High-level design | Feed loads are almost all of the traffic. If this flow is slow or wrong, nothing else matters. |
| 2 | **Getting a post into feeds**<br>Must cover | Step 7: Choices | This is the main decision in this problem. It decides which component does most of the work. |
| 3 | **Accounts with millions of followers**<br>Must cover | Step 8: Failures and growth | One post from a very large account can delay everyone else's posts. |
| 4 | **Durability of posts**<br>Must cover | Step 6: High-level design | A feed can be rebuilt from posts, but nothing can rebuild a lost post. |
| 5 | **Availability and freshness**<br>Must cover | Step 2: Non-functional requirements | It decides whether the work after a post can happen later, and what users see during a failure. |
| 6 | **Scope**<br>Should cover | Step 1: Functional requirements | It shows that you design what was asked, and nothing more. |
| 7 | **Estimates**<br>Should cover | Step 3: Numbers | Without rough numbers, you can't justify a cache, a queue or a shard. |
| 8 | **Data model**<br>Should cover | Step 4: Data model | The keys decide whether a feed needs a few lookups or a slow search. |
| 9 | **Choice of database**<br>Should cover | Step 7: Choices | It is hard to change later, and interviewers listen for the reason. |
| 10 | **Storing photos**<br>Should cover | Step 6: High-level design | Photos need far more storage and bandwidth than text. |
| 11 | **API**<br>Should cover | Step 5: API calls | It is the contract with your clients, and it shows that each requirement has an endpoint. |
| 12 | **Deleting a post** (experienced only)<br>Should cover | Step 7: Choices | A deleted post can live on in many prepared feeds and caches. |
| 13 | **How to shard posts** (experienced only)<br>Should cover | Step 4: Data model | Storage passes one server, and a poor shard key is hard to change. |
| 14 | **Losing the prepared feeds**<br>If time allows | Step 8: Failures and growth | Many designs lose no data here, but the rebuild can overload the database. |
| 15 | **Misuse**<br>If time allows | Step 10: Security and constraints | Anyone can post, so someone will misuse it. |
| 16 | **Monitoring**<br>If time allows | Step 9: Running it | Feeds can fall behind without any errors, so users may notice first. |
| 17 | **Inactive users** (experienced only)<br>If time allows | Step 7: Choices | Preparing feeds for people who never open them wastes work and memory. |
| 18 | **Loading older posts** (experienced only)<br>If time allows | Step 5: API calls | New posts arrive while a user scrolls, so simple page numbers repeat or skip posts. |

## Must cover

### 1. Loading the home feed

**"Walk me through what happens when a user opens their home feed."**

A good answer says:
- The app server finds the posts for this user, for example from a prepared feed or from the accounts they follow.
- The user gets the newest posts first.
- Something that keeps the load fast, such as a cache, a batch lookup or a small page. (experienced only)

Also right:
- Building the feed when it is opened, if they say how it finds the posts.
- Keeping only post IDs in the feed, then loading the posts in one batch.

Not enough:
- Naming the components without saying what each one does with the request.
- Returning all recent posts, and not only those from accounts the user follows.

- **Hint:** Follow one request from the app to the data, and back.
- **Bigger hint:** The request tells you who the user is. How do you find the newest posts from the accounts they follow?
- **Our answer:** The load balancer sends the request to an app server. The app server reads the user's feed from a cache, which holds a list of post IDs, newest first. It then loads those posts in one batch, from a cache where possible, skips any that were deleted, and returns the first 20. If the feed isn't in the cache, it builds one from the database.

### 2. Getting a post into feeds

**"One post must appear in the feeds of about 200 followers. Do you do that work when someone posts, or when a follower opens their feed? Why?"**

A good answer says:
- The answer says whether feeds are updated when someone posts or built when they are opened.
- A reason that comes from this system, such as far more reads than writes, or low latency.
- What the choice costs, such as many writes for each post, delayed feeds, or more work on every load. (experienced only)

Also right:
- Fan-out on write, fan-out on read, or both together.
- Building feeds when they are opened, if they say how the database or a cache handles the extra reads.

Not enough:
- Saying that a cache makes it fast, without saying how a post gets into a feed.
- Making the author wait until every follower's feed is updated.

- **Hint:** Compare how often people post with how often they open their feed.
- **Bigger hint:** There are about 20 feed loads for each post. Would you rather do the work once for each post, or again on every load?
- **Our answer:** I would do it when someone posts, which is called fan-out on write. The app server saves the post and puts a job on a queue, and workers look up the followers and add the post ID to each follower's feed in a cache. There are 20 feed loads for each post, so this keeps each load cheap. The trade-off is about 35,000 feed updates a second at peak, and followers see a post a little later.

### 3. Accounts with millions of followers

**"An account with 5 million followers publishes a post. What happens in your design, and what would you change, if anything?"**

A good answer says:
- The problem that this post causes, such as millions of feed updates, a long delay, or very many reads of the same posts.
- A way to handle it that fits their design, such as adding this account's posts when a feed is opened, or caching its posts.

Also right:
- Fan-out on read for every account, if they say how they handle many reads of the same posts.
- A separate queue for large accounts, if they accept that some followers see the post later.

Not enough:
- Only adding more servers, with no idea of how much work one post creates.
- Saying that a queue solves it, without mentioning the delay.

- **Hint:** How much work does this one post create, and when does that work happen?
- **Bigger hint:** If you update feeds when someone posts, that is 5 million updates, and a cache handles about 50,000 QPS. If you build feeds when they are opened, millions of loads read the same few posts. Which one is yours, and which component suffers?
- **Our answer:** With fan-out on write, this post needs 5 million feed updates. At 50,000 QPS, one cache server would need about 100 seconds for this post alone, while other posts wait. So I would not fan out posts from very large accounts. I would keep their recent posts in a cache, and merge them in when a follower opens the feed. The trade-off is two code paths, and a little more work on each load.

### 4. Durability of posts

**"A published post must never be lost. When do you tell the user that it is published, and what if a database server fails just after that?"**

A good answer says:
- They confirm only after the post is saved in durable storage.
- The post survives the failure, because another server already has it.

Also right:
- Synchronous replication to a standby or a replica.
- A managed database that saves each write in several places before it confirms.
- Confirming after a durable queue has saved the post on several servers, if they say how the author sees it at once.

Not enough:
- Asynchronous replication alone. The newest posts could be lost.
- Confirming when the post is only in a cache or in memory.
- Only backups. Anything saved after the last backup could be lost.

- **Hint:** How many servers have the post at the moment you confirm it?
- **Bigger hint:** Compare synchronous and asynchronous replication. Which one can lose the newest posts?
- **Our answer:** I confirm after the primary and a standby both have the post. This is synchronous replication, so if the primary fails, the standby still has it. I don't wait for the followers' feeds, because those can be rebuilt. The trade-off is slightly higher write latency.

### 5. Availability and freshness

**"What matters more for the home feed: that it always loads, or that it always shows the very latest posts? What target would you set?"**

A good answer says:
- That loading matters more, so a slightly old feed is acceptable.
- A target with a number, such as 99.9% availability or a delay of a few seconds.
- What this allows in the design, such as asynchronous feed updates or serving an old feed during a failure. (experienced only)

Also right:
- Choosing fresh data first, if they say what it costs and why this app needs it.
- Different targets for the author and the followers.

Not enough:
- Saying that both are always needed, with no target.

- **Hint:** Which is worse for a user: an error page, or a post that arrives a few seconds late?
- **Bigger hint:** Suppose a new post takes 5 seconds to appear. Who would notice: the author or the followers?
- **Our answer:** Loading matters more, because a slightly old feed is better than an error page. I would target 99.9% availability, and show new posts to most followers within about 5 seconds. Authors should see their own post at once, which is called read-your-writes consistency. For followers, eventual consistency is enough, so feed updates can be asynchronous. The trade-off is that two followers may briefly see different feeds.

## Should cover

### 6. Scope

**"What must users be able to do, and what did you leave out of scope?"**

A good answer says:
- Create a post, and load a home feed.
- Follow an account.
- At least one feature that is out of scope, or a question that settles the scope.

Also right:
- Including extras such as likes or search, if they say so on purpose.

Not enough:
- A long list of features with nothing left out.

- **Hint:** Start with what every user does.
- **Bigger hint:** One action writes a post, one reads the feed, and one decides whose posts appear in it. Which other features could wait?
- **Our answer:** Users can create a post, follow an account, load their home feed, and delete their own post. Likes, search, ranking and direct messages are out of scope for now.

### 7. Estimates

**"Roughly how much traffic and storage do you expect, and what do those numbers tell you?"**

A good answer says:
- A rough QPS, based on an assumption they state.
- A rough total for storage.
- What at least one of the numbers decides in the design.
- They allow for peak traffic, not only the average. (experienced only)

Also right:
- Any reasonable assumptions. We check the method, not the exact number.

Not enough:
- Numbers that lead to no decision.

- **Hint:** Start with new posts per day, then ask how often people open their feed.
- **Bigger hint:** Divide the daily total by about 100,000 seconds, then allow for the peak. For storage, multiply the number of posts by the size of each.
- **Our answer:** I assume 5 million new posts a day, 20 feed loads for each post, and a peak of 3 times the average. That is about 174 write QPS and 3,500 read QPS at peak, so the system is read-heavy. At about 1 KB for each post, storage is about 9,100 GB after 5 years. That is more than the 2,000 GB we allow on one database server, so I would plan to shard.

### 8. Data model

**"What do you store for posts and for follows, and how do you look them up?"**

A good answer says:
- A post has an ID, its author, its text and the time it was created.
- A follow links the follower to the account they follow.
- An index or key that finds an author's newest posts, or an account's followers, without scanning everything. (experienced only)

Also right:
- Storing each follow twice, once for each direction.
- A post ID that sorts by time, in place of a separate timestamp.

Not enough:
- Keeping the list of followers inside one user record. Large accounts have millions.

- **Hint:** What links a post to the people who should see it?
- **Bigger hint:** You need three lookups: posts by one author, the accounts a user follows, and the followers of an account. Which key helps with each?
- **Our answer:** I store posts with an ID, author ID, text, photo URL and created timestamp. I index them by author and time, to find an author's newest posts. I store follows as pairs of follower and followed account, indexed in both directions, because I need both a user's followers and the accounts they follow.

### 9. Choice of database

**"Which kind of database would you choose for posts, and why?"**

A good answer says:
- A named kind of database, or a product.
- A reason that comes from this system, such as looking up posts by author and time, durability or data size.
- What they give up, or when another kind would be better. (experienced only)

Also right:
- Relational, key-value, wide-column and document databases can all fit, if the reason does.

Not enough:
- Saying only that NoSQL scales better, or that they have used it before.
- An in-memory store as the only copy of the posts.

- **Hint:** How are posts looked up, and how much data is there?
- **Bigger hint:** You read one author's newest posts, and storage passes one server. Compare a relational database that you shard with a wide-column store.
- **Our answer:** I would choose a wide-column database. It keeps each author's posts together in time order, and it shards the data for me, which matters at about 9,100 GB. The trade-off is that I can't join tables, so I must plan each lookup in advance. A sharded relational database would also work, with more to operate.

### 10. Storing photos

**"Some posts include a photo. Where do you store the photos, and how do they reach users?"**

A good answer says:
- Photos go to object storage or another file store, not into the database rows.
- A CDN or a cache serves them close to the user. (experienced only)
- The post keeps only a link or an ID for its photo.

Also right:
- Uploading straight from the app to object storage, with a link that works for a short time.

Not enough:
- Saving photos on one app server. Other servers can't see them, and they are lost if it fails.

- **Hint:** Compare the size of a photo with the size of a short text.
- **Bigger hint:** The database needs to find a photo, not to hold it. What could a post store in place of the photo?
- **Our answer:** I store photos in object storage, and the post keeps only the photo's URL. A CDN serves the photos from a location near the user, so most downloads never reach our servers. The trade-off is one more service to pay for, and a deleted photo must also be removed from the CDN.

### 11. API

**"Which endpoints does this service need? Give the method and the response for each."**

A good answer says:
- A POST that creates a post, and returns it or its ID.
- A GET that returns the home feed.
- The feed is returned in pages, with a cursor or a limit. (experienced only)

Also right:
- An idempotency key, so that a retry doesn't create the same post twice.
- Any clear path names.
- Endpoints to follow an account and to delete a post.

Not enough:
- A GET that creates a post. Browsers and proxies may repeat it.

- **Hint:** Write one endpoint for each action.
- **Bigger hint:** Which method creates something, and which one only reads? How much of the feed do you return at once?
- **Our answer:** POST /api/posts takes the text and returns 201 with the new post. It also takes an idempotency key, so a retry doesn't post twice. GET /api/feed returns the newest 20 posts, with a cursor for the next page. PUT /api/following/42 follows account 42, and DELETE unfollows it. DELETE /api/posts/123 deletes a post, and returns 403 if the caller isn't its author.

### 12. Deleting a post (experienced only)

**"A user deletes a post that many followers have already seen. How do you make sure that nobody sees it again?"**

A good answer says:
- The post is marked as deleted, or removed, in the database.
- Other copies, such as in feeds or caches, are not shown any more, for example because each load checks the post first. Or they say that there are no other copies.

Also right:
- Removing it from every feed in the background, if each load also checks it until then.

Not enough:
- Only deleting it from the database, when copies of the text are kept elsewhere.
- Relying only on removing it from every feed. That can take minutes for a large account.

- **Hint:** Where else could this post be stored?
- **Bigger hint:** Think of the database, any cache and any prepared feed. What could you check each time, just before you show a post?
- **Our answer:** I mark the post as deleted in the database, and delete its cached copy. Feeds hold only post IDs, so every load fetches the posts and skips any that are deleted. The IDs can stay in the feeds until newer posts push them out. The trade-off is that every load needs this check.

### 13. How to shard posts (experienced only)

**"Posts need more storage than one database server has. Which shard key would you use, why, and what does it make harder?"**

A good answer says:
- They name a shard key, such as the author ID or the post ID.
- A reason for that key, such as reading one author's posts from one shard, or spreading posts evenly.
- What it makes harder, such as a hot shard for a popular author, or asking many shards for one author's posts.

Also right:
- A database that shards for you, if they still name the key.

Not enough:
- Sharding only by date. All new posts go to one shard, and most reads do too.

- **Hint:** Which lookup do you make most often: one author's posts, or a batch of posts by ID?
- **Bigger hint:** Shard by author, and one author's posts are together. Shard by post ID, and posts spread evenly. What does each one cost?
- **Our answer:** I would shard by author ID. One author's newest posts are then on one shard, which helps when I build a feed or show a profile. Feeds must store the author ID with each post ID, so that a load knows which shard to ask. The trade-off is that a very popular author can create a hot shard, so I cache their recent posts.

## If time allows

### 14. Losing the prepared feeds

**"Suppose all of your cached data is lost at once. What do users see, and how do you recover?"**

A good answer says:
- No posts are lost, because the database still has them.
- Feeds are built again from the database, so loads are slower or the database may be overloaded.
- A way to protect the database, such as limiting how many feeds are rebuilt at once. (experienced only)

Also right:
- A design with no cache, if they say that nothing changes.

Not enough:
- Saying that the posts are lost.
- Restoring the cache from last night's backup, with no plan for newer posts.

- **Hint:** Which of your data exists only in a cache, if any?
- **Bigger hint:** Without cached data, every feed load needs the database. Suppose each one takes about 20 queries. What happens at peak?
- **Our answer:** No posts are lost, because the database holds them. But at peak, building every feed would need about 69,000 QPS from the database, far more than it can handle. I would rebuild each feed once, when its user returns, limit how many are rebuilt at the same time, and show a shorter feed until then. I also keep a second copy of the cache, so that one failure doesn't cause this.

### 15. Misuse

**"How could someone misuse this service, and what would you do about it?"**

A good answer says:
- One realistic misuse, such as spam posts, fake accounts or reading private data.
- A protection that fits that misuse.
- What the protection costs, or what it misses. (experienced only)

Also right:
- Deleting or posting as another user, with a check on who is signed in.

Not enough:
- Adding more servers to handle the misuse.

- **Hint:** What could one person do with a thousand accounts?
- **Bigger hint:** Think of a script that posts thousands of times a minute. How would you slow it down?
- **Our answer:** Someone could post spam from many fake accounts. I would rate-limit posts and follows for each account and IP address, let users report spam, and remove accounts that break the rules. The trade-off is that strict limits also stop some real users.

### 16. Monitoring

**"Your service is live. How would you find out that new posts are not reaching feeds, or that feeds are failing to load?"**

A good answer says:
- A metric that shows what users experience, such as feed error rate, p95 latency or the time until a post appears.
- An alert that tells someone to act.

Also right:
- A test account that posts every minute and checks a follower's feed.
- The age of the oldest job in a queue.

Not enough:
- Waiting for users to complain.
- Only CPU use, or only a monthly average.

- **Hint:** What would users notice first?
- **Bigger hint:** A feed can load without errors and still be old. Which metric would show that?
- **Our answer:** I would monitor feed error rate and p95 latency, and the age of the oldest job in the queue, which shows how far feeds are behind. I would page an engineer when any of them passes our target.

### 17. Inactive users (experienced only)

**"Many users haven't opened the app for months. Would you handle their feeds differently? Why?"**

A good answer says:
- Don't prepare or keep feeds for inactive users, or say why their design has nothing to change.
- What happens when such a user returns, such as building the feed from the database.

Also right:
- Fan-out on read, where feeds are built only when they are opened.

Not enough:
- Deleting the accounts or the follows of inactive users.

- **Hint:** Who reads the feed that you prepared for them?
- **Bigger hint:** If you skip these users, what must happen on the day that one of them comes back?
- **Our answer:** I would not update feeds for users who haven't opened the app for about 30 days. This saves feed updates and cache memory. When one returns, I build the feed from the database once, and then keep it updated again. The trade-off is one slower load.

### 18. Loading older posts (experienced only)

**"A user scrolls down while new posts keep arriving. How do you return the next page without repeating or skipping posts?"**

A good answer says:
- A cursor: the next page starts after the last post that the user saw.
- Why page numbers or offsets go wrong: new posts move everything down.

Also right:
- Any key that sorts by time, such as a time-ordered post ID.

Not enough:
- An offset such as "skip 20".

- **Hint:** What changes in the list between the first request and the second?
- **Bigger hint:** The list grows at the top. What could the client send back that doesn't move?
- **Our answer:** I return a cursor with each page, which holds the ID of its last post. The next request asks for posts older than that ID, so new posts at the top don't change it. Post IDs sort by time. The trade-off is that a user can't jump straight to page 10, which a feed doesn't need.

## Attacks

The simulator still proves what breaks, and we ask only about attacks that break the design. The ones that break the most critical flow come first, then we follow the order below. If nothing breaks it, the last challenge is 50 times the traffic, as today. A design that can't handle an ordinary day faces that first, as today. Components not listed here come last. If the extra traffic alone does most of the damage, we don't also fail a component. We don't add traffic to a design that can't handle an ordinary day.

**Flows, most critical first**

1. **Feed loads:** Almost all of the traffic. It is what users do most.
2. **New posts:** Little traffic, and the user can retry a failed post. A post that was confirmed must still never be lost.

| | Attack | We ask | Why it is here |
|---|---|---|---|
| 1 | One cache fails | One copy of your cache just failed. What do users see, and why? | If feeds are kept in a cache, losing it sends every feed load to the database. |
| 2 | One database fails | In your database, a server that takes writes just failed. What do users see, and why? | It holds the posts and follows, which can't be rebuilt. |
| 3 | One load balancer fails | One copy of your load balancer just failed. What do users see, and why? | Every request passes through it, so a single one is easy to forget. |
| 4 | One app server fails | One copy of your app server just failed. What do users see, and why? | The others must take over its share of the traffic at peak. |
| 5 | One queue fails | One copy of your queue just failed. What do users see, and why? | It connects new posts to the feeds. |
| 6 | One worker fails | One copy of your worker just failed. What do users see, and why? | Posts are still saved, but they stop reaching feeds, and nobody sees an error. |
| 7 | 3 times peak traffic | Suppose traffic grows from about 3,600 QPS to 11,000 QPS at peak. Which component reaches its limit first, and why? | It shows the first bottleneck. If the design holds, the last challenge is much larger. |

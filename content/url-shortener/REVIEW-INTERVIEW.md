# URL shortener: what the interviewer asks

**Status: approved.** Made by `python -m app.interview review`. Change `interview.json`, not this file.

## The opening

The learner goes from requirements to a sized design. Nothing is marked here. What they say counts later, so a point they cover isn't asked again. They can skip any of these.

**Clarify: "Design a URL shortener. Before you draw anything: what must it do, and what would you ask me?"**

- **Hint:** What are the two things that users do? Then ask about anything that could change your design.
- **Bigger hint:** Ask how much traffic to expect, whether a short URL can change, and how soon a new one must work.
- **Our answer:** Users create a short URL, and anyone who opens it is redirected to the long URL. I would ask how much traffic to expect each day, whether we must be able to disable or edit a short URL, and whether a new one must work immediately. Custom aliases and click analytics can wait.

**Estimate: "Roughly how much traffic and storage should we plan for? Say what you assume."**

- **Hint:** Start with new URLs per day, then ask how often each one is opened.
- **Bigger hint:** Divide the daily total by about 100,000 seconds, then allow for the peak. For storage, multiply the number of URLs by the size of each.
- **Our answer:** I assume 1 million new URLs a day, 100 redirects for each, and a peak of 3 times the average. That is about 3,500 QPS at peak. At 500 bytes for each URL, doubled for indexes, storage is about 1,800 GB after 5 years. One database server is enough for now, but storage is close to the 2,000 GB we allow on it, so I would plan to shard.

**Design: "Now walk me through your design, from the user to the data. Start simple. We'll decide how many of each next."**

- **Hint:** Which component receives the request first, and where is each URL saved?
- **Bigger hint:** Follow one create and one redirect. Which component does the work, and which one stores the data? What spreads the requests when you have several servers?
- **Our answer:** A user's request goes to a load balancer, then to an app server. The app server reads from and writes to a database.

**How many: "How many of each do you need, and why? Assume that one app server handles about 2,000 QPS, one load balancer or cache 50,000, and one database server 5,000, with up to 2,000 GB."**

- **Hint:** For each component, divide the peak QPS that reaches it by what one can handle, and round up. Then ask what happens when one fails.
- **Bigger hint:** Suppose the peak is 3,500 QPS. 3,500 ÷ 2,000 is a little under 2, so 2 app servers can handle it. How many do you need if one can fail? Which other components have only one copy?
- **Our answer:** At about 3,500 QPS, 2 app servers can handle the traffic, so I run 3 in case one fails. One load balancer and one database server are enough for the traffic, but each would be a single point of failure. So I run 2 load balancers, and a primary database with a standby. The trade-off is paying for spare capacity.

When they clarify, the interviewer answers with what you approved in the requirements. Beginners can pick from the same questions:

- What traffic should we expect each day? *1 million new URLs and 100 million redirects.*
- Can a short URL be disabled or edited? *It can be disabled, but not edited.*
- Should the same long URL always return the same short URL? *No. Each request creates a new one.*
- Must short codes be hard to predict? *Nobody should be able to work out the next code from the last one. Short URLs are not secret.*
- Must a new short URL work immediately? *Yes.*
- Who can create short URLs? *Anyone.*
- What constraints must we work within? *One region, a small team, and widely used tools.*

## The follow-up questions

The learner leads. Then the interviewer asks up to 6 follow-up questions, about the first points in this list that they missed or left vague. Beginners can be asked about 13 points, and experienced learners about 17.

A point is **covered** when the answer says everything it needs, and **vague** when it says only some of it.

## The order

| | Point | Practise | Why it is here |
|---|---|---|---|
| 1 | **Redirect flow**<br>Must cover | Step 6: High-level design | Redirects are almost all of the traffic. If this flow is wrong, nothing else matters. |
| 2 | **Unique short codes**<br>Must cover | Step 7: Choices<br>Beginners: step 4, Data model | If two URLs share a code, users go to the wrong page, and nobody notices. |
| 3 | **Durability of saved URLs**<br>Must cover | Step 6: High-level design | People print and share short URLs, so a lost one can't be fixed later. |
| 4 | **Handling the reads**<br>Must cover | Step 8: Failures and growth | The system is read-heavy, so reads are likely to cause the first bottleneck. |
| 5 | **Availability of redirects**<br>Must cover | Step 2: Non-functional requirements | A failed redirect looks like a dead link, and the URL may already be printed or shared. |
| 6 | **Scope**<br>Should cover | Step 1: Functional requirements | It shows that you design what was asked, and nothing more. |
| 7 | **Estimates**<br>Should cover | Step 3: Numbers | Without rough numbers, you can't justify a server count, a cache or a shard. |
| 8 | **Data model**<br>Should cover | Step 4: Data model | The key decides how fast a redirect finds its URL. |
| 9 | **Choice of database**<br>Should cover | Step 7: Choices | It is hard to change later, and interviewers listen for the reason. |
| 10 | **Stopping a harmful URL** (experienced only)<br>Should cover | Step 7: Choices | A disabled URL can live on in a cache or a browser, and keep sending users to a harmful page. |
| 11 | **When and how to shard** (experienced only)<br>Should cover | Step 4: Data model | Storage only grows, and a poor shard key is hard to change. |
| 12 | **API**<br>Should cover | Step 5: API calls | It is the contract with your clients, and it shows that each requirement has an endpoint. |
| 13 | **Misuse**<br>If time allows | Step 10: Security and constraints | Anyone can create short URLs, so someone will misuse them. |
| 14 | **Monitoring**<br>If time allows | Step 9: Running it | Without it, your users find the problems first. |
| 15 | **One viral URL** (experienced only)<br>If time allows | Step 8: Failures and growth | One very popular URL can overload a single database server, even in a sharded design. |
| 16 | **Recovering from a mistake**<br>If time allows | Step 8: Failures and growth | Replication copies mistakes too, so a standby is not a backup. |
| 17 | **Adding click analytics** (experienced only)<br>If time allows | Step 4: Data model<br>Include click analytics in step 1 first. | It is a common follow-up, and it turns every read into a write. |

## Must cover

### 1. Redirect flow

**"Walk me through what happens when someone opens a short URL."**

A good answer says:
- The long URL is looked up by its short code.
- The user gets an HTTP redirect to the long URL.
- The lookup is fast, for example because the code is indexed or cached. (experienced only)

Also right:
- Any redirect status.
- With or without a cache.
- Redirects from a CDN, if they say how a request reaches the data when it isn't cached there.

Not enough:
- Naming the components without saying what each one does with the request.
- Fetching the page and sending it to the user through our servers.

- **Hint:** Follow one request from the browser to the data, and back.
- **Bigger hint:** The request carries only the short code. How do you find the long URL, and what do you send back?
- **Our answer:** The load balancer sends the request to an app server. The app server finds the record by its short code, which is the primary key, so the lookup is fast. It returns a 302 redirect with the long URL, and the browser goes to that page. If the code doesn't exist, or the URL is disabled, it returns 404.

### 2. Unique short codes

**"How does each URL get its own short code? No two URLs may share one, and nobody should be able to guess the next."**

A good answer says:
- Something that guarantees each code is unique, such as a unique constraint in the database.
- How the code is generated, with a method whose next code is hard to guess, such as random characters. (experienced only)
- What happens on a collision, or why their method can't have one. (experienced only)

Also right:
- Random codes, a hash or pre-generated codes, if they say what keeps each code unique.
- A counter, if they make its codes hard to guess, for example by encrypting each number.

Not enough:
- Saying that random codes never collide because there are so many.
- Saying that a shortened hash is always unique.
- A plain counter. It never repeats, but anyone can work out the next code from the last one.

- **Hint:** Two users create a short URL at the same moment. What stops both from getting the same code?
- **Bigger hint:** You could pick random characters for each code. Which component can then reject a code that is already used?
- **Our answer:** The app server generates 7 random base62 characters. The short code is the primary key, so the database rejects one that is already used, and the app server retries with a new code. The trade-off is a rare retry.

### 3. Durability of saved URLs

**"A saved URL must never be lost. When do you tell the user that their short URL is ready, and what if the database server fails just after that?"**

A good answer says:
- They confirm only after the URL is saved in durable storage.
- The URL survives the failure, because another server already has it.

Also right:
- Synchronous replication to a standby or a replica.
- A managed database that saves each write in several places before it confirms.

Not enough:
- Asynchronous replication alone. The newest URLs could be lost.
- Only backups. Anything saved after the last backup could be lost.
- Confirming when the URL is only in a cache or in memory.

- **Hint:** How many servers have the URL at the moment you confirm it?
- **Bigger hint:** Compare synchronous and asynchronous replication. Which one can lose the newest URLs?
- **Our answer:** I confirm after the primary and a standby both have it. This is synchronous replication, so if the primary fails, the standby still has the URL. The trade-off is slightly higher write latency, and with only one standby, creates pause while a failed one is replaced.

### 4. Handling the reads

**"Most of the traffic is redirects. Assume that one database server handles about 5,000 QPS. Is that enough for your peak, and what would you add if reads grew 10 times?"**

A good answer says:
- Whether one database server can handle their peak reads, with a rough number as the reason.
- A way to handle more reads, such as a cache or shards.
- What that costs, such as stale data or one more component to operate. (experienced only)

Also right:
- No cache today, if they say that one database can handle the load.
- A cache from the start, for lower latency or for growth.
- Read replicas, if they say what happens when a new URL hasn't reached a replica yet.
- A CDN, if they say how a disabled URL stops working.

Not enough:
- Adding a cache without saying why.
- Adding only app servers. They don't reduce the reads that reach the database.

- **Hint:** Suppose there are 100 million redirects a day. Divide by about 100,000 seconds, then allow for a peak of about 3 times that.
- **Bigger hint:** That is a little over 3,000 QPS at peak, so one server can handle it today. For growth, where could you keep the most popular URLs, so that fewer reads reach the database?
- **Our answer:** Peak is about 3,500 read QPS, and one database in our model handles about 5,000, so it copes today. At 10 times, that is about 35,000. A cache with a hit rate of 80% still leaves about 6,900 for the database, so I would add a cache first, then shard by short code. The trade-off is that cached data can be stale, and sharding is more to operate.

### 5. Availability of redirects

**"What availability target would you set for redirects, and what in your design helps you meet it?"**

A good answer says:
- A target with a number, such as 99.9%, or a clear limit on downtime.
- Redundancy with failover, so that one failed server doesn't stop redirects for long.
- What the target costs, or how much downtime it allows. (experienced only)

Also right:
- A higher target such as 99.99%, if they accept the extra cost.
- Managed services that fail over for you, if they say which component each one covers.

Not enough:
- Saying that it must always be available, with no target.
- Only backups. They protect the data, but a restore can take hours.

- **Hint:** Fail each component in turn. Do redirects still work?
- **Bigger hint:** How many minutes of downtime a month can you accept? If the server that holds your data fails, what takes over?
- **Our answer:** I would target 99.9%, which allows about 43 minutes of downtime a month. A failed redirect looks like a dead link, but 99.99% would cost much more. There is no single point of failure: the load balancers and app servers have spares, and the database fails over to a standby. The trade-off is paying for spare capacity.

## Should cover

### 6. Scope

**"What must users be able to do, and what did you leave out of scope?"**

A good answer says:
- Create a short URL, and redirect a short URL to its long URL.
- At least one feature that is out of scope, or a question that settles the scope.
- A way to disable a harmful URL, or a question about it. (experienced only)

Also right:
- Including extras such as custom aliases or click analytics, if they say so on purpose.

Not enough:
- A long list of features with nothing left out.

- **Hint:** Start with the two things that every user does.
- **Bigger hint:** One action makes the short URL and one uses it. Which other features could wait?
- **Our answer:** Users can create a short URL and open it, and we can disable a harmful one. Custom aliases, click analytics and editing are out of scope for now.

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

- **Hint:** Start with new URLs per day, then ask how often each one is opened.
- **Bigger hint:** Divide the daily total by about 100,000 seconds, then allow for the peak. For storage, multiply the number of URLs by the size of each.
- **Our answer:** I assume 1 million new URLs a day, 100 redirects for each, and a peak of 3 times the average. That is about 3,500 QPS at peak. At 500 bytes for each URL, doubled for indexes, storage is about 1,800 GB after 5 years. One database server is enough for now, but storage is close to the 2,000 GB we allow on it, so I would plan to shard.

### 8. Data model

**"What do you store for each URL, and what is the primary key?"**

A good answer says:
- The short code and the long URL.
- A primary key or index that finds the record by its short code.

Also right:
- An auto-increment ID as the primary key, if the short code has its own unique index.
- An ID that converts directly to and from the short code.

Not enough:
- The long URL as the only key. A redirect request doesn't include it.

- **Hint:** What does a redirect request carry?
- **Bigger hint:** It carries only the short code. Which key finds the record in one lookup?
- **Our answer:** I store the short code, the long URL, a status, the created timestamp and the creator, if known. The short code is the primary key, because every redirect looks up by it.

### 9. Choice of database

**"Which kind of database would you choose, and why?"**

A good answer says:
- A named kind of database, or a product.
- A reason that comes from this system, such as lookups by one key, durability or data size.
- What they give up, or when another kind would be better. (experienced only)

Also right:
- Relational and key-value databases both fit.
- A wide-column or document database, if the reason fits this system.

Not enough:
- Saying only that NoSQL scales better, or that they have used it before.
- An in-memory store as the only copy of the data.

- **Hint:** How is the data looked up, and how much of it is there?
- **Bigger hint:** Each redirect is one lookup by one key. Compare a relational database with a key-value store for that.
- **Our answer:** I would choose a relational database. A lookup by primary key is fast, a unique constraint prevents duplicate codes, and the data fits on one server. The trade-off is that I must build sharding myself. If the data outgrew one server, a key-value store would fit better.

### 10. Stopping a harmful URL (experienced only)

**"A short URL leads to a harmful page, so you disable it. How do you make sure that it stops working?"**

A good answer says:
- The change is saved in the database, and redirects respect it.
- What happens to old copies in a cache or in browsers.

Also right:
- A cache TTL of a few seconds, if they say that the URL may keep working until it expires.
- Deleting the record, if the code is never used again.

Not enough:
- A redirect that browsers cache for a long time. We can't remove that copy.

- **Hint:** Where else could a copy of this redirect be?
- **Bigger hint:** Think about the browser and any cache. Which redirect status and headers make the browser ask you again?
- **Our answer:** I mark the record as disabled in the database, and delete its cached copy if there is one. I return redirects as 302 with no-store, so browsers ask us every time. The trade-off is that every redirect reaches our servers.

### 11. When and how to shard (experienced only)

**"When would you need to shard the database, and which shard key would you use?"**

A good answer says:
- What triggers it: storage or traffic beyond what one server can handle.
- The short code as the shard key, or a hash of it.
- Why that key fits: a redirect carries the code, so it asks one shard.

Also right:
- A database that shards for you, if they still name the key.

Not enough:
- Sharding by date or by creator. A redirect doesn't carry either, so it would have to ask every shard.

- **Hint:** Which grows past one server first: storage, reads or writes?
- **Bigger hint:** A redirect should ask only one shard. What does the request carry that can pick it?
- **Our answer:** Storage reaches about 1,800 GB after 5 years, close to the 2,000 GB we allow on one server, so I would plan it before then. I would shard by short code, because each redirect carries it and asks only one shard. Random codes also spread evenly. The trade-off is more to operate, and a search by anything else, such as the creator, asks every shard.

### 12. API

**"Which endpoints does this service need? Give the method and the response for each."**

A good answer says:
- A POST that takes the long URL and returns the short one.
- A GET with the short code that returns a redirect.
- At least one error, such as 404 for a code that doesn't exist or is disabled. (experienced only)

Also right:
- PUT to create, if the client chooses the code.
- Any clear path names.
- An endpoint that disables a URL, for authorized callers only.

Not enough:
- A GET that creates a URL. Browsers may repeat it, and each time would create another.

- **Hint:** Write one endpoint for each action.
- **Bigger hint:** Which method creates something, and which one only reads?
- **Our answer:** POST /api/urls takes the long URL and returns 201 with the short URL, or 400 if the long URL isn't valid. GET /{code} returns a 302 redirect, or 404 if the code doesn't exist or the URL is disabled. POST /api/urls/{code}/disable disables a URL, and returns 403 if the caller isn't authorized.

## If time allows

### 13. Misuse

**"How could someone misuse this service, and what would you do about it?"**

A good answer says:
- One realistic misuse, such as hiding a harmful page or creating thousands of URLs.
- A protection that fits that misuse.
- What the protection costs, or what it misses. (experienced only)

Also right:
- Guessing codes to find private pages, or strangers disabling URLs.

Not enough:
- Adding more servers to handle the misuse.
- Telling users that their short URLs are secret.

- **Hint:** A short URL hides where it leads. Who could use that?
- **Bigger hint:** Think of a harmful page, and of one client that creates thousands of URLs a minute.
- **Our answer:** Someone could hide a harmful page behind a short URL. I would scan URLs on create and again later, accept abuse reports, and disable harmful ones. I would also rate-limit creates. Scans miss some pages, so reports still matter.

### 14. Monitoring

**"Your service is live. How would you find out that redirects are failing?"**

A good answer says:
- A metric that shows what users experience, such as redirect error rate or p95 latency.
- An alert that tells someone to act.

Also right:
- A test that opens a known short URL every minute.

Not enough:
- Waiting for users to complain.
- Only CPU use, or only a monthly average.

- **Hint:** What would users notice first?
- **Bigger hint:** Which metric counts failed redirects, and who should be told when it rises?
- **Our answer:** I would monitor redirect error rate and p95 latency, and page an engineer when the error rate passes our target. I would also monitor QPS and database utilisation, to see problems before users do.

### 15. One viral URL (experienced only)

**"One short URL goes viral, and its traffic alone could overload a database. What would help, and what wouldn't?"**

A good answer says:
- Copies of that URL closer to the user or the app server, such as a cache or a CDN.
- More shards don't help, because one URL lives on one shard.

Also right:
- Read replicas can share the reads, but each one is a full copy of the database.

Not enough:
- Only adding shards or app servers.

- **Hint:** All of this traffic asks for the same record.
- **Bigger hint:** Where could each app server keep that one record for a few seconds?
- **Our answer:** This is a hot key. I would keep it in a small cache in each app server, with a TTL of a few seconds, so most reads never reach the database. More shards wouldn't help, because one URL lives on one shard. The trade-off is that a change can take a few seconds to show.

### 16. Recovering from a mistake

**"An engineer deletes many URLs by mistake. How do you get them back?"**

A good answer says:
- Restore them from a backup.
- How they recover URLs saved after that backup, such as point-in-time recovery. (experienced only)

Also right:
- Soft deletes, where a record is only marked as deleted, if they say who can undo it.
- A delayed replica, which is kept behind on purpose, if they stop it before the delete reaches it.

Not enough:
- Failing over to a standby. Replication has normally copied the delete already.
- Asking users to create the URLs again.

- **Hint:** Which copies of the data would still have the deleted URLs?
- **Bigger hint:** Replication normally copies a delete almost at once. Which older copy of the data could you keep?
- **Our answer:** I would restore a backup from before the mistake to a separate server, and replay the change log up to just before the delete. Then I would copy the deleted URLs back. A normal standby can't help, because replication copies the delete too.

### 17. Adding click analytics (experienced only)

**"Now we also want click analytics. How would you add it without slowing down redirects, and what would grow?"**

A good answer says:
- Clicks are recorded asynchronously, outside the redirect path.
- Writes or storage grow, because there is one event for each redirect.

Also right:
- A queue, batches or access logs.
- Losing a few clicks, if they say that this is acceptable.

Not enough:
- Updating a counter in the main database during each redirect. Every redirect would wait for a write.

- **Hint:** Must the user wait until the click is saved?
- **Bigger hint:** Send the redirect first. Where could the click wait until it is saved in a batch?
- **Our answer:** The app server puts a click event on a queue and returns the redirect without waiting for it to be processed. A worker saves the events in batches, in a separate store. Click writes grow as fast as reads, and storage grows with every click. The trade-off is that counts are slightly behind.

## Attacks

The simulator still proves what breaks, and we ask only about attacks that break the design. The ones that break the most critical flow come first, then we follow the order below. If nothing breaks it, the last challenge is 50 times the traffic, as today. A design that can't handle an ordinary day faces that first, as today. Components not listed here come last. If the extra traffic alone does most of the damage, we don't also fail a component. We don't add traffic to a design that can't handle an ordinary day.

**Flows, most critical first**

1. **Redirects:** Almost all of the traffic. A failed redirect looks like a dead link.
2. **Creates:** Very little traffic, and a failed create can be retried.

| | Attack | We ask | Why it is here |
|---|---|---|---|
| 1 | One database fails | In your database, a server that takes writes just failed. What do users see, and why? | It holds the only data that can't be rebuilt, and every flow depends on it. |
| 2 | One load balancer fails | One copy of your load balancer just failed. What do users see, and why? | Every request passes through it, so a single one is easy to forget. |
| 3 | One app server fails | One copy of your app server just failed. What do users see, and why? | The others must take over its share of the traffic at peak. |
| 4 | 3 times peak traffic | Suppose traffic grows from about 3,500 QPS to 11,000 QPS at peak. Which component reaches its limit first, and why? | It is a modest step up, and it shows the first bottleneck. |
| 5 | 10 times peak traffic | Suppose traffic grows from about 3,500 QPS to 35,000 QPS at peak. Which component reaches its limit first, and why? | It tests whether the design can scale, not only add a few servers. |
| 6 | 10 times peak traffic and one cache fails | Suppose traffic grows from about 3,500 QPS to 35,000 QPS at peak, and one copy of your cache fails. What do users see, and why? | At today's traffic, one database can serve every read without a cache. After this much growth, a design may depend on its cache. |

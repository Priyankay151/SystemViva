# Notification service: what the interviewer asks

**Status: waiting for the owner.** Made by `python -m app.interview review`. Change `interview.json`, not this file.

## The opening

The learner goes from requirements to a sized design. Nothing is marked here. What they say counts later, so a point they cover isn't asked again. They can skip any of these.

**Clarify: "Design a service that other teams use to send push notifications, SMS and email. Before you draw anything: what must it do, and what would you ask me?"**

- **Hint:** Who calls this service, and what do they send? Then ask about anything that could change your design.
- **Bigger hint:** Ask how many notifications there are, how fast each kind must arrive, whether a duplicate is worse than a lost one, and what happens when an outside provider fails.
- **Our answer:** Teams can send an urgent notification to one user, such as a login code, or a campaign to millions. Users can change their preferences, and teams can check the status. I would ask how much traffic to expect, how fast each kind must be sent, whether a duplicate is worse than a lost notification, and what happens when a provider is down. Notifications inside the app can wait.

**Estimate: "Roughly how many notifications should we plan for at peak? Say what you assume."**

- **Hint:** Estimate the steady traffic and a campaign separately, and then add them.
- **Bigger hint:** For the steady traffic, divide the daily total by about 100,000 seconds, and allow for the peak. For a campaign, divide its users by the seconds it may take.
- **Our answer:** I assume 30 million urgent notifications a day, and a peak of 3 times the average. That is about 1,000 a second. A campaign to 5 million users in 10 minutes adds about 8,300 a second, so the total is about 9,400. The campaign is most of the peak, so it must not slow down the urgent ones. At about 1 KB each, 30 days of notifications need about 1,000 GB.

**Design: "Now walk me through your design, from the team that calls you to the providers that deliver. Start simple. We'll decide how many of each next."**

- **Hint:** Which component receives the request first, where is the notification saved, and what calls each provider?
- **Bigger hint:** Follow one login code, and then one campaign. Do they share any component where one has to wait for the other? Name what each component is for, such as "SMS provider".
- **Our answer:** A request goes to a load balancer, then to an app server, which saves the notification in a database. Then it puts the notification in a queue. Each channel has an urgent queue with its own workers, and campaigns have a separate queue and workers. Workers look up the user's contact details and preferences in the database, call the push, SMS or email provider, and save the result.

**How many: "How many of each do you need, and why? Use your own estimate, or about 9,400 notifications a second. One app server handles about 2,000 QPS, a load balancer, cache or queue 50,000, a database server 5,000, and a worker 500 jobs a second."**

- **Hint:** For each component, divide the peak work that reaches it by what one can handle, and round up. Then ask what happens when one fails. Each notification needs about 2 database writes and 1 read.
- **Bigger hint:** One request starts a whole campaign, but it becomes 8,300 notifications a second. Which component does the work of sending each of them? Each notification also needs 3 database queries.
- **Our answer:** The app servers get about 1,000 QPS, because a campaign is one request. One could handle it, so I run 2 in case one fails. The campaign needs about 8,300 jobs a second, so 17 workers, plus one spare. Urgent push needs 2 workers, plus one spare, and SMS and email need 2 each. The database gets about 28,000 QPS, so I use 6 shards, with 2 copies of each. I run 2 load balancers and 2 servers for each queue, so none is a single point of failure. The trade-off is paying for campaign workers that are idle most of the day.

When they clarify, the interviewer answers with what you approved in the requirements. Beginners can pick from the same questions:

- What traffic should we expect each day? *30 million urgent notifications, and one campaign to 5 million users.*
- Which channels do we support? *Push, SMS and email. Campaigns use only push.*
- How fast must a notification be sent? *Urgent ones within 5 seconds. A campaign within 10 minutes.*
- Is a duplicate worse, or a lost notification? *A lost one is worse, but duplicates must be rare.*
- What happens when a provider is down? *Notifications wait, and we retry. A login code that is older than 5 minutes is not sent.*
- Do other teams send us the phone number or email address? *No, only a user ID. We keep the contact details.*
- Can users opt out? *Yes, for each type of notification and each channel. Login codes are always sent.*
- How long do we keep the status? *30 days.*
- What constraints must we work within? *One region, a small team, and widely used tools.*

## The follow-up questions

The learner leads. Then the interviewer asks up to 6 follow-up questions, about the first points in this list that they missed or left vague. Beginners can be asked about 16 points, and experienced learners about 19.

A point is **covered** when the answer says everything it needs, and **vague** when it says only some of it.

## The order

| | Point | Practise | Why it is here |
|---|---|---|---|
| 1 | **Sending one login code**<br>Must cover | Step 6: High-level design | Every notification takes this path. If it is wrong, nothing else matters. |
| 2 | **Urgent notifications during a campaign**<br>Must cover | Step 7: Choices | This is the main decision in this problem. A campaign is eight times larger than the urgent traffic. |
| 3 | **A provider that fails**<br>Must cover | Step 8: Failures and growth | Outside providers do fail, and you can't fix them. |
| 4 | **Never losing a notification**<br>Must cover | Step 6: High-level design | The team that sent it believes that it will arrive. |
| 5 | **Repeated requests**<br>Must cover | Step 5: API calls | Retries are normal here, so duplicates are too, unless you plan for them. |
| 6 | **Starting a campaign**<br>Must cover | Step 6: High-level design | One request becomes millions of notifications, and that work has to happen somewhere. |
| 7 | **Scope**<br>Should cover | Step 1: Functional requirements | It shows that you design what was asked, and nothing more. |
| 8 | **Availability**<br>Should cover | Step 2: Non-functional requirements | When this service is down, other teams' products stop working too. |
| 9 | **Estimates**<br>Should cover | Step 3: Numbers | Without rough numbers, you can't say how much must be done at once. |
| 10 | **Users who opted out**<br>Should cover | Step 6: High-level design | Sending to someone who said no annoys users, and it may break the law. |
| 11 | **API**<br>Should cover | Step 5: API calls | It is the contract with every team that calls you. |
| 12 | **Data model**<br>Should cover | Step 4: Data model | The status of each notification has to be found quickly, and it changes. |
| 13 | **Choice of database**<br>Should cover | Step 7: Choices | Interviewers listen for a reason that fits this traffic. |
| 14 | **A provider's rate limit**<br>Should cover | Step 8: Failures and growth | Providers limit how fast you can send, so more servers don't always help. |
| 15 | **Spreading the writes** (experienced only)<br>Should cover | Step 4: Data model | Peak writes pass what one database server can take. |
| 16 | **Monitoring**<br>If time allows | Step 9: Running it | Notifications can arrive late without any errors, so users notice first. |
| 17 | **Misuse**<br>If time allows | Step 10: Security and constraints | One careless or hostile caller can reach millions of people. |
| 18 | **A second provider** (experienced only)<br>If time allows | Step 7: Choices | It sounds like an easy fix, but it has its own problems. |
| 19 | **Notifications that are too old** (experienced only)<br>If time allows | Step 8: Failures and growth | After an outage, sending everything that waited can do more harm than good. |

## Must cover

### 1. Sending one login code

**"A team asks you to send a login code to one user. Walk me through what happens, from their request until it leaves your system."**

A good answer says:
- The system looks up the user's phone number, email address or device.
- An outside provider, such as an SMS provider, delivers the notification.

Also right:
- The caller sends the phone number or email address itself, if they say so.
- Calling the provider during the request, if a slow or failed call is still saved and tried again.

Not enough:
- Naming the components without saying what each one does with the notification.
- Sending SMS or push straight to the phone, with no provider.

- **Hint:** Follow one login code. What do you need to know before you can send it, and who delivers it to the phone?
- **Bigger hint:** The request holds only a user ID and the text. Where does the phone number come from, and which company can send an SMS?
- **Our answer:** The load balancer sends the request to an app server. It saves the notification, puts it in a queue, and answers the caller at once. A worker takes it from the queue, looks up the user's phone number and preferences, and calls the SMS provider. Then it saves the result. The trade-off is that the caller learns later whether it was sent.

### 2. Urgent notifications during a campaign

**"A campaign to 5 million users starts. One second later, a team asks you to send a login code. How do you make sure that it still arrives within seconds?"**

A good answer says:
- Urgent notifications don't wait behind a campaign, because they are kept apart or go first.
- Separate queues, a priority, reserved workers or a slowed campaign keep urgent notifications moving.
- Putting urgent notifications first has a cost, such as extra workers, or a campaign that takes longer. (experienced only)

Also right:
- A limit on how fast a campaign is sent, if they say that it leaves room for urgent notifications.

Not enough:
- Only adding more servers or workers. The code still waits behind millions of others.
- Saying that a queue makes it fast, without saying what is in front of the code.

- **Hint:** What is the login code waiting for?
- **Bigger hint:** Suppose everything is handled in the order it arrives. How many notifications are in front of the login code, and how long do they take?
- **Our answer:** I would use separate queues, one for urgent notifications and one for campaigns, each with its own workers. In one queue, the code would wait behind up to 5 million others, which take about 10 minutes. The trade-off is more to run, and the campaign workers are idle most of the day.

### 3. A provider that fails

**"Your SMS provider stops answering for 30 minutes. What happens to the SMS, and what happens to push and email?"**

A good answer says:
- SMS that can't be sent are kept, and tried again later.
- Push and email still work, because they don't depend on the SMS provider.
- Retries are spaced out or limited, for example with exponential backoff. (experienced only)

Also right:
- Switching to a second SMS provider.
- Not sending a login code that has expired, if its status says so.

Not enough:
- Retrying at once, again and again.
- Only showing an error to the user.

- **Hint:** Where is each SMS during those 30 minutes? What else uses the same components?
- **Bigger hint:** A call to a provider that is down may wait for seconds before it fails. Who else needs the component that is waiting?
- **Our answer:** The SMS stay in their own queue, and workers retry with exponential backoff, so the provider isn't overloaded when it returns. Each channel has its own queue and workers, so push and email are not affected. A login code older than 5 minutes is not sent, and its status says so. The trade-off is that most SMS in this time arrive late.

### 4. Never losing a notification

**"When do you tell the calling team that you accepted their notification? What if one of your servers fails just after that?"**

A good answer says:
- The service accepts a notification only after saving it in durable storage or a durable queue.
- If a server fails, another server can finish sending the saved notification.

Also right:
- Waiting until the provider has accepted it, if they say that this is slower for the caller.
- Synchronous replication, or a queue that keeps each item on several servers.

Not enough:
- Answering when it is only in the memory of one server.
- Saying that the caller should send it again, when the caller was told that it was accepted.

- **Hint:** Where is the notification at the moment you say yes?
- **Bigger hint:** Suppose the server that answered never comes back. Which other component still has the notification, and who continues the work?
- **Our answer:** I answer with 202 Accepted only after the database has saved it on two servers, with synchronous replication. If an app server fails before it puts the notification in the queue, a job finds it in a small index of unfinished notifications, and queues it. If a worker fails, the queue gives its work to another worker. The trade-off is slightly higher write latency.

### 5. Repeated requests

**"A team sends you a request, but their connection breaks before they get your answer. They send it again. How do you avoid notifying the user twice?"**

A good answer says:
- Each request carries a key or an ID, so that a repeated request can be recognised.
- The service saves each key, so that it doesn't send the same notification again.
- A rare duplicate is still possible, for example when a worker fails just after it called the provider. (experienced only)

Also right:
- A unique constraint on the key in the database.
- An ID that the calling team chooses.

Not enough:
- Comparing only the text and the user. Two real login codes can look the same.
- Telling teams not to retry. They can't know if the first request worked.

- **Hint:** What is the same in both requests, and what could be?
- **Bigger hint:** The caller knows that it is the same notification. How could they tell you, and where would you check it?
- **Our answer:** The caller sends an idempotency key with each notification, and repeats the same key on a retry. I build the notification ID from the team and its key, and save it only if that ID doesn't exist yet. The second request finds the first one, and returns its ID. A rare duplicate is still possible, if a worker fails after the provider accepted it but before we save the result. I accept that, because a lost login code is worse.

### 6. Starting a campaign

**"A team starts a campaign to 5 million users with one request. What happens next in your system?"**

A good answer says:
- The request that starts a campaign is answered quickly, and the sending continues in the background.
- The list of users is split into smaller parts, such as batches.
- If a component fails halfway, the campaign continues without starting again from the first user. (experienced only)

Also right:
- The caller uploads a file with the list of users, or sends the ID of a list.

Not enough:
- Sending to all users inside one request.
- Making the other team send one request for each user, with no reason.

- **Hint:** How long would this request take if you did all the work before answering?
- **Bigger hint:** Think of 5 million lookups and sends. Who does them after the caller has gone, and how do they know where to continue?
- **Our answer:** I save the campaign and answer at once. A worker reads the list of users in batches of 1,000 and adds each batch to the campaign queue. It saves which batch it finished, so after a failure another worker continues from there. Other workers send the notifications. The trade-off is that some users get it up to 10 minutes after others.

## Should cover

### 7. Scope

**"What must this service do, and what did you leave out of scope?"**

A good answer says:
- The service sends a notification to one user.
- The service sends a campaign to many users.
- At least one feature that is out of scope, or a question that settles the scope.

Also right:
- Including extras such as an in-app list, if they say so on purpose.

Not enough:
- A long list of features with nothing left out.

- **Hint:** Who calls this service, and for what?
- **Bigger hint:** One team sends a login code, and another announces a sale. What do users want to control? Which other features could wait?
- **Our answer:** Other teams can send an urgent notification to one user, or a campaign to many, by push, SMS or email. Users can change their preferences, and teams can check the status. Writing the text, choosing who gets a campaign, and notifications inside the app are out of scope for now.

### 8. Availability

**"Your service is down for ten minutes. Who notices, and what availability target would you set?"**

A good answer says:
- Other teams' products are affected, for example users who can't sign in without a login code.
- An availability target with a number, such as 99.9%.
- The service can accept notifications even when an outside provider is down. (experienced only)

Also right:
- A lower target for campaigns than for urgent notifications.
- Any reasonable number, if they say what it allows.

Not enough:
- Saying that it must always be available, with no target.

- **Hint:** Which products use this service at the moment when they need it?
- **Bigger hint:** Accepting a notification and sending it are two different things. Which one must work all the time, and which one can wait?
- **Our answer:** Users notice first, because they can't sign in without a login code. I would accept requests 99.9% of the time, which allows about 43 minutes of downtime a month. That target covers accepting, not sending, because I can't control a provider. So accepting must not wait for the provider. The trade-off is that the caller needs a second request to learn the result.

### 9. Estimates

**"Roughly how many notifications do you send at peak, and what does that number tell you?"**

A good answer says:
- A rough number of notifications per second, based on an assumption they state.
- What at least one number decides in the design.
- A campaign is counted over the time it may take, and not only the daily total.
- A rough total for storage, or how much waits during an outage. (experienced only)

Also right:
- Any reasonable assumptions. We check the method, not the exact number.

Not enough:
- Numbers that lead to no decision.
- Spreading a campaign over the whole day, if it must finish in minutes.

- **Hint:** Estimate the steady traffic and a campaign separately, and then add them.
- **Bigger hint:** For the steady traffic, divide the daily total by about 100,000 seconds, and allow for the peak. For a campaign, divide its users by the seconds it may take.
- **Our answer:** I assume 30 million urgent notifications a day, and a peak of 3 times the average. That is about 1,000 a second. A campaign to 5 million users in 10 minutes adds about 8,300 a second, so the total is about 9,400. The campaign is most of the peak, so it must not slow down the urgent ones. At about 1 KB each, 30 days of notifications need about 1,000 GB.

### 10. Users who opted out

**"A user turns off promotions while a campaign is being sent. How do you make sure that their choice is respected?"**

A good answer says:
- Preferences are saved for each user.
- Preferences are checked close to the moment of sending.
- Some notifications, such as login codes, are sent anyway. (experienced only)

Also right:
- Caching preferences, if a change also updates the cached copy.

Not enough:
- Checking only when the campaign starts.
- Letting each calling team keep its own list.

- **Hint:** When do you look at the user's preferences?
- **Bigger hint:** A campaign takes 10 minutes. What if you check at the start, and the user opts out in the middle?
- **Our answer:** I keep preferences for each user, by type and channel. The worker reads them just before it calls the provider, together with the contact details, so this is one lookup. Login codes skip the check. One that was already sent can't be taken back. The trade-off is that a campaign needs this lookup for every user, so about 9,400 read QPS at peak.

### 11. API

**"Which endpoints does this service need? Give the method and the response for each."**

A good answer says:
- A POST that sends a notification, and returns its ID or that it was accepted.
- A GET that returns the status of a notification.
- The endpoint that sends answers that the notification was accepted, such as 202 Accepted, and not that it was delivered. (experienced only)

Also right:
- A separate endpoint for campaigns, or one endpoint with a list of users.
- Any clear path names.
- Endpoints for preferences.

Not enough:
- A GET that sends a notification. Browsers and proxies may repeat it.

- **Hint:** Write one endpoint for each action.
- **Bigger hint:** What does a caller need back, so that they can ask later what happened?
- **Our answer:** POST /api/notifications takes the user ID, type, channel, text and an idempotency key. It returns 202 with an ID. POST /api/campaigns does the same for a list of users. GET /api/notifications/123 returns the status: waiting, sent, failed or expired, with the reason. PUT /api/users/42/preferences changes what user 42 receives.

### 12. Data model

**"What do you store for each notification, and for each user? How do you look them up?"**

A good answer says:
- A notification has an ID, the user, the channel, and a status.
- A user has contact details and preferences.
- A key or index for each lookup, such as by notification ID and by user ID. (experienced only)

Also right:
- Separate tables or one record for contact details and preferences.
- The number of tries and the reason for a failure.

Not enough:
- Only a log file, with no way to find one notification.

- **Hint:** A team asks: what happened to this notification? Which fields answer that?
- **Bigger hint:** You need two lookups: one notification by its ID, and one user's contact details and preferences. Which key helps with each?
- **Our answer:** I store notifications with an ID, user ID, type, channel, text, status, reason, number of tries and timestamps. I look them up by ID, and delete them after 30 days. I store users by user ID, with phone number, email address, device tokens and preferences in one record, so that a worker needs one read.

### 13. Choice of database

**"Which kind of database would you choose for notifications, and why?"**

A good answer says:
- A named kind of database, or a product.
- A reason that comes from this system, such as many writes, lookups by ID, or deleting old records.
- What they give up, or when another kind would be better. (experienced only)

Also right:
- Relational, key-value, wide-column and document databases can all fit, if the reason does.

Not enough:
- Saying only that NoSQL scales better, or that they have used it before.
- An in-memory store as the only copy.

- **Hint:** How do you look things up, and what happens to old records?
- **Bigger hint:** Nearly all lookups use one ID, the system writes more than it reads, and records are deleted after 30 days. Which kinds of database fit that?
- **Our answer:** I would choose a key-value or wide-column database. Nearly all lookups use one ID, writes are about 19,000 QPS, and it spreads them over shards for me. Many of them can also delete old records automatically. The trade-off is that questions such as "how many failed today?" need a separate report. A sharded relational database would also work, with more to operate.

### 14. A provider's rate limit

**"Your push provider accepts about 10,000 notifications a second from you, and rejects the rest. A campaign could go faster than that. What do you do?"**

A good answer says:
- Sending is limited or slowed down, to stay under the provider's limit.
- Rejected notifications are kept and sent later, not lost.
- Urgent notifications still get their share of the limit. (experienced only)

Also right:
- Asking the provider for a higher limit.
- Slowing down when the provider returns status 429.

Not enough:
- Only adding more servers or workers. The provider rejects even more.
- Ignoring the rejected ones.

- **Hint:** What happens to a notification that the provider rejects?
- **Bigger hint:** If you add more senders, does the provider accept more? What else could you change?
- **Our answer:** I limit how fast the campaign is sent, so that urgent push always has room under the provider's limit. If the provider still returns status 429, the worker keeps the notification and retries with backoff. I would also ask for a higher limit before a large campaign. The trade-off is that the campaign takes longer.

### 15. Spreading the writes (experienced only)

**"Peak database writes are about 19,000 QPS, and one server handles about 5,000. What would you do, and what does it make harder?"**

A good answer says:
- A method to handle more database writes, such as sharding, or grouping several writes into one.
- The details of that method, such as the shard key, or which writes are grouped.
- Sharding or grouping writes has a cost, such as searching across shards, or losing a group of writes in a failure.

Also right:
- A database that shards for you, if they name the key.
- Writing less, for example one write for each notification.

Not enough:
- Only adding read replicas. Every replica must store every write.
- Sharding only by date. All new writes go to one shard.

- **Hint:** Do more copies of the database help with writes?
- **Bigger hint:** You could spread the writes over several servers, or make fewer of them. How would each one work here?
- **Our answer:** I would shard by notification ID, which spreads the writes evenly. The ID is built from the team and its idempotency key, so a repeated request goes to the same shard. Together with the reads, the peak is about 28,000 QPS, so I need 6 shards. The workers can also save campaign results in groups, which needs fewer writes. The trade-off is that finding all notifications of one user must ask every shard, unless I keep a second index.

## If time allows

### 16. Monitoring

**"Your service is live. How would you find out that login codes arrive late, or not at all?"**

A good answer says:
- A metric that shows what users experience, such as the time from the request to the provider, or the share that fails.
- An alert that tells someone to act.
- Delivery metrics are separate for each channel, provider or kind of notification. (experienced only)

Also right:
- A test account that gets a login code every minute.
- The age of the oldest notification that is waiting.

Not enough:
- Waiting for users to complain.
- Only CPU use, or only a daily average.

- **Hint:** What would users notice first?
- **Bigger hint:** A campaign can hide a problem with login codes, because it has far more notifications. Which metric would still show it?
- **Our answer:** I would monitor p95 latency from the request to the provider, the error rate of each provider, and the age of the oldest waiting notification. I keep these separate for urgent ones and campaigns. I would page an engineer when urgent notifications take longer than 5 seconds.

### 17. Misuse

**"How could someone misuse this service, and what would you do about it?"**

A good answer says:
- One realistic misuse of the service, such as sending spam, requesting login codes again and again, or sending as another team.
- A protection against that misuse, such as a rate limit, or checking which team is calling.
- Protection against misuse has a cost or a gap, such as blocking some real users. (experienced only)

Also right:
- A mistake by a team counts too, such as starting the same campaign twice.
- Keeping login codes out of logs.

Not enough:
- Adding more servers to handle the misuse.

- **Hint:** What could happen if anyone inside the company could call this service?
- **Bigger hint:** Think of a script that asks for a login code for the same phone number a thousand times. Each SMS costs money. How would you stop it?
- **Our answer:** Someone could request login codes for one phone number again and again, which annoys the user and costs money for each SMS. I would rate-limit login codes for each phone number. We left general limits out of scope, but this one protects users. Each team signs in with its own key, and may send only its own types. Large campaigns need a second person to approve them. The trade-off is that a strict limit can block a real user who needs another code.

### 18. A second provider (experienced only)

**"Would you add a second SMS provider in case the first one fails? What could go wrong when you switch?"**

A good answer says:
- A decision for or against a second provider, with a reason such as the cost, or how urgent login codes are.
- Switching to a second provider has a risk, such as sending the same SMS twice, or too much traffic for the second one.

Also right:
- Using both providers all the time, so that the second one is known to work.
- Deciding against it, if they accept late SMS.

Not enough:
- Saying that a second provider removes every failure.

- **Hint:** When a call to the first provider times out, do you know whether the SMS was sent?
- **Bigger hint:** A timeout can mean that it failed, or that only the answer was lost. What happens if you now send it with the other provider?
- **Our answer:** Yes, for login codes, because users can't sign in without them. I would switch after many calls fail, and not after one. A timeout doesn't tell me if the SMS was sent, so a user may get the same code twice, which I accept. I send a small share through the second provider every day, so I know that it works. The trade-off is two contracts and more code.

### 19. Notifications that are too old (experienced only)

**"Your push provider fails just as a campaign starts, and it is back after 30 minutes. About 6.4 million notifications are waiting. Do you send them all, and in which order?"**

A good answer says:
- Expired notifications, such as old login codes, are not sent.
- Waiting notifications are sent in a sensible way, such as urgent ones first, or slowly enough for the provider.
- A notification that is not sent gets a status that says why.

Also right:
- An expiry time that the calling team sets for each notification.

Not enough:
- Sending everything at once, as fast as possible.
- Deleting everything that waited.

- **Hint:** Which of them does the user still want?
- **Bigger hint:** A login code is useful for about 5 minutes, an order update for hours, and a sale until it ends. How would your system know, just before it sends?
- **Our answer:** No. Each notification has an expiry time, so a worker skips an expired login code and saves that status. Urgent notifications go first, and then the campaign, if the sale is still on. I send them below the provider's rate limit, because a retry storm could make it fail again. The trade-off is that the campaign finishes later.

## Attacks

The simulator still proves what breaks, and we ask only about attacks that break the design. The ones that break the most critical flow come first, then we follow the order below. If nothing breaks it, the last challenge is 50 times the traffic, as today. A design that can't handle an ordinary day faces that first, as today. Components not listed here come last. If the extra traffic alone does most of the damage, we don't also fail a component. We don't add traffic to a design that can't handle an ordinary day.

**Flows, most critical first**

1. **Urgent notifications:** A user is waiting, often to sign in. If this fails, other teams' products fail too.
2. **Campaigns:** Most of the traffic, but it can arrive a few minutes late.

| | Attack | We ask | Why it is here |
|---|---|---|---|
| 1 | One provider fails | Your provider just stopped answering, and you can't fix it. What happens to the notifications, and why? | Providers fail, and only the design decides who is affected. |
| 2 | One database fails | In your database, a server that takes writes just failed. What do users see, and why? | It holds the notifications that we accepted. |
| 3 | One queue fails | One copy of your queue just failed. What do users see, and why? | It holds what was accepted but not sent yet. |
| 4 | One worker fails | One copy of your worker just failed. What do users see, and why? | The service still accepts notifications, but nobody sends them, and no caller sees an error. |
| 5 | One load balancer fails | One copy of your load balancer just failed. What do users see, and why? | Every request passes through it, so a single one is easy to forget. |
| 6 | One app server fails | One copy of your app server just failed. What do users see, and why? | The others must take over its share of the traffic at peak. |
| 7 | 2 times peak traffic | Suppose traffic grows from about 9,400 to 19,000 notifications a second at peak. Which component reaches its limit first, and why? | It shows the first bottleneck. That can be a provider's rate limit, which more servers don't fix. |

# Notification service: requirements and numbers

**Status: approved.** Made by `python -m app.packs review`. Change `pack.json`, not this file.

Design a service that other teams use to send push notifications, SMS and email to users, through outside providers.

## 1. Functional requirements
**What users can do**

- **Send an urgent notification to one user.** For example a login code or an order update. Interviewers often call these transactional notifications.
- **Send a campaign to many users.** For example a sale that starts today. One request reaches millions of users. These are also called promotional notifications.
- **Change notification preferences.** A user decides which types of notification they get, and on which channel.
- **Check the status of a notification.** The sending team needs to know if it was sent, and why it wasn't.

**Left out on purpose**

- **Notifications inside the app.** A good follow-up. They need a list for each user and often a live connection.
- **Writing and designing the notifications.** Teams send us the final text or a template name.
- **Choosing who gets a campaign.** A marketing tool gives us the list of users.
- **Collecting contact details.** The sign-up page and the apps send us each phone number, email address and device.
- **A limit on how many notifications each team or user gets.** A good follow-up. It stops one team from using all the capacity or annoying users.
- **Multi-region deployment.** Nothing in the requirements needs it.

**Questions a learner should ask first**

| Question | Our answer | If the answer were different |
|---|---|---|
| What traffic should we expect each day? | 30 million urgent notifications, and one campaign to 5 million users. | With a few thousand a day, one server could do everything. |
| Which channels do we support? | Push, SMS and email. Campaigns use only push. | With only one channel, one provider's failure couldn't affect another channel. |
| How fast must a notification be sent? | Urgent ones within 5 seconds. A campaign within 10 minutes. | If everything could wait an hour, urgent notifications wouldn't need to go first. |
| Is a duplicate worse, or a lost notification? | A lost one is worse, but duplicates must be rare. | If a duplicate were never allowed, we couldn't retry when we don't know whether the first try worked. |
| What happens when a provider is down? | Notifications wait, and we retry. A login code that is older than 5 minutes is not sent. | With a second provider for each channel, we could switch to it, but both might then send the same notification. |
| Do other teams send us the phone number or email address? | No, only a user ID. We keep the contact details. | If each request carried them, every team would have to keep them up to date. |
| Can users opt out? | Yes, for each type of notification and each channel. Login codes are always sent. | Without preferences, we would only need the contact details before we send. |
| How long do we keep the status? | 30 days. | Keeping it for years would make storage a reason to shard. |
| What constraints must we work within? | One region, a small team, and widely used tools. | A fixed budget, or a law about where data is stored, can rule out a design. |

## 2. Non-functional requirements
| Goal | Our target | Why | What it decides |
|---|---|---|---|
| **Scalability** | Campaigns to 5 million users today, with a plan for more. | Campaigns grow with the number of users. | Whether we can add capacity without changing the design. |
| **Performance** | 9,400 notifications per second at peak, when a campaign runs on top of urgent traffic. | This is the throughput the system must handle. | How many servers we need, and whether one database can record every notification. |
| **Latency** | Urgent notifications reach the provider within 5 seconds at p95. A campaign finishes within 10 minutes. Both targets are assumptions. | A login code is useless if it is late. A campaign can wait. | How we keep urgent notifications ahead of a campaign. |
| **Availability** | The service accepts requests 99.9% of the time. This target is an assumption. | Other teams call us in the middle of their own work, such as a login. | Whether we call the provider during the request, or afterwards. |
| **Reliability** | If a provider fails, its notifications wait and are retried. The other channels are not affected. | Outside providers do fail, and we can't fix them. | How we isolate one provider's failure from the other channels. |
| **Durability** | Once we accept a notification, we never lose it silently. We send it, or we record why we didn't. | The team that sent it relies on us. An expired login code is not sent, but its status says so. | Whether we save a notification before we confirm it. |
| **Consistency** | At-least-once delivery to the provider, for every notification that is still valid. A repeated request doesn't notify the user again, but a failure can still cause a rare duplicate. When a user opts out, it applies to everything we send afterwards, except login codes. | A duplicate is annoying, but a missing login code is worse. | How we recognise a repeated request, and when we check the preferences. |

## 3. Numbers
**Assumptions.** These are chosen for learning. They are not facts about a real company.

| What | Value | Why |
|---|---|---|
| Urgent notifications per day | 30 million notifications | About three for each daily user, if 10 million people use our apps each day. |
| Peak-to-average ratio | 3 times | Traffic is not even through the day. Three is a common starting guess. |
| Users in one campaign | 5 million users | Half of the daily users. We count one device for each user. |
| Time to send a campaign | 10 minutes | Fast enough for a sale that starts today. |
| Urgent notifications sent by SMS | 0.05 of urgent notifications | SMS costs more than push, so we use it mostly for login codes. |
| Urgent notifications sent by email | 0.2 of urgent notifications | For example receipts. The rest are push. |
| Time for one provider call | 200 ms | The provider is another company's service, reached over the internet. |
| Database reads per notification | 1 reads | The user's contact details and preferences, in one record. |
| Database writes per notification | 2 writes | One when we accept it, and one with the result. |
| What one database server handles | 5,000 QPS | A rough figure for teaching. Real limits depend on the machine and the work. |
| What one database server stores | 2,000 GB | Also a rough figure. Larger servers exist, but backups and restores get slow. |
| Provider outage to survive | 30 minutes | Long enough for most short outages. |
| Days to keep the status | 30 days | Teams look into problems within a few weeks. |
| Storage per notification | 1,000 bytes | The IDs, text, channel, status, timestamps and indexes. |

**Calculations**

| What | Working | Result | What it tells us |
|---|---|---|---|
| Average urgent notifications per second | urgent notifications per day ÷ 86,400 = 30 million ÷ 86,400 | **347.2 per second** | There are 86,400 seconds in a day, and the estimates below build on this one. |
| Peak urgent notifications per second | average urgent notifications per second × peak-to-average ratio = 347.2 × 3 | **1,042 per second** | This traffic is always there, and a campaign must not slow it down. |
| Campaign notifications per second | users in one campaign ÷ (time to send a campaign × 60) = 5 million ÷ (10 × 60) | **8,333 per second** | Far more than the urgent traffic. If we handle them in the order they arrive, a login code waits behind a campaign. |
| All notifications per second at peak | peak urgent notifications per second + campaign notifications per second = 1,042 + 8,333 | **9,375 per second** | Capacity is sized for this, and most of it is idle between campaigns. |
| Concurrent provider calls | all notifications per second at peak × time for one provider call ÷ 1,000 = 9,375 × 200 ÷ 1,000 | **1,875 calls** | Each call mostly waits for the provider, so one server should handle many calls concurrently. |
| Peak push notifications per minute | (peak urgent notifications per second × (1 - urgent notifications sent by SMS - urgent notifications sent by email) + campaign notifications per second) × 60 = (1,042 × (1 - 0.05 - 0.2) + 8,333) × 60 | **546,875 per minute** | Providers have rate limits. This is close to a common one (see below), so we must control how fast we send. |
| Peak SMS per second | peak urgent notifications per second × urgent notifications sent by SMS = 1,042 × 0.05 | **52.08 per second** | Small for us, but above a common default limit for SMS (see below). Ask for a higher limit, and stay within it. |
| Peak database reads | all notifications per second at peak × database reads per notification = 9,375 × 1 | **9,375 QPS** | More than one database server handles. A campaign reads each user only once, so remembering earlier answers helps little. |
| Peak database writes | all notifications per second at peak × database writes per notification = 9,375 × 2 | **18,750 QPS** | Also more than one server handles, and we can't skip them. Plan to shard, or to group several writes into one. |
| Notifications waiting after a push outage | users in one campaign + peak urgent notifications per second × (1 - urgent notifications sent by SMS - urgent notifications sent by email) × provider outage to survive × 60 = 5 million + 1,042 × (1 - 0.05 - 0.2) × 30 × 60 | **6.406 million notifications** | The worst case is an outage at the start of a campaign. They must be kept safely, and sent slowly afterwards, or a retry storm overloads the provider again. |
| Storage for notifications | (urgent notifications per day + users in one campaign) × days to keep the status × storage per notification ÷ 1 billion = (30 million + 5 million) × 30 × 1,000 ÷ 1 billion | **1,050 GB** | This assumes one campaign a day, and that we delete old records. It fits on one server, so storage is not a reason to shard. |

**Compared with the real world**

- Duolingo sent 4 million push notifications during a Super Bowl advertisement in 2024. 95% went out within 3.9 seconds, and 99% within 5.7 seconds. Our campaign has 10 minutes, so it needs far fewer servers. ([InfoQ: Duolingo's 4 million push notifications in 6 seconds](https://www.infoq.com/news/2024/04/qcon-london-duolingo-super-bowl/), April 2024)
- Firebase, which delivers push notifications, allows 600,000 a minute for each project by default. Above that, it returns status 429. Our peak is just below this limit. ([Firebase: FCM throttling and quotas](https://firebase.google.com/docs/cloud-messaging/throttling-and-quotas))
- Amazon SNS lists a default delivery rate of 20 SMS a second. Our peak of about 52 is more than twice that, so we would have to ask for more. ([AWS: Amazon SNS endpoints and quotas](https://docs.aws.amazon.com/general/latest/gr/sns.html))
- AWS warns that, on rare occasions, one of its widely used services can hand over the same item twice, and it advises idempotent applications. So expect a rare duplicate even when nothing is broken. ([AWS: Amazon SQS at-least-once delivery](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/standard-queues-at-least-once-delivery.html))

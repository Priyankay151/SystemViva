# URL shortener: steps 8 to 10

**Status: approved.** Made by `python -m app.practice_run review`. Change `practice-run.json`, not this file.

Shown with our own numbers and design. Lines starting with **If** apply when the learner decided something different.

## 8. Failures and growth

**The primary database fails at peak. What do users see?**

| Option | We say | Feedback |
|---|---|---|
| Nothing, because the standby already serves reads | Not this one | In our design the standby serves no traffic until failover. |
| **If** they have no standby | Not this one | Your design has no standby, so nothing can take over. |
| **If** they read from replicas | Not this one | Your replicas can still serve some reads, but creates fail until failover finishes. |
| Requests fail for a minute or two | Right | Creates fail, and so do reads that need the primary, until failover to the standby finishes. Amazon RDS says this typically takes 1 to 2 minutes. Your target allows about 43 minutes of downtime a month. |
| **If** they have no standby | Not this one | Your design has no standby to fail over to. Requests that need this server fail until you restore a backup, which takes about 5.1 hours by our estimate. |
| **If** they use a cache, we add | | Your cache can still answer many popular URLs. |
| **If** they use shards, we add | | Only the URLs on that shard are affected. |
| **If** they confirm without waiting for the standby, we add | | You confirm a create before the standby has it, so the newest URLs may be lost. |
| **If** they read from replicas, we add | | You chose to read from replicas, so some redirects may still work. |
| Every URL saved since the last backup is lost | Not this one | The standby has a copy of the data, so redirects work again after failover. |
| **If** they have no standby | Right | Your design has no standby. You restore the last backup, and the URLs saved after it are lost. Add a standby to avoid this. |
| **If** they use shards without a standby, we add | | Only the URLs on that shard are affected. |

**Only a standby fails. What stops working?** (experienced only) (only if they have a standby)

| Option | We say | Feedback |
|---|---|---|
| Redirects | Not this one | The primary serves all reads, and it is still running. |
| **If** they read from replicas | Not this one | Reads can go to the primary, which is still running. |
| Creating URLs | Right | With synchronous replication, a write needs both servers, and now there is only one. Replace the standby quickly, or run two. |
| **If** they have two or more standbys | Not this one | You have another standby, so each write can still be replicated. |
| **If** they confirm without waiting for the standby | Not this one | You confirm a create without waiting for the standby, so creates carry on. |
| **If** they included disabling URLs, and creates wait, we add | | Disabling a URL is a write, so it has to wait too. |
| Nothing | Not this one | With synchronous replication, a write needs both servers, so creates must wait. |
| **If** they have two or more standbys | Right | You have another standby, so redirects keep working and each write is still replicated. |
| **If** they confirm without waiting for the standby | Right | You confirm a create without waiting for the standby, so creates carry on. But new URLs are now on only one server, and could be lost. |

**An engineer deletes many URLs by mistake. How do you recover them?**

| Option | We say | Feedback |
|---|---|---|
| Fail over to the standby | Not this one | Replication copies the delete too, almost at once. |
| **If** they have no standby | Not this one | Your design has no standby. Even with one, replication would copy the delete too. |
| Restore from a backup | Right | Restore a backup from before the mistake to a separate server, and replay the change log up to just before the delete. This is called point-in-time recovery. Then copy the deleted URLs back. |
| Ask users to create them again | Not this one | The old short URLs are already printed and shared. New ones would have different codes. |

**One URL goes viral, and its traffic alone overloads a database. What helps?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| More shards | Not this one | This is a hot key. One URL lives on one shard, so the others can't help. |
| More standbys | Not this one | In our design a standby serves no reads. It only waits for failover. |
| **If** they read from replicas | Not this one | More replicas could share the reads, but each one is a full copy of the database. A local cache handles one hot key with no new servers. |
| A short-lived cache in each app server | Right | Keep the hot key in local memory with a TTL of a few seconds. Most requests for it then never reach the database. |
| **If** records can change, we add | | The trade-off: a change to a URL may not show until the TTL expires. |

**Traffic keeps growing. Which component in your design becomes the bottleneck first?** (worked out from their own design)

| Option | We say | Feedback |
|---|---|---|
| The load balancers | Not this one | Overloaded above about 28 times your peak QPS. |
| The app servers | Close | Overloaded above about 1.7 times your peak QPS. It comes just after the first bottleneck, and with rough numbers either could be first. |
| The database | Right | Overloaded above about 1.4 times your peak QPS. |

**Suppose read traffic grows until the database is the bottleneck. What do you add first?**

| Option | We say | Feedback |
|---|---|---|
| More app servers | Poor fit here | Here the database is the bottleneck. More app servers don't reduce the reads that reach it. |
| A cache | Our choice | The system is read-heavy, and a cache can answer most reads. It is far less work than sharding. The trade-off: it is one more component to run, and it doesn't reduce writes. |
| **If** write QPS is at least as high as read QPS | Also fine | With your numbers, writes are a big share of the load, and a cache doesn't reduce writes. |
| **If** they use a cache | Possible, but others fit better | You already have one, and it already has the hit rate we assume. |
| **If** records can change, and they have no cache yet, we add | | It can also serve stale data until the TTL expires. |
| Shards | Also fine | It works, but sharding is a lot of work. Try a cache first. |
| **If** write QPS is at least as high as read QPS | Our choice | With your numbers, writes are a big share of the load, and sharding splits both reads and writes. |
| **If** they use a cache | Our choice | You already have a cache, so the next step is to split the load across more databases. |

**Pick one failure. What does your fix not solve?** (experienced only)

- I said what users see when it happens
- I said how the fix helps
- I named something that can still go wrong

## 9. Running it

**Which metrics would you monitor?**

| Item | We say | Feedback |
|---|---|---|
| p95 redirect latency | Yes | Watch p95, not the average. Act when it passes your target. |
| Read and write QPS | Yes | Add capacity before you reach 1.4 times your peak QPS, because your bottleneck is full at that point. |
| Redirect error rate | Yes | Your target allows 1 failure in 1,000. A 404 for an unknown code is not our error. |
| Database utilisation: CPU and disk | Yes | Act at about 80%, because adding capacity takes time. The 80% is our choice. |
| Health of every spare server and standby | Yes | Users don't notice when a spare fails. The next failure is the one that hurts. |
| Average latency over a month | Leave it out | A monthly average hides a bad hour. |
| Which user opened which URL | Leave it out | It doesn't show whether the system works, and it is private data. |

**How do you deploy a new version to your app servers?**

| Option | We say | Feedback |
|---|---|---|
| All servers at once | Poor fit here | If the new version is broken, everything breaks together. |
| In a one-hour maintenance window at night | Poor fit here | People open short URLs at night too. Your target allows only about 43 minutes of downtime a month. |
| In a rolling deployment | Our choice | Update a few servers at a time, while the others keep serving. You have 1 spare, so never take out more than that at once. If the error rate rises, roll back. |
| **If** they have no spare app server | Our choice | Update one server at a time. You have no spare app server, so add one first, or deploy when traffic is low. If the error rate rises, roll back. |

**Which alert should page an engineer at night?**

| Option | We say | Feedback |
|---|---|---|
| One app server is down, but the others have enough capacity | Possible, but others fit better | Users notice nothing, so a ticket for the morning is usually enough. Paging can make sense when no spare is left, but alerts that can wait teach people to ignore alerts. |
| The redirect error rate is too high | Our choice | Users are affected right now. Your target allows about 1 failure in 1,000 redirects. |
| The database disk is half full | Poor fit here | That takes a long time to become a problem. Plan more capacity during the day. |

**When can you trust a backup?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| When the backup job succeeds | Poor fit here | It may still be missing data, or nobody may know how to restore it. |
| After a successful restore test | Our choice | Practise restoring, and time it. By our estimate, restoring yours takes about 5.1 hours. Check that this meets your RTO. |
| When it is as big as the last one | Poor fit here | The size doesn't show that the data inside can be read. |

**You must cut the running cost. What do you do first?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| Remove the standby and spare servers | Poor fit here | That also removes your availability target. The next failure becomes an outage. |
| Migrate to a cheaper database | Possible, but others fit better | It may pay off later, but a migration takes engineering time and adds risk. Measure first. |
| Right-size servers from their peak utilisation | Our choice | You run 7 servers. Keep the redundancy, and shrink what stays idle even at peak. The databases are likely to cost the most, because they need the most disk and memory. Check real prices with a provider. |

## 10. Security and constraints

**What else would you do? (experienced only)**

| Item | We say | Feedback |
|---|---|---|
| TLS in transit, and encryption for disks and backups | Yes | It stops others from reading or changing data. Someone must manage the certificates and keys. |
| Allow only http and https URLs, and none that point back to us | Yes | Other URL schemes can be dangerous, and a URL that points to our own domain can cause a redirect loop. |
| Delete stored IP addresses after a short time | Yes | An IP address can identify a person. The trade-off is less detail when you investigate abuse. |
| Tell users their short URLs are secret | Leave it out | They aren't. Anyone who has the URL can open it. |

**Someone hides a harmful page behind a short URL. What do you do?**

| Option | We say | Feedback |
|---|---|---|
| Nothing, because it isn't our page | Poor fit here | Users trusted your domain. They get hurt, and other services may start blocking all your URLs. |
| Scan each long URL once, on create | Possible, but others fit better | A good start, but a page can turn harmful later. |
| Scan on create and again later, and accept abuse reports | Our choice | Pages change, and scans miss some, so you need both. Then disable the harmful URLs. |
| **If** they left out disabling URLs, we add | | You left out disabling URLs in step 1. This is why we include it. |

**One client creates thousands of URLs a minute. What do you do?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| Add rate limiting | Our choice | Return 429 Too Many Requests. Be careful when you limit by IP address, because many real users can share one. |
| Add more servers | Poor fit here | You would pay to help someone misuse your service. |
| Block their IP address permanently | Possible, but others fit better | It stops them for now, but many real users can share one IP address, and an attacker can move to another. |

**How do you stop strangers from disabling URLs?** (experienced only) (only if they included disabling URLs)

| Option | We say | Feedback |
|---|---|---|
| Hide the button in the UI | Poor fit here | Anyone can still call the endpoint directly. |
| Authenticate and authorize every request | Our choice | Check the caller's identity and permission on the server each time, and keep an audit log. |
| Keep the endpoint's URL secret | Poor fit here | A secret URL leaks sooner or later. It is not access control. |

**An attacker tries random codes to find private pages. This is called enumeration. How do you respond?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| Use longer codes | Also fine | Lucky guesses get rarer, but a URL can still be shared or leaked. |
| Rate-limit lookups, and tell users that short URLs aren't private | Our choice | A client with many 404s is probably guessing. In a study published in 2016, 42% of random 6-character bit.ly codes led to a real URL. |
| Nothing, because codes are random | Poor fit here | Random codes stop people predicting the next one. They don't stop someone trying millions. |

**The whole region goes down. What is your plan?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| Fail over to the standby | Poor fit here | Not if the standby is in the same region, as ours is. It goes down too. |
| Accept the risk, and say so | Our choice | Redirects stop until the region is back. With this target, one region and a small team, we accept that. |
| **If** their target is 99.99% | Possible, but others fit better | It is simpler, but your target allows only about 4.3 minutes of downtime a month. One region failure could use far more. |
| Run in a second region too | Also fine | It protects you, but it is much more to operate. We left it out for a small team. |
| **If** their target is 99.99% | Our choice | Your target allows only about 4.3 minutes of downtime a month, so a single region is a real risk. Multi-region is much more to operate, so check that you truly need that target. |

**Summarise your design, as if to an interviewer.** (experienced only)

- I said what I chose, and which requirement decided it
- I said what the trade-offs are
- I named the bottleneck, with a number
- I said what I would change first as traffic grows

## Recap
Worked out from their own design. With ours:

- **What you built:** 2 load balancers, 3 app servers, 2 database servers. That is 7 servers in all.
- **The trade-offs:** The standby database serves no traffic. Creates pause if a standby fails, because replication is synchronous.
- **The bottleneck:** The database, overloaded above about 1.4 times your peak QPS.
- **When storage runs out:** After about 5.5 years, if new URLs keep coming at the same rate.
- **What to do next as it grows:** Add a cache when read QPS grows, then shard the database when storage or write QPS grows.

It also lists every choice they made that we call a poor fit, so they can go back and change it.

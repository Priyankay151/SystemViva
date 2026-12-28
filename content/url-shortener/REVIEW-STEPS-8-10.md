# URL shortener: steps 8 to 10

**Status: approved.** Made by `python -m app.practice_run review`. Change `practice-run.json`, not this file.

Shown with our own numbers and design. Lines starting with **If** apply when the learner decided something different.

## 8. Failures and growth

**Your main database copy dies at the busiest time. What do users see?**

| Option | We say | Feedback |
|---|---|---|
| Nothing, because the standby is already answering | Not this one | In our design a standby only waits. It answers nobody until it takes over. |
| Links fail for a minute or two | Right | Creating and opening fail until the standby takes over. One cloud provider says this usually takes 1 to 2 minutes. Your target allows about 43.2 minutes a month. |
| **If** they use a cache, we add | | Your cache can still open many popular links. |
| **If** they use shards, we add | | Only the links on that shard are affected. |
| **If** they chose not to wait for two copies, we add | | You chose not to wait for the standby, so the newest links may be lost. |
| Every link is lost | Not this one | The standby has the links too, so they come back when it takes over. |

**Only a standby dies. What stops working?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| Opening links | Not this one | Opens are answered by the main copy, which is still there. |
| Creating links | Right | You promised to save every link in two places, and now there is only one. Replace the standby quickly, or keep two. |
| **If** they have two or more standbys | Not this one | You have another standby, so each link can still be saved in two places. |
| **If** they chose not to wait for two copies | Not this one | You chose not to wait for the standby, so creating carries on. |
| Nothing | Not this one | You promised to save every link in two places, so creating must wait. |
| **If** they have two or more standbys | Right | You have another standby, so links can still be opened, and saved in two places. |
| **If** they chose not to wait for two copies | Right | You chose not to wait for the standby, so creating carries on. But new links are now in only one place, and could be lost. |

**Someone deletes many links by mistake. What brings them back?**

| Option | We say | Feedback |
|---|---|---|
| The standby | Not this one | The standby copies the mistake too, almost at once. |
| A backup | Right | A backup is an older version, from before the mistake. Links made since then need the database's change log too. |
| People can make them again | Not this one | The old short links are already printed and shared. A new one would have a different code. |

**One link gets so popular that it alone is too much for a database. What helps?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| More shards | Not this one | One link lives on one shard, so the others can't help. |
| More standbys | Not this one | In our design a standby answers no opens. It only waits. |
| Each app server remembers it for a few seconds | Right | Most opens then never reach the database. |
| **If** they included turning links off, we add | | The cost: a link you turn off may keep working for those few seconds. |

**Traffic keeps growing. Which part of your design is full first?** (worked out from their own design)

| Option | We say | Feedback |
|---|---|---|
| The load balancers | Not this one | Full at about 28 times your busiest traffic. |
| The app servers | Not this one | Full at about 1.7 times your busiest traffic. |
| The database | Right | Full at about 1.4 times your busiest traffic. |

**Opens grow until your database can't keep up. What do you add first?**

| Option | We say | Feedback |
|---|---|---|
| More app servers | Poor fit here | They would only send the database more work. |
| A cache | Our choice | Most of the work is opening links, and a cache can answer most opens. It is far less work than splitting the data. |
| **If** creating is at least as busy as opening | Also fine | With your numbers, creating is a big part of the work, and a cache doesn't help with that. |
| **If** they use a cache | Possible, but others fit better | You already have one, and it already helps as much as we assume it can. |
| Shards | Also fine | It works, but moving links between servers is a lot of work. Try a cache first. |
| **If** creating is at least as busy as opening | Our choice | With your numbers, creating is a big part of the work, and shards share out both creating and opening. |
| **If** they use a cache | Our choice | You already have a cache, so the next step is to share the work between more databases. |

**Pick one failure. What does your fix not solve?** (experienced only)

- I said what users see when it happens
- I said how the fix helps
- I named something that can still go wrong

## 9. Running it

**What would you watch?**

| Item | We say | Feedback |
|---|---|---|
| How long opens take | Yes | Look at the slowest 5 of every 100, not the average. Act when they pass 50 ms. |
| How many opens and creates arrive | Yes | Act before you reach 1.4 times your busiest time. That is where your first part runs out. |
| How many opens fail because of us | Yes | Your target allows 1 in 1,000. A code that doesn't exist is not our failure. |
| How busy and how full the database is | Yes | Act at about 80%, because a fix takes time. The 80% is our choice. |
| Whether every spare is healthy | Yes | Nobody notices when a spare dies. The next failure is the one that hurts. |
| The average speed over a month | Leave it out | An average over a month hides a bad hour. |
| Who opened which link | Leave it out | It doesn't show whether the system works, and it is private. |

**How do you put a new version on your app servers?**

| Option | We say | Feedback |
|---|---|---|
| All at once | Poor fit here | If the new version is broken, everything breaks together. |
| Stop everything for an hour at night | Poor fit here | Links are opened at night too. Your target allows only about 43.2 minutes a month. |
| A few at a time | Our choice | The others keep answering. Never take out more than your spares: you have 1. If errors rise, go back to the old version. |

**What should wake someone at night?**

| Option | We say | Feedback |
|---|---|---|
| One app server died, but the others are coping | Also fine | Users notice nothing, so it can wait until morning. Alarms that can wait teach people to ignore alarms. |
| Too many opens are failing | Our choice | People are being hurt right now. Your target allows about 1 failure in 1,000 opens. |
| The disk is half full | Poor fit here | That takes a long time to become a problem. Plan for it during the day. |

**When do you know that a backup works?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| When it finishes without an error | Poor fit here | It may still be missing something, or nobody may know how to use it. |
| After you have restored one | Our choice | Practise it, and time it. By our guess, restoring yours takes about 5.1 hours. |
| When it is as big as the last one | Poor fit here | The size doesn't show that the links inside can be read. |

## 10. Security and constraints

**What else would you do? (experienced only)**

| Item | We say | Feedback |
|---|---|---|
| HTTPS everywhere, with disks and backups encrypted | Yes | It stops others from reading or changing links on the way. Someone must look after the keys. |
| Only http and https addresses, and none that lead back to us | Yes | Other kinds of address can be dangerous, and a link to ourselves could go round in a loop. |
| Delete network addresses soon | Yes | A network address can point to a person. The cost: less detail when you look into misuse. |
| Tell people their short links are secret | Leave it out | They aren't. Anyone who has the link can open it. |

**Someone hides a harmful page behind one of your links. What do you do?**

| Option | We say | Feedback |
|---|---|---|
| Nothing, because it isn't our page | Poor fit here | People trusted your link. They get hurt, and other services may start blocking all your links. |
| Check each address once, when the link is made | Possible, but others fit better | A good start, but a page can turn bad later. |
| Check now and again later, and let people report links | Our choice | Pages change, and checks miss some, so you need both. Then turn harmful links off. |
| **If** they left out turning links off, we add | | You left out turning links off in step 1. This is why we include it. |

**One person makes thousands of links a minute. What do you do?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| Limit how many each person can make | Our choice | Answer 429, which means too many. Be careful with network addresses, because many real people can share one. |
| Add more servers | Poor fit here | You would pay to help someone misuse your service. |
| Block their network address for good | Possible, but others fit better | It stops them for now, but many real people can share one address, and they can move to another. |

**How do you stop strangers from turning links off?** (experienced only) (only if they included turning links off)

| Option | We say | Feedback |
|---|---|---|
| Hide the button from them | Poor fit here | Anyone can still send the request without the button. |
| Check who is asking, on every call | Our choice | Check it on the server each time, and record who did what. |
| Keep the address of the call secret | Poor fit here | Secrets like this leak. It is not a lock. |

**Someone tries random codes to find private pages. What do you do?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| Make the codes longer | Also fine | It makes lucky guesses rarer, but a link can still be passed on or found another way. |
| Slow them down, and tell people a short link isn't private | Our choice | Someone who hits many missing links is probably guessing. In one study, 42% of random 6-symbol bit.ly codes led to a real address. |
| Nothing, because codes are random | Poor fit here | Random codes stop people working out the next one. They don't stop someone trying millions. |

**The whole region your servers are in goes down. What is your plan?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| The standby takes over | Poor fit here | Not if it is in the same region, as ours is. It goes down too. |
| Accept it, and say so | Our choice | Links stop opening until it is back. With this target and a small team, we accept that. |
| **If** their target is 99.99% | Possible, but others fit better | It is simpler, but your target allows only about 4.3 minutes a month. One region failure could use far more. |
| Run in a second region too | Also fine | It protects you, but it is much more to run. We left it out for a small team. |
| **If** their target is 99.99% | Our choice | Your target allows only about 4.3 minutes a month, so one region is a real risk. It is much more to run, so check that you truly need that target. |

**Sum up your design, as if to an interviewer.** (experienced only)

- I said what I chose, and which need decided it
- I said what it gives up
- I named its weakest part, with a number
- I said what I would change first as it grows

## Recap
Worked out from their own design. With ours:

- **What you built:** 2 load balancers, 3 app servers, 2 database servers. That is 7 servers in all.
- **What it gives up:** The standby database mostly waits. Creating pauses if one breaks, because every link must be saved twice.
- **Its weakest part:** The database, full at about 1.4 times your busiest traffic.
- **When space runs out:** After about 5.5 years, if links keep coming at the same pace.
- **What to do next as it grows:** Add a cache when opens grow, then split the links into shards when space or creating grows.

It also lists every choice they made that we call a poor fit, so they can go back and change it.

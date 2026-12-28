# URL shortener: which concepts it needs

**Status: approved.** Made by `python -m app.packs review`. Change `pack.json`, not this file.

**Goals a beginner looks at first**

- **Durability:** A printed link can't be corrected, so a saved link must never be lost.
- **Availability:** A link that doesn't open looks dead, so spare copies matter most here.
- **Performance:** Opens are 99 of every 100 requests, and they decide how many servers we need.

## Needed now
| Concept | Why |
|---|---|
| Load balancing | Two app servers are needed for the traffic, and a third in case one breaks. |
| Indexes and keys | Every open finds one link by its code. |
| Making unique IDs | Three app servers make codes at the same time, and no two links may share one. |
| Database copies | A standby keeps every saved link if the main database breaks. |
| Backups and restoring | A standby copies mistakes too, so we also need old versions. |
| Rate limits | Anyone can create links, so one person could make millions. |
| Logins and permissions | Only the safety team may turn links off. |
| Monitoring | We must know when a spare is missing or the database fills up. |

## Needed later
| Concept | Why | When |
|---|---|---|
| Caching | One database can answer every open today. | Opens near 1.4 times our busiest traffic. |
| Sharding | All links fit on one server for the years we plan for. | After about 5.5 years, when storage passes 2,000 GB. |
| Very popular items | The database already copes with all our opens, even if they are for one link. | One link alone nears what the database can answer. |
| CDN | It would answer near users, but a turned-off link could keep working there. | Many people far away find links slow to open. |

## Tempting, but not needed
| Concept | Why |
|---|---|
| Queues and background work | There are only 35 creates a second, and a new link must work at once. |
| Search index | People open a link by its code. Nobody searches by words. |
| Transactions | Creating a link saves one record, and the database already does that as a whole. |

## Never shown for this problem
Adding servers automatically, Pages of results, Building answers ahead, Time limits and careful retries, Several regions, Streams of events, Sending one thing to many people, Live connections, Scheduled jobs, File storage, Safe repeats, Two people, one item, Up-to-date reads, Agreeing on one leader.

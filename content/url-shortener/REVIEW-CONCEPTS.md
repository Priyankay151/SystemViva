# URL shortener: which concepts it needs

**Status: approved.** Made by `python -m app.packs review`. Change `pack.json`, not this file.

**Goals a beginner looks at first**

- **Durability:** A printed short URL can't be corrected, so a saved URL must never be lost.
- **Availability:** A failed redirect looks like a dead link, so redundancy matters most here.
- **Performance:** Redirects are 99 of every 100 requests, and peak QPS decides how many servers we need.

## Needed now
| Concept | Why |
|---|---|
| Load balancing | Peak QPS needs two app servers, plus a third for redundancy. |
| Indexes and keys | Every redirect looks up one record by its code. |
| Making unique IDs | Three app servers generate codes at the same time, and every code must be unique. |
| Database copies | A standby has every saved URL if the primary fails. |
| Backups and restoring | Replication copies mistakes too, so we also need backups. |
| Rate limits | Anyone can create short URLs, so one client could create millions. |
| Logins and permissions | Only the trust and safety team may disable URLs. |
| Monitoring | We must know when redundancy is lost or the database fills up. |

## Needed later
| Concept | Why | When |
|---|---|---|
| Caching | One database can handle all of today's reads. | Read QPS nears 1.4 times today's peak. |
| Sharding | All the data fits on one server for the years we plan for. | After about 5.5 years, when storage passes 2,000 GB. |
| Very popular items | The database can handle our whole read load, even if it is all for one URL. | One URL alone nears the QPS the database can handle. |
| CDN | It would redirect close to users, but a disabled URL could stay cached there. | Users far away see high redirect latency. |

## Tempting, but not needed
| Concept | Why |
|---|---|
| Queues and background work | We have only 35 write QPS at peak, and a new URL must work at once. |
| Search index | People look up a URL by its code. Nobody searches by words. |
| Transactions | Creating a URL writes one record, and a single-record write is already atomic. |

## Never shown for this problem
Adding servers automatically, Pages of results, Building answers ahead, Time limits and careful retries, Several regions, Streams of events, Sending one thing to many people, Live connections, Scheduled jobs, File storage, Safe repeats, Two people, one item, Up-to-date reads, Agreeing on one leader.

# URL shortener: requirements and numbers

**Status: approved.** Made by `python -m app.packs review`. Change `pack.json`, not this file.

Design a service that turns a long web address into a short link, and sends anyone who opens the short link to the long address.

## 1. Functional requirements
**What users can do**

- **Create a short link.** Someone gives a long address and gets a short one back.
- **Open a short link.** Anyone with the link is sent to the long address.
- **Turn a link off.** Links to harmful pages must stop working soon after they are found.

**Left out on purpose**

- **Choosing your own short name.** A good follow-up, because chosen names and generated codes must never clash.
- **Click counts.** A good follow-up, because it changes which redirect to use and adds far more data than the links.
- **Editing where a link goes.** It changes how long anyone may remember the answer.
- **Running in several regions.** Nothing in the requirements needs it.

**Questions a learner should ask first**

| Question | Our answer | If the answer were different |
|---|---|---|
| How many links are created and opened each day? | 1 million created, 100 million opened. | At 100 times this size, the links no longer fit comfortably in one database, so they must be split. |
| Can a link be turned off or changed? | It can be turned off, but not changed. | If links could never change or be turned off, browsers could safely remember them for a long time, and we would handle fewer requests. |
| Should the same long address always get the same short link? | No. Each request makes a new link. | We would have to look up links by long address too, and people would share a link that only one of them controls. |
| Must links be hard to guess? | Nobody should be able to work out the next link from the last one. Links are not secret. | Truly private pages need a login where the link leads. A longer code only makes guessing harder. |
| Must a new link work straight away? | Yes. | If a short delay were fine, extra database copies could answer without any special care. |
| Who can create links? | Anyone. | If only staff could create links, limits and checks for harmful pages would matter less. |
| Are there limits we must work within? | One region, a small team, and common tools. | Limits such as a fixed budget, or a law about where data is kept, can rule out a design. Ask early, then check them again at the end. |

## 2. Non-functional requirements
| Goal | Our target | Why | What it decides |
|---|---|---|---|
| **Scalability** | Room for 1.825 billion links after 5 years, with a plan for more. | Links are never removed, so storage only grows. | Whether one database is enough, or we need shards. |
| **Performance** | 3,472 opens and 34.72 creates a second at the busiest time. | This is how much work must get done each second. | How many app servers and databases we need. |
| **Latency** | 95 of every 100 opens take less than 50 ms on our side. | People expect a link to open at once. This is how long one person waits. | How few steps an open can take, and whether a cache is needed. |
| **Availability** | Opening works 99.9% of the time. This target is an assumption. | A failed create can be tried again, but a broken link looks dead. | How many spare copies each part needs. |
| **Reliability** | Losing any one server must not stop links from opening for more than a few minutes. | Servers break. The service should carry on correctly when one does. | No part may have only one copy, and a standby must take over by itself. |
| **Durability** | A saved link is never lost. | People print links and send them in emails, so they can't be corrected later. | A new link is saved in two places before we say it is ready. Backups cover mistakes. |
| **Consistency** | A new link works at once. A turned-off link stops at the next open. A code never points to someone else's page. | Going to the wrong page is worse than a broken link, because nobody notices. | Which database copy answers opens, and which redirect we use. |

## 3. Numbers
**Assumptions.** These are chosen for learning. They are not facts about a real company.

| What | Value | Why |
|---|---|---|
| New links a day | 1 million links | Large enough to need thought, and smaller than Bitly. |
| Opens for each link | 100 opens | Links are opened far more often than they are created. |
| Busiest time compared with average | 3 times | Traffic is not even through the day. Three is a common starting guess. |
| Years to plan for | 5 years | Links should not stop working, so storage only grows. |
| Space for one link | 500 bytes | A long address, a short code, dates and an owner. |
| Symbols in a code | 62 symbols | 0-9, a-z and A-Z are safe in a web address. |
| Length of a code | 7 symbols | Short enough to type. The calculations below test whether it is long enough. |

**Calculations**

| What | Working | Result | What it tells us |
|---|---|---|---|
| Average creates | new links a day ÷ 86400 = 1 million ÷ 86400 | **11.57 a second** | Small. There are 86,400 seconds in a day, and the numbers below build on this one. |
| Creates at the busiest time | average creates × busiest time compared with average = 11.57 × 3 | **34.72 a second** | Very few writes. Writing is not a reason to split the database. |
| Average opens | average creates × opens for each link = 11.57 × 100 | **1,157 a second** | Reading is the main work, so make looking up one code fast. |
| Opens at the busiest time | average opens × busiest time compared with average = 1,157 × 3 | **3,472 a second** | One well-indexed database may well handle this, but test it. A cache is a choice here, not a must. |
| Links after the planned years | new links a day × 365 × years to plan for = 1 million × 365 × 5 | **1.825 billion links** | This is how many different codes we need. |
| Space for all links | links after the planned years × space for one link ÷ 1000000000 = 1.825 billion × 500 ÷ 1000000000 | **912.5 GB** | Fits on one server, even if indexes double it. Size is not a reason to split the database yet. |
| Possible codes | symbols in a code to the power of length of a code = 62 to the power of 7 | **3.522 trillion codes** | Far more codes than links, so 7 symbols are enough. |
| New links for each clash, at the end | possible codes ÷ links after the planned years = 3.522 trillion ÷ 1.825 billion | **1,930 links** | If codes are random, about 1 new link in this many hits a code already in use. Clashes are rare but certain to happen, so the design must handle them. |

**Compared with the real world**

- In 2023, Bitly reported about 360 million clicks and QR scans a day, and 6 to 7 million new links or QR codes. That averages about 4,200 opens a second, so our numbers are smaller but realistic. ([Bitly: moving link data from MySQL to Bigtable](https://cloud.google.com/blog/products/databases/bitly-migrates-link-data-from-mysql-to-bigtable-for-scalability), July 2023)
- Bitly had about 40 billion active links in 26 TB, not counting extra copies. That is about 650 bytes for each one, close to our guess of 500. ([Bitly: moving link data from MySQL to Bigtable](https://cloud.google.com/blog/products/databases/bitly-migrates-link-data-from-mysql-to-bigtable-for-scalability), July 2023)

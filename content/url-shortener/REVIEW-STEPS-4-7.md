# URL shortener: steps 4 to 7

**Status: approved.** Made by `python -m app.practice_design review`. Change `practice-design.json`, not this file.

Shown with our own numbers. Lines starting with **If** replace the one above them when the learner decided something different.

## 4. Data model: what must you keep for each link?
| Item | We say | Feedback |
|---|---|---|
| The short code | Must have | Every open arrives with it, so this is how we find the link. |
| The long address | Must have | This is where the link goes. |
| Whether the link is on or off | Not needed yet | You left out turning links off, so you don't need this yet. |
| **If** they chose "Turn a link off." | We include it | You chose to turn links off, so each link must remember it. |
| When it was made | We include it | It costs a few bytes, and helps you see growth and look into misuse. |
| Who made it, if known | We include it | It helps you stop someone who makes many harmful links. |
| How many times it was opened | Not needed yet | You left out click counts, so you don't need this yet. |
| **If** they chose "Click counts." | We include it | You chose click counts, so you need it. Keep it apart from the link. Otherwise every open would also have to save something. |
| A copy of the page it goes to | Leave it out | We only send people there. The page stays on its own website. |

## 6. High-level design: which parts does it need?
| Item | We say | Feedback |
|---|---|---|
| Load balancer | Must have | It spreads requests over the app servers, and stops using one that dies. |
| App server | Must have | It makes codes, checks addresses and answers opens. |
| Database | Must have | It keeps every link safely, and refuses a code that is already used. |
| Cache | Not needed yet | It keeps quick copies of popular links. Your database can already answer all your opens, so this would be one more thing to run. Adding it isn't wrong. |
| **If** a cache would save shards | We include it | It keeps quick copies of popular links. With your traffic, it means you need fewer shards. |
| Queue, to save links later | Leave it out | People would get a link before it is saved, so it might not work yet. |

## 6. High-level design: how many of each?
With our numbers. Our simulator tests whatever the learner enters.

| Part | Working | Spares | Total |
|---|---|---|---|
| Load balancer | 3,507 ÷ 50,000 requests a second, so 1 | 1 | 2 |
| App server | 3,507 ÷ 2,000 requests a second, so 2 | 1 | 3 |
| Database | 3,507 ÷ 5,000 requests a second, and 1,825 ÷ 2,000 GB, so 1 shard | 1 | 2 |

## Questions
**Data model: Which one should the database use to find a link?**

| Option | We say | Feedback |
|---|---|---|
| A number: 1, 2, 3… | Also fine | It can work if the code gets its own index too. That is one more thing to store and keep up to date. |
| The short code | Our choice | An open arrives with only the code, so this finds the link in one step. The database also refuses a second link with the same code. |
| The long address | Poor fit here | An open doesn't bring the long address. That is what we're trying to find. |

**Data model: If the links outgrow one server, how would you split them?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| By the month they were made | Poor fit here | An open doesn't say when the link was made, so we'd have to ask every server. All new links would also land on the same one. |
| By short code | Our choice | An open brings the code, so we know which server to ask. Random codes also spread evenly. |
| By who made them | Poor fit here | An open doesn't say who made the link, so we'd have to ask every server. One busy maker could also fill a server alone. |

**API calls: How should a browser ask for a new link?**

| Option | We say | Feedback |
|---|---|---|
| GET /api/links/new?address=… | Poor fit here | GET should only read. Browsers may load a GET address again, or early, and each time would make another link. |
| POST /api/links, with the address inside | Our choice | POST is the usual way to make something new. We answer 201 with the short link, or 400 if the address isn't valid. |
| PUT /api/links/{code} | Also fine | This fits when the person chooses the code. In our version the server picks it, so POST is simpler. |
| **If** they chose "Choosing your own short name." | Also fine | This fits people choosing their own short name, which you included. Links with a random code still need POST. |

**API calls: Someone opens a short link. What should we answer?**

| Option | We say | Feedback |
|---|---|---|
| Load the page and pass it on | Poor fit here | Every page would travel through our servers. That is far more work, and many pages would not work properly. |
| Tell the browser where to go | Our choice | GET /{code} answers with a redirect to the long address. The browser goes there by itself, so we do very little work. |
| Show the long address as text | Poor fit here | The person would have to copy it and open it themselves. |

**API calls: Who may turn a link off?**

| Option | We say | Feedback |
|---|---|---|
| Anyone who has the link | Poor fit here | Then anyone could break someone else's link. |
| The person who made it | Also fine | Useful, but people would need accounts. You'd still need a safety team for harmful links. |
| Only our safety team | Our choice | Anyone else gets 403, which means not allowed. We keep the link, marked as off, so its code is never given to someone else. |

**API calls: Someone opens a code that doesn't exist. What do we answer?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| 200, with a page saying sorry | Poor fit here | 200 means it worked. Programs that check links would think this one is fine. |
| 404 | Our choice | It means there is nothing here. People and programs both understand it. |
| 500 | Poor fit here | 500 means our server failed. Your alarms would ring each time someone mistypes a link. |

**API calls: Our reply to a create gets lost, so the person tries again. What should happen?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| We refuse the second try | Poor fit here | They never saw the first link, so they would have nothing. |
| They get a second link | Our choice | The first link is simply never used. That is harmless here, and it needs no extra work. |
| They get the first link again | Also fine | Each request must carry its own ID, and we must remember it. That is worth it for payments, but does little here. |

**High-level design: When do you tell someone their link is ready?**

| Option | We say | Feedback |
|---|---|---|
| Before it is saved | Poor fit here | They may open it before it exists. If saving fails, they have shared a link that never works. |
| When the main copy has it | Poor fit here | Faster, but the other copy may be a second behind. If the main copy dies, you could lose about 35 new links at the busiest time. |
| When two database copies have it | Our choice | If one copy dies a moment later, the link is still safe. Creating takes slightly longer. |

**High-level design: Which database copy should answer opens?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| Any copy | Poor fit here | Another copy can be a little behind. Someone who tests a new link at once may be told it doesn't exist. |
| Only the main copy | Our choice | It always has the newest links, so a link works straight after it is made. |
| Any copy, then the main one if it isn't found | Also fine | New links work, and the copies share the reading. But a change, such as turning a link off, may take a moment to show. |

## 7. Choices
The comparison itself is the one you approved in REVIEW-DESIGNS.md. Only these lines change with the learner's numbers:

- **Which kind of database?**
  - Relational, such as PostgreSQL or MySQL, **if** they need more than one shard: Also fine. It works, but your numbers need {shards_needed} shards, and splitting a relational database is work you do yourself.
  - Key-value, such as DynamoDB, **if** they need more than one shard: Our choice. Your links outgrow one server, and this kind splits them over many servers for you.
  - Wide-column, such as Cassandra, **if** one database can't save this many: Also fine. It is made for heavy writing, and your {creates_round} creates a second are more than one database in our model can take.
  - "but we have only 35 creates a second" uses their number
- **How do we make a code?** (experienced only)
  - "Yes, 7 symbols" uses their number
  - "Yes, up to 6 symbols" uses their number
- **Which redirect do we use?** (experienced only) Nothing changes.

With our numbers, a learner who picks one of these is told:

**Which kind of database?**

- Document, such as MongoDB: Possible, but others fit better. It works, but our links all have the same few fields, so its main strength isn't used.
- In-memory, such as Redis, as the only store: Poor fit here. It breaks our rule that a saved link is never lost, and every link must fit in memory. It is a good cache.
- Key-value, such as DynamoDB: Also fine. The cost: up-to-date reads cost twice as much as the default ones, and new kinds of search need planning.
- Relational, such as PostgreSQL or MySQL: Our choice. It meets every need below with its normal features, our links fit on one server, and many teams already know how to run it. The cost: splitting it into shards takes planning.
- Wide-column, such as Cassandra: Possible, but others fit better. Made for heavy writing, but we have only 35 creates a second. It is also more to run.

**How do we make a code?**

- A counter, written in 62 symbols: Poor fit here. Anyone can walk through every link and see how many we make. Writing the number in 62 symbols hides nothing. With many databases, the counter must be shared.
- A hash of the long address, cut short: Possible, but others fit better. We want a new link each time, but the same address always gives the same code. Something extra must be mixed in.
- Codes made in advance: Possible, but others fit better. One more part that can run out or break, to save very few second tries.
- Random symbols: Our choice. App servers don't need to agree with each other, and nobody can guess the next code. The cost: a rare second try.
- Time-based IDs, such as Snowflake: Possible, but others fit better. The code is too long for a short link, and cutting it brings clashes back.

**Which redirect do we use?**

- 301 or 308 with no-store: Possible, but others fit better. It works, but it says something untrue: our links can be turned off.
- 301 or 308, remembered for a day: Poor fit here. We can't reach into someone's browser to remove it.
- 302 with no-store: Our choice. Browsers ask us every time, so a link we turn off stops working at once. The cost: every open reaches us.
- 307 with no-store: Also fine. The cost: nothing for us. Opening a link is always a simple GET, so 302 and 307 act the same.

## Written answers (experienced only)
**Why is each part there, and what breaks without it?**

- I gave a reason for every part, not only its name
- I said what users would notice if it were missing
- I used a number to explain how many I need

**Pick one of your choices and defend it.**

- I named the need that decided it
- I named another option, and said when it would be better
- I said what my choice gives up

# Ticket booking: requirements and numbers

**Status: approved.** Made by `python -m app.packs review`. Change `pack.json`, not this file.

Design a service where users find an event, choose seats, pay, and get tickets. Two users must never get the same seat.

## 1. Functional requirements
**What users can do**

- **Find an event and see its free seats.** Most users look at many events and seats before they buy.
- **Hold seats while paying.** Without a hold, two users could pay for the same seat. An account can take up to 4 seats for one event.
- **Pay and get a booking.** An outside payment provider charges the user. A hold becomes a booking only after the payment.
- **See my tickets.** The ticket is needed at the entrance, sometimes months later.

**Left out on purpose**

- **Cancelling a booking.** A good follow-up. We do return the money when a payment succeeds but the booking can't.
- **Resale between users.** It needs its own rules about price and identity.
- **Search and recommendations.** They need a separate search system. We list events by city and date.
- **Prices that change with demand.** Each seat has a fixed price.
- **Multi-region deployment.** Nothing in the requirements needs it.

**Questions a learner should ask first**

| Question | Our answer | If the answer were different |
|---|---|---|
| What traffic should we expect each day? | 1 million tickets sold, and 25 million views of events and seats. | For one small theatre, one database server and its standby would be enough. |
| How big can one sale be? | 50,000 seats and 1 million fans, who all arrive within 5 minutes. | Without big sales, we could design for a normal day. |
| Do users choose exact seats? | Yes. | With only a number of standing tickets, everyone would update one counter, which is a different bottleneck. |
| How long can a user hold a seat? | 10 minutes. Then it is free again. | Without a time limit, seats of users who leave would never become free. |
| What if the payment succeeds after the hold ended? | Our provider charges at once. If the seats are still free, we make the booking. If not, we return the money. | If the provider could authorize a payment first and capture it later, we would only capture it once the seats are theirs. |
| Must the seat map be exact? | No, it may be a few seconds stale. The hold decides. | If it had to be exact, every view would have to read the newest data. |
| Is there a limit for each account? | Yes, 4 seats for each event. | Without a limit, we wouldn't count seats for each account, but a few users or bots could take most of them. |
| What constraints must we work within? | One region, a small team, and widely used tools. | A fixed budget, or a law about where data is stored, can rule out a design. |

## 2. Non-functional requirements
| Goal | Our target | Why | What it decides |
|---|---|---|---|
| **Scalability** | Normal days today, and a sale with 1 million fans for one event. | One popular event can bring more traffic than all the others together. | Whether adding servers is enough when everyone wants the same seats. |
| **Performance** | 868 read QPS on a normal day, and about 50,000 QPS in the first minutes of a big sale. | This is the throughput the system must handle. | How many servers we need, and how much of it the database can take. |
| **Latency** | Server-side p95 latency under 300 ms for the seat map and for holding seats. This target is an assumption. | Users compete for seats, so a slow answer can lose the seat. | How much work we may do for each seat map and each hold. |
| **Availability** | Each action works 99.9% of the time, not counting failures of the payment provider. This target is an assumption. | Nobody can buy while we are down, and users need their ticket at the entrance. | How much redundancy each component needs, and which actions keep working when the payment provider fails. |
| **Reliability** | If a server fails during a payment, the user still gets the booking, or gets the money back. | The payment is made in another company's system, so it can succeed while ours fails. | How we find and finish payments that stopped halfway. |
| **Durability** | A booking is never lost. | The user has paid, and nothing else proves which seat is theirs. | Synchronous replication before we confirm a booking. |
| **Consistency** | A seat is never sold twice. If we aren't sure that it is free, we refuse the hold. The seat map may be a few seconds stale, but users see their own new tickets at once. | Two users with the same seat is the worst failure. A stale map only costs a second try. | Strong consistency for holds, bookings and a user's own tickets, and eventual consistency for the seat map. |

## 3. Numbers
**Assumptions.** These are chosen for learning. They are not facts about a real company.

| What | Value | Why |
|---|---|---|
| Tickets sold per day | 1 million tickets | Cinemas, concerts and sport together. |
| Tickets per booking | 2 tickets | Most users go with someone. |
| Views per booking | 50 views | Event pages and seat maps, including users who don't buy. |
| Peak-to-average ratio | 3 times | Traffic is not even through the day. Three is a common starting guess. |
| Seats in a big sale | 50,000 seats | One stadium show. |
| Fans who come to a big sale | 1 million fans | Far more than the seats, which is normal for a popular artist. |
| Time in which they arrive | 5 minutes | Everyone knows when the sale opens. |
| Pages each fan opens first | 4 requests | The event, the prices and the seat map, twice. |
| Holds each fan tries first | 1 holds | More if the first seats are gone. |
| Time between refreshes | 30 seconds | Fans who haven't got a seat yet keep checking. |
| How long a hold lasts | 10 minutes | Enough to pay, including a check by the bank. |
| What one database server handles | 5,000 QPS | A rough figure for teaching. Real limits depend on the machine and the work. |
| What one database server stores | 2,000 GB | Also a rough figure. Larger servers exist, but backups and restores get slow. |
| Years to plan for | 5 years | Bookings are kept for accounts and complaints. |
| Storage per ticket | 500 bytes | The seat, event, booking, user, price, timestamps and indexes. |

**Calculations**

| What | Working | Result | What it tells us |
|---|---|---|---|
| Average bookings per second | tickets sold per day ÷ tickets per booking ÷ 86,400 = 1 million ÷ 2 ÷ 86,400 | **5.787 per second** | Small. There are 86,400 seconds in a day, and the estimates below build on this one. |
| Peak bookings per second on a normal day | average bookings per second × peak-to-average ratio = 5.787 × 3 | **17.36 per second** | Very few, so saving bookings is not the bottleneck. |
| Peak read QPS on a normal day | peak bookings per second on a normal day × views per booking = 17.36 × 50 | **868.1 QPS** | Well below what one database server handles, so a normal day is not the problem. |
| QPS from fans who arrive | fans who come to a big sale × (pages each fan opens first + holds each fan tries first) ÷ (time in which they arrive × 60) = 1 million × (4 + 1) ÷ (5 × 60) | **16,667 QPS** | Many times a normal day, and all for one event, so splitting the data by event doesn't spread it. |
| QPS from fans who keep refreshing | fans who come to a big sale ÷ time between refreshes = 1 million ÷ 30 | **33,333 QPS** | Even more than the arrivals. An answer to a fan who can't buy yet must be very cheap. |
| Peak QPS in a big sale | QPS from fans who arrive + QPS from fans who keep refreshing = 16,667 + 33,333 | **50,000 QPS** | After about five minutes, the last fans arrive while all the others refresh. This is the number to size for. |
| Holds tried per second when it opens | fans who come to a big sale × holds each fan tries first ÷ (time in which they arrive × 60) = 1 million × 1 ÷ (5 × 60) | **3,333 per second** | One database server could count these, but they compete for the same seats. This contention is the hard part: most holds must fail, and fail quickly. |
| Time until every seat is held | seats in a big sale ÷ tickets per booking ÷ holds tried per second when it opens = 50,000 ÷ 2 ÷ 3,333 | **7.5 seconds** | If nothing slows the fans down. Everyone who arrives later finds no free seat, until a hold ends without a payment. |
| Payments per second during the sale | seats in a big sale ÷ tickets per booking ÷ (how long a hold lasts × 60) = 50,000 ÷ 2 ÷ (10 × 60) | **41.67 per second** | All the holds are paid or given back within about ten minutes. It is more than on a normal day, but still small. |
| Fans for each possible booking | fans who come to a big sale × tickets per booking ÷ seats in a big sale = 1 million × 2 ÷ 50,000 | **40 fans** | Almost all fans will leave without a ticket, so tell them early that the seats are gone. |
| Storage for tickets | tickets sold per day × 365 × years to plan for × storage per ticket ÷ 1 billion = 1 million × 365 × 5 × 500 ÷ 1 billion | **912.5 GB** | It fits on one database server, so storage is not a reason to shard yet. |

**Compared with the real world**

- When Ticketmaster sold Taylor Swift's tour in November 2022, it counted 3.5 billion requests in total, four times its earlier peak. It sold over 2 million tickets in one day, and estimated that about 15% of interactions had issues. ([Ticketmaster: Taylor Swift, The Eras Tour onsale explained](https://business.ticketmaster.com/press-release/taylor-swift-the-eras-tour-onsale-explained/), November 2022)
- In the same statement, Ticketmaster says that a stadium show usually takes about an hour to sell. In our numbers, every seat is held within seconds, so how fast a sale goes is a design decision. ([Ticketmaster: Taylor Swift, The Eras Tour onsale explained](https://business.ticketmaster.com/press-release/taylor-swift-the-eras-tour-onsale-explained/), November 2022)
- BookMyShow said that 13 million fans tried to get tickets for two Coldplay shows in Mumbai in September 2024. Our 1 million fans is a much smaller sale. ([Pollstar: BookMyShow buckles under Coldplay onsale in India](https://news.pollstar.com/2024/09/26/bookmyshow-buckles-under-coldplay-onsale-in-india-as-13-million-try-to-secure-tickets/), September 2024)

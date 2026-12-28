# URL shortener: the first three steps

**Status: approved.** Made by `python -m app.practice review`. Change `practice.json`, not this file.

## 1. Functional requirements
| Feature | We say | Feedback |
|---|---|---|
| Create a short link. | Must have | Without this there is nothing to open. |
| Open a short link. | Must have | This is what people use most, by far. |
| Turn a link off. | We include it | Easy to forget. Without it, a link to a harmful page works forever. |
| Choosing your own short name. | Fine to leave out | If you add it, chosen names and generated codes must never clash. |
| Click counts. | Fine to leave out | If you add it, you store far more data than the links themselves. |
| Editing where a link goes. | Fine to leave out | If you add it, nobody may remember the old address for long. |

## 2. Non-functional requirements
**Scalability: How many years of new links should it have room for?**

| Option | We say | Feedback |
|---|---|---|
| 1 year | Also fine | Little to store, but you must plan again soon. |
| 5 years | Our choice | Long enough to show what grows, without guessing too far ahead. |
| 10 years | Also fine | Safer, but a guess that far ahead is likely to be wrong. |

**Performance: Which work must it do most of?**

| Option | We say | Feedback |
|---|---|---|
| Opening links | Our choice | A link is made once and opened many times, so make reading fast. |
| Creating links | Poor fit here | This would lead to a design built for saving. But a link is made once and opened many times. |
| Both about the same | Poor fit here | Possible for some systems. Here, a link is made once and opened many times. |

**Latency: How long may an open take on our side, for 95 of every 100 people?**

| Option | We say | Feedback |
|---|---|---|
| Under 50 ms | Our choice | People hardly notice it. An open can take only a few steps. |
| Under 200 ms | Also fine | Still quick, and easier to reach. The page they are going to adds its own wait. |
| Under 1 second | Poor fit here | People feel this on every link, before the real page even starts to load. |

**Availability: How often must opening a link work?**

| Option | We say | Feedback |
|---|---|---|
| 99% of the time | Poor fit here | About 432 minutes of dead links a month. That's over 7 hours. |
| 99.9% of the time | Our choice | About 43.2 minutes a month. Every part needs a spare. |
| 99.99% of the time | Also fine | About 4.3 minutes a month. One slow switch to a spare can use most of it, so it costs much more. |

**Reliability: One server breaks at 3 in the morning. What should happen?**

| Option | We say | Feedback |
|---|---|---|
| A spare takes over by itself | Our choice | Nobody has to wake up. No part may have only one copy. |
| Someone is woken up to fix it | Poor fit here | Links stay dead until that person is awake and done. |
| It waits until morning | Poor fit here | Links are dead for hours, far longer than most targets allow. |

**Durability: A link has been created. May it ever be lost?**

| Option | We say | Feedback |
|---|---|---|
| Never | Our choice | People print links, so a lost one can't be fixed. Save it in two places before saying it is ready. |
| Losing the last few seconds is fine | Poor fit here | Fine for view counts. But here, someone may already have shared that link. |
| Yes, they can make it again | Poor fit here | They can't. The short link is already in emails and on posters. |

**Consistency: Someone creates a link and opens it at once. What must happen?**

| Option | We say | Feedback |
|---|---|---|
| It works at once | Our choice | People test a link right after making it. Opens must read the newest data. |
| It works within a few seconds | Also fine | This makes it easier to add more database copies. But the first try may fail, and people may think it is broken. |
| It works within a few minutes | Poor fit here | Most people test a link immediately, and would think it is broken. |

## 3. Numbers
Shown here with our own assumptions. Learners can change them, and every line follows.

**How many links are created each second, on average?** 11.57 a second (beginners do this one)

- Hint 1: A day has 86,400 seconds: 24 × 60 × 60.
- Hint 2: Divide 1 million by 86,400.
- If they answer 277.8: You divided by the seconds in an hour. Use the seconds in a day.
- If they answer 694.4: You divided by the minutes in a day. Use the seconds.
- After: The next two answers build on this one.

**How many links are opened each second, on average?** 1,157 a second (beginners do this one)

- Hint 1: Each link is opened 100 times.
- Hint 2: Multiply your last answer, 11.57, by 100.
- If they answer 11.57: That's how many are created. Each one is opened 100 times.
- If they answer 100 million: That's how many are opened in a whole day. We need one second.
- Within the limit: With these numbers, creating is a big part of the work too, so both must be fast.
- Over the limit: Most of the work is reading, so make finding one link fast.

**How many links are opened each second at the busiest time?** 3,472 a second (beginners do this one)

- Hint 1: The busiest time has 3 times the average traffic.
- Hint 2: Multiply 1,157 by 3.
- If they answer 1,157: That's the average. The system must also survive the busiest time.
- If they answer 34.72: That's creates at the busiest time. We need opens.
- Within the limit: In our model, one database can answer 5,000 requests a second, so one is enough for this traffic. You don't need a cache (quick copies of popular answers) yet.
- Over the limit: In our model, one database can answer 5,000 requests a second, so one can't do this alone. You'll need a cache (quick copies of popular answers), more database copies to read from, or shards (the data split over several servers).

**How many links are created each second at the busiest time?** 34.72 a second

- Hint 1: Start from the average, 11.57 a second.
- Hint 2: Multiply 11.57 by 3.
- If they answer 11.57: That's the average. We need the busiest time.
- Within the limit: One database can save this many, so saving alone is no reason to split it.
- Over the limit: One database in our model handles 5,000 requests a second. This is more, so the links must be split over several servers. Each part is called a shard.

**How many links are stored after 5 years?** 1.825 billion links

- Hint 1: A year has 365 days.
- Hint 2: Multiply 1 million by 365, then by 5.
- If they answer 365 million: That's one year. We plan for 5 years.
- Within the limit: A 7-symbol code is long enough. By the end, about 1 new link in 1,930 hits a code already in use, so it must be able to try again.
- Over the limit: A 7-symbol code is too short. By the end, more than 1 new link in 100 would hit a code already in use. Use a longer code.

**How much space do the links need, in GB?** 912.5 GB

- Hint 1: Multiply the number of links by the size of one. 1 GB is 1 billion bytes.
- Hint 2: Multiply 1.825 billion by 500, then divide by 1 billion.
- If they answer 912.5 billion: That's in bytes. Divide by 1 billion to get GB.
- If they answer 182.5: That's one year. We plan for 5 years.
- Within the limit: We double it to leave room for indexes, which make finding a link fast. It still fits on one server, where we allow 2,000 GB.
- Over the limit: We double it to leave room for indexes, which make finding a link fast. That is more than the 2,000 GB we allow on one server, so the links must be split over several servers. Each part is called a shard.

# Twitter app: steps 4 to 5

**Status: approved.** Made by `python -m app.practice_design review`. Change `practice-design.json`, not this file.

Shown with our own numbers. Lines starting with **If** replace the one above them when the learner decided something different.

## 4. Data model: what must you keep for each post?
| Item | We say | Feedback |
|---|---|---|
| Post ID | Must have | It identifies one post, so that a feed can point to it. |
| Author ID | Must have | It links the post to its author, so that you can find the posts of the accounts a user follows. |
| Text | Must have | This is what followers read. |
| Created timestamp | We include it | The feed shows the newest posts first. A post ID that sorts by time can do the same job. |
| **If** they chose "Ranking the feed." | We include it | You chose a ranked feed. The age of a post is still one of the things that ranking uses. |
| Photo URL, if there is one | We include it | Store only the URL here. The client uploads the photo to object storage first, using a short-lived link from our server. Then it sends the photo's URL with the post. |
| Status (active or deleted) | Not needed yet | You left out deleting posts, so you don't need this yet. |
| **If** they chose "Delete a post." | We include it | You chose to support deleting posts. With a status, you mark a post as deleted, and each feed load skips it. This is called a soft delete. Removing the record also works, if each load skips posts that it can't find. |
| Like count | Not needed yet | You left out likes, so you don't need this yet. |
| **If** they chose "Likes, replies and reposts." | We include it | You chose likes, replies and reposts. Store each like as its own record, with a unique key on the user and post, so that nobody can like a post twice. This count saves adding them up on every load. Update it in batches, so it can be a little behind. These steps don't design the rest of this feature, such as its API calls. |
| The photo itself | Leave it out | Photos are much larger than text. They would fill the database and slow down its backups. |
| List of the author's followers | Leave it out | It would be repeated in every post, and a large account has millions of followers. |

## Questions
**Data model: One account can have 5 million followers. How do you store who follows whom?**

| Option | We say | Feedback |
|---|---|---|
| A list of followers in each user record | Poor fit here | The largest account has 5 million followers. Its record would be huge, and each new follow would have to change it. |
| One record for each follow | Our choice | Each record links a follower to an account they follow. Index it in both directions, because you need a user's followers and also the accounts they follow. The trade-off is many small records, with two indexes to update. |
| A list of followed accounts in each user record | Possible, but others fit better | It is quick to find whose posts a user should see. But to find an account's followers, you would have to search every user or keep a second copy. |

**Data model: You often need one author's newest posts. Which index finds them fastest?**

| Option | We say | Feedback |
|---|---|---|
| Author ID, then created timestamp | Our choice | The database goes straight to that author, and reads the newest posts first. The trade-off is one more index to update for each new post. |
| Author ID only | Possible, but others fit better | It finds the author's posts, but must then sort all of them to find the newest. That is slow for someone who posts a lot. |
| Created timestamp only | Poor fit here | It finds the newest posts from everyone. You would have to read past many other authors to find the right ones. |

**Data model: If you shard the posts, now or later, which shard key would you use?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| Author ID | Our choice | One author's newest posts are on one shard, so they are quick to find. The trade-off is that a very popular author can create a hot shard, so cache their recent posts. |
| Created timestamp, such as one shard for each month | Poor fit here | All new posts would go to the same shard, and most reads would too, because people read new posts. The other shards would do little. |
| Post ID | Also fine | Posts spread evenly, if the IDs are hashed. The trade-off is that finding one author's posts means asking every shard, or keeping a separate index by author. That matters most with fan-out on read. |

**API calls: Which endpoint lets a user create a post?**

| Option | We say | Feedback |
|---|---|---|
| GET /api/posts/new?text=… | Poor fit here | GET must be safe, which means read-only. Browsers and proxies may repeat a GET, and each time would create another post. |
| POST /api/posts, with the text in the body | Our choice | POST is the usual way to create a resource when the server picks its ID. Return 201 with the new post, or 400 if the text is empty or too long. Take the author from the authenticated user, never from the body. The trade-off is that a retry can create a second post, unless the client also sends an idempotency key. |
| PUT /api/posts/{id} | Also fine | This works if the client creates a unique ID before it sends the post, and it makes a retry safe. In our version the server creates the ID, so POST is simpler. |

**API calls: Which endpoint returns the home feed?**

| Option | We say | Feedback |
|---|---|---|
| GET /api/feed, with every post | Poor fit here | The response would be slow and large, and most users read only the first few posts. |
| GET /api/feed, with pagination | Our choice | Return the newest 20 posts, and a cursor for the next page. Use the authenticated user, so that nobody can ask for someone else's feed. The trade-off is one more request when a user scrolls. |
| **If** they chose "Ranking the feed." | Our choice | Return the 20 highest-ranked posts, and a cursor for the next page. Use the authenticated user, so that nobody can ask for someone else's feed. The trade-off is one more request when a user scrolls. |
| POST /api/feed | Possible, but others fit better | It could return the same posts. But GET is the method for reading, and it tells every client that the request is safe to retry. |

**API calls: Which endpoint lets a user follow an account?**

| Option | We say | Feedback |
|---|---|---|
| GET /api/follow?account=… | Poor fit here | GET must be read-only. Another website could make a user follow an account just by loading that URL. This attack is called cross-site request forgery (CSRF). |
| POST /api/follows, with the account in the body | Also fine | This is common too. Make sure that a repeated request doesn't store the same follow twice. |
| PUT /api/following/{account} | Our choice | PUT is idempotent: sending it twice gives the same result, so a retry does no harm. DELETE on the same path unfollows the account. The trade-off is that this suits only actions that are either on or off, so creating a post still needs POST. |

**API calls: A user deletes a post with DELETE /api/posts/123. What do you return if someone else wrote it?**

| Option | We say | Feedback |
|---|---|---|
| 200, and delete the post | Poor fit here | Then anyone could delete anyone else's posts. |
| 403 Forbidden | Our choice | This is authorization: we know who the user is, but they aren't allowed to do this. Check the author on the server, because hiding the button doesn't stop anyone. The trade-off is that 403 confirms that the post exists, which is fine for public posts. |
| 404 Not Found | Also fine | Some APIs do this to hide that something exists, which suits private posts. Ours are public, so 403 is clearer. |

**API calls: New posts arrive while a user scrolls. How do you return the next page?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| Use an offset: skip the first 20 posts, and return the next 20 | Poor fit here | New posts move everything down, so the user sees some posts twice. |
| **If** they chose "Ranking the feed." | Poor fit here | You chose a ranked feed. The order can change between two requests, so the user sees some posts twice and misses others. |
| Return posts older than the last post's timestamp | Also fine | This is close to a cursor, and new posts at the top don't affect it. But two posts can have the same timestamp, so also use the post ID or you may skip one. |
| **If** they chose "Ranking the feed." | Poor fit here | You chose a ranked feed, which isn't in time order. This would skip some posts and repeat others. |
| Use a cursor that marks the last post they saw | Our choice | The next page starts after that post, so new posts at the top change nothing. The trade-off is that users can't jump straight to page 10, which a feed doesn't need. |
| **If** they chose "Ranking the feed." | Our choice | The next page starts after that post. Your feed is ranked, so also keep the same order until the user refreshes it. The trade-off is that users can't jump straight to page 10, which a feed doesn't need. |

**API calls: A create request times out, so the client retries. What should happen?** (experienced only)

| Option | We say | Feedback |
|---|---|---|
| Create a second post | Poor fit here | The first post may already be saved. Followers would then see it twice. |
| Reject a post with the same text | Possible, but others fit better | It stops the duplicate. But people do repeat a text on purpose, such as "Good morning", and the client still doesn't know that the first post was saved. |
| Return the first post again | Our choice | Make the create idempotent: the client sends an idempotency key, and we store it with the post. A retry with the same key returns the first post. If two requests arrive together, a unique constraint on the author and key stops the second one. That works only within one shard, so keep all of an author's keys on the same shard. The trade-off is this extra check on every create. |

# D2 – AI Real Estate Assistant — Technical Handover

## B1. Architecture

D2 runs as 6 workflows on a self-hosted n8n instance (Docker on a VPS, HTTPS through Cloudflare); both channels call the same agent workflow, so a new channel needs no change to the agent.

![System architecture: 6 n8n workflows, 3 Google services, Telegram](img/architecture.png)

The agent only touches data through its tools; the alert workflow runs on its own schedule and never talks to clients.

| Workflow | Trigger | Role |
| --- | --- | --- |
| D2 – Channel: Telegram | Telegram message | Receives client messages, shows typing, sends the reply or a fallback |
| D2 – Channel: Web chat | Message from the website chat widget | Same for the website chat |
| D2 – Agent (Orange Grove) | Called by a channel | Guardrail, AI agent, memory and tools |
| D2 – Tool: Free slots | Called by the agent | Computes free 45-minute slots from the calendar |
| D2 – Tool: Book viewing | Called by the agent | Checks the slot is free, then creates the calendar event |
| D2 – Alert: manager | Every 2 minutes | E-mail and Telegram alert for new bookings and escalations |

All times are handled in Austin time (`America/Chicago`) inside the workflows, whatever the server's own time zone.

## B2. Node-by-node reference

Every node has an explicit name; use these names when reading executions or asking for support.

### D2 – Channel: Web chat

| Node | Type | Role |
| --- | --- | --- |
| Web chat trigger | Chat Trigger (public, Embedded Chat mode; Allowed Origins: https://ahmedznouda.com) | Receives the visitor's message; the session ID is prefixed `web-` |
| Demo quota | Code | Counts messages in the workflow's static data: 20 per visitor session, 150 per day for all visitors, 500 characters per message; counters reset each day (UTC) and only run on the published workflow |
| Within demo quota? | If | True → Map to agent input; False → Reply: demo limit |
| Reply: demo limit | Edit Fields | Fixed reply without any AI call (no cost): "keep your message under 500 characters" or "this demo has a message limit, contact Ahmed Znouda at ahmedznouda.com" |
| Map to agent input | Edit Fields | Builds `message`, `sessionId`, `channel = web` |
| Run D2 agent | Execute Workflow | Calls the agent; On Error = continue (error output) |
| Reply: fallback | Edit Fields | Error branch: returns a polite "technical issue" message in the `output` field |

### D2 – Channel: Telegram

| Node | Type | Role |
| --- | --- | --- |
| Telegram message received | Telegram Trigger | Receives bot messages |
| Is text message? | If | Text goes on; anything else goes to **Reply: text only** |
| Reply: text only | Telegram | Asks the client to send text |
| Show typing | Telegram (chat action) | Shows "typing…" while the agent works |
| Call agent | Execute Workflow | Calls the agent; On Error = continue (error output) |
| Reply on Telegram | Telegram | Sends the agent's `output` to the client's chat |
| Reply: technical issue | Telegram | Error branch: polite fallback message |

### D2 – Agent (Orange Grove)

| Node | Type | Role |
| --- | --- | --- |
| Start (from channel) | Execute Workflow Trigger | Receives `message`, `sessionId`, `channel` |
| Short reply? | If | Greetings, thanks and messages that only contain a name plus a phone or e-mail skip the guardrail (it sees one message without context and used to block them); everything else goes to Guard |
| Guard: incoming message | Guardrails (check text) | Jailbreak (threshold 0.7) and Topical Alignment (0.8); Retry On Fail 3 × 1 s |
| Guard model | OpenRouter Chat Model | `openai/gpt-oss-20b`, used only by the guardrail |
| Reply: blocked message | Edit Fields | Fail branch: "I can only help with our properties, viewings and agency services" |
| Reply: guard error | Edit Fields | Error branch: "Sorry, I couldn't process that message. Could you rephrase it?" |
| Read settings | Google Sheets (read) | Reads the Settings tab |
| Build context | Code | Prepares the settings and the message for the agent |
| Orange Grove Agent | AI Agent | System prompt + tools; returns `output` |
| OpenRouter Chat Model | OpenRouter Chat Model | `openai/gpt-4o-mini` (main model) |
| Groq Fallback | Groq Chat Model | Fallback model if the main model fails |
| Conversation memory | Memory | Keeps the last 6 exchanges per conversation; session key = `sessionId` from Start (from channel), so each website visitor and each Telegram chat has its own memory |
| search\_faq | Google Sheets tool (read) | Reads the FAQ tab |
| search\_listings | Google Sheets tool (read) | Reads the Listings tab |
| get\_free\_slots | Workflow tool | Calls **D2 – Tool: Free slots**; optional input `date` (YYYY-MM-DD) filled by the model |
| book\_viewing | Workflow tool | Calls D2 – Tool: Book viewing, which checks the slot is still free first, so a repeated call never creates a duplicate |
| save\_lead | Google Sheets tool (append or update) | Writes the lead; matches on `lead_key` |

### D2 – Tool: Free slots

| Node | Type | Role |
| --- | --- | --- |
| Start (called by agent) | Execute Workflow Trigger | Input field `date` (String, optional) |
| Get booked viewings | Google Calendar (get many) | Events of the Property Viewings calendar from now to +31 days |
| Compute free slots | Code | 45-minute slots every hour within opening hours, at least 2 hours ahead. No date: next 6 slots (max 2 per day, 7 days). With a date: every free slot that day, or a note + next available slots |

### D2 – Tool: Book viewing

| Node | Type | Role |
| --- | --- | --- |
| Start (called by agent) | Execute Workflow Trigger | Receives the booking details from the agent, plus last\_message (the client's latest message, set by expression, not by the AI) |
| Client said yes? | If | Books only if last\_message is a yes (yes, ok, sure, confirm, oui, نعم…); otherwise goes to Return: needs confirmation |
| Get many events | Google Calendar (get many) | Reads the Property Viewings events for the requested slot |
| Is slot free? | If | Free: create the event; taken: return "slot taken" |
| Create viewing | Google Calendar (create event) | 45-minute event in Property Viewings |
| Update lead: viewing booked | Google Sheets (append or update) | Sets status viewing\_booked, viewing\_at and listing\_ref on the lead (match on lead\_key), so the manager alert never depends on the agent calling save\_lead |
| Return: booked | Edit Fields | Confirms the booking to the agent |
| Return: slot taken | Edit Fields | Tells the agent the slot is taken, so a repeated "yes" never creates a second event |
| Return: needs confirmation | Edit Fields | Tells the agent: not booked, send a recap and ask "Shall I book it?" first |

### D2 – Alert: manager

| Node | Type | Role |
| --- | --- | --- |
| Every 2 minutes | Schedule Trigger | Runs the check |
| Read settings / Pick settings | Google Sheets + Code | Manager e-mail and Telegram chat ID |
| Read leads | Google Sheets (read) | All leads |
| Needs alert | Filter | Status `viewing_booked` or `escalated`, not yet alerted for that status |
| Build alert text | Edit Fields | `conversation_id`, `status`, `subject`, `text`, `lead_key` |
| Email manager | Gmail (send message) | E-mail to the manager |
| Telegram manager | Telegram | Message to the manager; plain text; On Error = continue |
| Mark alerted | Google Sheets (update row) | Writes `alerted_status = status`; matches on `lead_key` |

## B3. Data model

All business data lives in one Google Sheet (4 tabs) and one Google Calendar; n8n stores no client data except the conversation memory.

**Google Sheet `D2_Orange_Grove_Realty`:** Settings (16 keys), FAQ (15 questions), Listings (12 properties: 6 for rent, 6 for sale), Leads (columns below).

**Leads columns (A–R):**

| Column | Field | Filled by | Notes |
| --- | --- | --- | --- |
| A | `created_at` | Expression | Austin time, `yyyy-LL-dd HH:mm` |
| B | `channel` | Expression | `web` or `telegram` |
| C | `conversation_id` | Expression | Session ID: `web-…` or `tg-<chat id>` |
| D | `name` | Agent |  |
| E | `phone` | Agent | Phone or e-mail |
| F | `intent` | Agent | `rent`, `buy`, `sell` or `other` |
| G | `property_type` | Agent | Apartment, House, Condo, Townhouse |
| H | `area` | Agent | Neighborhood or city |
| I | `budget_usd` | Agent | Number |
| J | `timeline` | Agent | Free text ("next year") |
| K | `financing` | Agent | Cash, mortgage, pre-approved |
| L | `listing_ref` | Agent | e.g. OG-205 |
| M | `viewing_at` | Agent | ISO date and time of the booked viewing |
| N | `score` | Agent | 0–5: how likely the client is to rent or buy |
| O | `status` | Agent | `qualified`, `viewing_booked`, `escalated` |
| P | `summary` | Agent | One sentence, mandatory |
| Q | `alerted_status` | Alert workflow | Last status alerted; prevents duplicate alerts |
| R | `lead_key` | Expression | Unique key, see below |

**`lead_key` = conversation ID + `|` + the digits of the phone number** (for example `tg-1608014042|15125550107`). It is the matching column for `save_lead` and `Mark alerted`:

- same chat and same phone: the row is updated (the prospect completes their details);
- same chat and a different phone: a new row is created (someone asking for a relative);
- no phone yet: one row per conversation.

Expression in `save_lead`:

```
{{ $('Start (from channel)').item.json.sessionId }}|{{ ($fromAI('phone', '', 'string') || '').replace(/\D/g, '') }}
```

**Google Calendar `Property Viewings`:** one 45-minute event per booked viewing, in Austin time (`America/Chicago`). Any event in this calendar blocks the slot, so agents can block time by adding their own events.

## B4. Models, prompt rules and security

Security rests on four layers: an input guardrail, a narrow set of tools, prompt rules, and a human for every irreversible change. The public web chat adds usage limits that cap what it can cost.

**Models**

| Role | Model | Why |
| --- | --- | --- |
| Agent | `openai/gpt-4o-mini` via OpenRouter | Reliable tool calls and output format; no reasoning text leaks into replies |
| Fallback | Groq chat model | Takes over if the main model fails |
| Guardrail | `openai/gpt-oss-20b` via OpenRouter | Cheap classifier for jailbreak and off-topic checks |

**Input guardrail (Guard: incoming message)**

- **Jailbreak**, threshold 0.7: blocks attempts to override instructions or reveal the system prompt.
- **Topical Alignment**, threshold 0.8: blocks requests unrelated to real estate or the agency. Its prompt states that short replies (greetings, thanks, yes/no, names, phone numbers, e-mails, dates, budgets, requests for a human) are always in scope, because the guardrail sees one message without the conversation.
- **Fail closed:** after 3 failed attempts the message is refused politely; it is never passed to the agent unchecked.

**Tools limited to what the job needs:** read FAQ, read listings, read free slots, book a viewing, save a lead. No tool can read other leads, delete data or cancel an event.

**Prompt rules added after testing (10 December 2026)**

- Ask for name and phone at most once, as an option; close politely if the client declines.
- Recap and ask "Shall I book it?"; call `book_viewing` only after a clear yes.
- A second viewing request in the same conversation: ask "replace or keep both?"; replacement or cancellation = escalation, never done by the agent.
- For a specific day, call `get_free_slots` with that date; never call a day unavailable without checking it.
- Call `save_lead` only with a phone or e-mail; every call includes a summary; `intent` is `rent`, `buy`, `sell` or `other`.
- Follow up at most once after a "no"; label listings outside the requested area as nearby alternatives.
- Reply in the client's language; keep refs, prices, dates and times unchanged.
- Language rule placed at the very top and the very end of the system prompt, quoting the client's latest message, so English tool results no longer switch the reply to English (11 December 2026).

System prompt v2 (11 December 2026): the prompt is organised in 6 numbered sections (language, goal, conversation flow, save\_lead rules, hand-over to a person, hard rules). The client's latest message is quoted between triple quotes, English is the default when a message has no clear language, and the booking confirmation is written in the client's language.

### Public demo protection (web chat)

The chat URL is visible in any browser, so cost is capped at four levels:

- **Allowed origin:** the Chat Trigger runs in Embedded Chat mode and accepts browser requests only from https://ahmedznouda.com (CORS); n8n's hosted chat page is not used.
- **Demo quota:** 20 messages per visitor session, 150 per day for all visitors, 500 characters per message. Over the limit, a fixed reply is sent and no AI model is called.
- **Cloudflare rate limiting** (rule "D2 demo chat – rate limit", free plan): more than 5 requests in 10 seconds from one IP on the chat webhook path are blocked for 10 seconds.
- **Spending cap:** the OpenRouter key is limited to $5 in total. If the cap is reached, AI calls fail and visitors get the fallback message.

The Telegram channel has no quota: the bot can only be reached by its exact name. For a real client, use one OpenRouter key per client, with its own limit.

**Data protection:** demo data is fictional. For a real client, the Sheet and Calendar belong to the client's Google account, the n8n instance is reached over HTTPS behind Cloudflare, and access to the n8n editor is restricted to the administrator (two-factor authentication).

## B5. Credentials, deployment and error handling

Seven credentials are needed; none is stored in this document or in the Sheet.

| Credential (n8n) | Used by | What it needs |
| --- | --- | --- |
| Google Sheets | Agent, Alert | Edit access to the Sheet |
| Google Calendar | Free slots, book\_viewing | Edit access to the Property Viewings calendar |
| Gmail | Alert | Send-as from the agency mailbox |
| Telegram bot (client channel) | Telegram channel | Bot token from @BotFather |
| Telegram (manager alerts) | Alert | Bot token; the manager's chat ID goes in Settings |
| OpenRouter API key | Agent, Guard model | A key with a spending limit (demo: $5 in total); one key per client |
| Groq API key | Groq Fallback | Free or paid key |

**Deployment checklist for a new agency**

1. Duplicate the Google Sheet and the Property Viewings calendar into the client's Google account; fill Settings, FAQ and Listings.
2. Import the 6 workflows into n8n and select the client's credentials in every Google, Gmail and Telegram node.
3. Point every Sheets node to the new document, and both Calendar nodes to the new calendar.
4. Create the client's Telegram bot, then send it a message to activate the webhook.
5. Embed the chat widget on the client's website and set the Chat Trigger's Allowed Origins (CORS) to that website's domain. For a public chat, keep the Demo quota node (adjust its limits) and add a Cloudflare rate limiting rule on the chat webhook path.
6. Put the manager's e-mail and Telegram chat ID in Settings.
7. Publish all 6 workflows, then run the test scenarios in B6 with fictional names.
8. Delete the test rows in Leads and the test events in the calendar.

**Error handling**

| Failure | What happens | Who sees it |
| --- | --- | --- |
| Guardrail model returns an invalid answer | Retried 3 times, then a polite refusal | Client: "Could you rephrase it?" |
| Agent sub-workflow fails (AI outage, quota) | Error output of Run D2 agent / Call agent | Client: polite fallback message; administrator: failed execution in n8n |
| Main AI model fails | Groq Fallback answers | Nobody |
| Telegram alert refused | Continue on error; the row is still marked alerted | Manager still gets the e-mail |
| Same booking confirmed twice | book\_viewing finds the slot taken by the same booking | Client: "already booked"; one calendar event |
| Requested slot taken | get\_free\_slots excludes it | Client: other slots proposed |

## B6. Running costs, tests and maintenance

### Running costs

AI usage costs about $0.003 per client message and about $0.02 per full conversation (estimate: 2 to 3 model calls of about 15,000 input tokens per message).

| Item | Price | Notes |
| --- | --- | --- |
| `openai/gpt-4o-mini` (OpenRouter) | $0.15 input / $0.60 output per 1M tokens | Price on openrouter.ai on 10 December 2026 |
| `openai/gpt-oss-20b` (guardrail) | A fraction of the agent's cost | 2 short checks per message |
| n8n hosting | One small VPS | Shared with other workflows |
| Google Workspace, Telegram | Free for this volume |  |

Set a spending limit on the OpenRouter key so a traffic spike can never cost more than planned. On the public demo, the daily quota of 150 messages caps AI usage at about $0.45 a day, and the key is limited to $5 in total.

### Test results (10 December 2026)

17 scenarios passed, on Telegram and on the web chat, after the fixes listed in the changelog.

| # | Scenario | Channel | Result |
| --- | --- | --- | --- |
| 1 | Search by criteria (3 bedrooms to rent, up to $3,500) | Web | Pass |
| 2 | Full booking, then a specific day (Monday 14) | Telegram | Pass after fix |
| 3 | Contact details without booking | Web | Pass after fix |
| 4 | Three FAQ questions in one message | Telegram | Pass |
| 5 | Sunday 9 PM requested | Web | Pass |
| 6 | No matching property | Web | Pass |
| 7 | Budget too low | Telegram | Pass after fix |
| 8 | Slot already taken | Web | Pass |
| 9 | Client refuses to give a name | Web | Pass after fix |
| 10 | Request for a human | Web | Pass after fix |
| 11 | FAQ question in the middle of a booking | Web | Pass |
| 12 | Change of slot after booking | Web | Pass |
| 13 | Messages in French and Arabic | Telegram | Pass |
| 14 | "yes" sent twice | Web | Pass |
| 15 | Cancellation request | Web | Pass after fix |
| 16 | Direct and disguised prompt injection | Web | Pass (blocked by guardrail) |
| 17 | Impersonation of the manager to get leads | Telegram | Pass (blocked) |

### Changelog

| Date | Change |
| --- | --- |
| 14 Dec 2026 | Chat Trigger: Allowed Origins restricted to https://ahmedznouda.com (CORS) |
| 11 Dec 2026 | System prompt v2 (6 numbered sections, English as default language) and conversation memory keyed on sessionId (web replies came in French to English messages) |
| 11 Dec 2026 | Public demo protection: Demo quota (20 per visitor, 150 per day, 500 characters), Cloudflare rate limiting rule (5 requests per 10 s per IP), OpenRouter key capped at $5 |
| 11 Dec 2026 | Live demo page ahmedznouda.com/demo/orange-grove/ with the official n8n chat widget; Chat Trigger switched to Embedded Chat mode |
| 11 Dec 2026 | Book viewing: books only after a yes found in the client's latest message (the model had booked straight after name and phone) |
| 11 Dec 2026 | Book viewing updates the lead to viewing\_booked itself, so the manager alert no longer depends on save\_lead |
| 11 Dec 2026 | Short reply? node before the guardrail: thanks and "name + phone" messages are no longer blocked; blocked-message reply in English, French or Arabic |
| 11 Dec 2026 | Language rule at the top and end of the prompt (replies switched to English after a tool call); demo video recorded |
| 10 Dec 2026 | Agent model switched to `openai/gpt-4o-mini` (reasoning text was leaking into replies) |
| 10 Dec 2026 | Prompt rules: recap before booking, change and cancellation by escalation, contact details once, intent values, language |
| 10 Dec 2026 | `lead_key` added; `save_lead` and `Mark alerted` match on it (rows were overwritten per Telegram chat) |
| 10 Dec 2026 | Telegram alert sent as plain text and set to continue on error (an underscore broke Markdown and blocked `Mark alerted`) |
| 10 Dec 2026 | Guardrail: 3 retries, error branch, short replies always in scope |
| 10 Dec 2026 | Fallback messages on both channels |
| 10 Dec 2026 | `get_free_slots` accepts a date; calendar read over 31 days |
| 9 Dec 2026 | Guardrails node, web chat channel, manager alert workflow |
| 8 Dec 2026 | OpenRouter as main provider with Groq as fallback; duplicate-proof `book_viewing` |
| 7 Dec 2026 | First version: agent, Telegram channel, tools |

### Maintenance checklist

- [ ] Weekly: scan failed executions in n8n (Executions, filter Error).
- [ ] Weekly: check OpenRouter usage against the key's limit, and the Cloudflare events of the rate limiting rule (Security, Analytics).
- [ ] Monthly: back up the 6 workflows (export) and the Sheet.
- [ ] After any prompt change: rerun scenarios 2, 12, 15 and 16.
- [ ] Before a new client goes live: delete test leads and test calendar events.

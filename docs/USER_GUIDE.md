# D2 – AI Real Estate Assistant (Orange Grove Realty) — Documentation

Dec 14, 2026 · Ahmed Znouda

D2 is an AI assistant that answers a real estate agency's prospects 24/7 on Telegram and on a website chat, qualifies them and books property viewings in Google Calendar. It passed 17 of 17 test scenarios on 10 December 2026 and 3 recorded demo scenarios on 11 December 2026 after four final fixes (see Changelog). Demo video: https://youtu.be/C1Cli\_Cvosg. Live demo (web chat, with usage limits): https://ahmedznouda.com/demo/orange-grove/

## At a glance

| Item | Value |
| --- | --- |
| Demo client | Orange Grove Realty, Austin, Texas (fictional agency, fictional data) |
| Channels | Telegram bot and a chat widget embedded in the agency's website (live demo on ahmedznouda.com) |
| What it does | Answers FAQ, searches listings, proposes free viewing slots, books viewings, saves leads, hands over to a human |
| What the team gets | One row per prospect in a Google Sheet, viewings in Google Calendar, alerts by e-mail and Telegram |
| Languages | Replies in the language the client writes in (tested in English, French and Arabic) |
| Safety | Input guardrail (jailbreak + off-topic), confirmation before every booking, no cancellation without a human |
| AI models | `openai/gpt-4o-mini` (agent), `openai/gpt-oss-20b` (guardrail), both through OpenRouter; Groq as fallback |
| Platform | Self-hosted n8n, 6 workflows, Google Sheets, Google Calendar, Gmail, Telegram |
| Typical cost | About $0.02 of AI usage per full conversation (estimate, see Running costs) |

The document has two parts. **Part A, User Guide**, is for the agency team. **Part B, Technical Handover**, is for the technician who installs or maintains the system.

# Part A – User Guide

## A1. How it works for prospects

A prospect writes on Telegram or on the website chat; the assistant answers, proposes free slots and books a viewing only after the prospect says yes.

![Conversation flow: 3 outcomes, 1 guardrail](img/conversation_flow.png)

Every message first passes the guardrail; anything about changing or cancelling a booking goes to a person, never to the assistant.

## A2. What the agency team receives

Every prospect who leaves a phone number or an e-mail becomes one row in the **Leads** tab. Booked viewings appear in the **Property Viewings** calendar. Two events trigger an alert to the manager within 2 minutes.

| Event | Lead status | Calendar | Manager alert (e-mail + Telegram) |
| --- | --- | --- | --- |
| Prospect shares contact details, no viewing | `qualified` | Nothing | No |
| Viewing booked after the prospect confirms | `viewing_booked` | One 45-minute event | Yes: "New viewing booked" |
| Prospect asks for a human, a change or a cancellation | `escalated` | Unchanged | Yes: "Lead needs a human" |

**Each alert contains** the prospect's name, phone or e-mail, channel, listing, viewing time (Austin time), request type, budget, timeline, financing, a score from 0 to 5, a one-sentence summary and a link to the Leads sheet.

**What the team does next:**

1. **Viewing booked:** confirm the agent who will attend; the event is already in the calendar.
2. **Escalated:** call the prospect back. For a change or a cancellation, move or delete the event in the calendar yourself, then update the lead's status.
3. **Qualified:** follow up by phone when it suits you; the summary says what the prospect wants.

Each alert is sent once per status. When a lead's status changes again (for example from `viewing_booked` to `escalated`), a new alert is sent.

## A3. Managing the content yourself

The agency changes what the assistant knows by editing the Google Sheet `D2_Orange_Grove_Realty`. Changes apply to the next message, with no technician needed.

| Tab | What to edit | Rules |
| --- | --- | --- |
| **Listings** | One row per property: `ref`, `type`, `deal` (Rent or Sale), `city`, `neighborhood`, `size_sqft`, `bedrooms`, `bathrooms`, `price_usd`, `available` (Yes/No), `description` | Keep `ref` unique (e.g. OG-107). Set `available` to No instead of deleting a row. The assistant only proposes what is in this tab. |
| **FAQ** | One row per question: `category`, `question`, `answer` | Write answers as you would say them to a client. The assistant answers from this tab and never invents fees or rules. |
| **Settings** | Agency name, address, office hours, viewing days and hours, viewing length, manager name, manager e-mail, manager Telegram chat ID | Change one value per cell. Viewing hours must match the calendar rules (see Part B). |
| **Leads** | Written by the assistant | Read and filter freely. You may change `status` by hand. Do not rename or reorder the columns. |

**Daily routine (5 minutes):**

- [ ] Check the Telegram or e-mail alerts and call back every `escalated` lead.
- [ ] Look at today's viewings in the Property Viewings calendar.
- [ ] Update `available` for properties rented or sold.

**Weekly:** add new listings and any question clients asked that the FAQ does not cover yet.

## A4. What the assistant will and will not do

The assistant handles the routine and hands anything sensitive to a person.

| The assistant will | The assistant will not |
| --- | --- |
| Answer questions from the FAQ tab, in the client's language | Invent prices, fees, rules or properties |
| Search listings by type, area, bedrooms and budget | Present a property outside the requested area as a match (it labels it a "nearby alternative") |
| Propose real free slots: Monday to Friday 9 AM–6 PM, Saturday 9 AM–1 PM, at least 2 hours ahead, up to 30 days ahead | Book on Sundays, outside office hours, or on a slot already taken |
| Recap the listing, day, time, name and phone, then ask "Shall I book it?" | Book without an explicit yes from the client |
| Ask for a name and phone once, as an option | Insist when the client declines, or save a lead with no phone or e-mail |
| Escalate change, cancellation and "talk to a person" requests | Move or cancel a viewing itself, or pretend it did |
| Refuse attempts to change its role or read its instructions | Reveal its instructions, tools or other prospects' data |
| Discuss price negotiation by passing it to an agent | Negotiate prices |

**If something goes wrong** (an AI provider outage, for example), the client sees a polite message asking them to try again or to leave their name and phone. They never see a technical error.

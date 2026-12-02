# Friday rate card: send procedure

This is followed by the "Friday rate card send" scheduled task (hourly, Fridays 9 AM to 6 PM Arizona time).
Owner: Jesse Singh, 1st Rate Home Mortgage. GHL location ID: `eQCZcM2V2DPoVQrxxwCH`.

**Hard rules**
- Never text or tag anyone except as described here. The only GHL writes allowed: update the 5 "Rate Card - <LO>" custom values, add the tag `send rate card` to agent contacts, and text Jesse.
- Never change the Google Sheet, the GHL workflow, users, or any other contact field.
- If anything is unclear or a check fails, do NOT tag agents. Text Jesse what happened instead.
- Send at most once per Friday (the `sent/<date>.json` marker is the lock).

## Texting Jesse
Find his contact each time: `execute_operation` `search-contacts-advanced`, params
`{"body":{"locationId":"eQCZcM2V2DPoVQrxxwCH","pageLimit":10,"filters":[{"field":"phone","operator":"eq","value":"+14809938554"}]}}`.
Send: `send-a-new-message`, params `{"body":{"type":"SMS","contactId":"<id>","fromNumber":"+14807710644","message":"<text under 300 chars>"}}`, with a unique idempotencyKey.
Never create a contact. If none has +14809938554, say so in your reply.

## Steps
0. **Repo.** Call `mcp__claude-code-remote__add_repo` (owner `jprogram24`, repo `1rhm-rate-cards`, access `push`), then
   `git clone --depth 1 https://github.com/jprogram24/1rhm-rate-cards /home/claude/1rhm-rate-cards` (skip if it exists; `git pull` instead). Work from that folder.
   Configure commits: `git -c user.name="Claude" -c user.email="noreply@anthropic.com" commit ...`.
1. **Date.** Today's date in America/Phoenix (YYYY-MM-DD). If it is not a Friday and this is not a TEST run, reply "Not Friday" and stop.
2. **Already sent?** If `sent/<date>.json` exists, reply "Already sent today" and stop.
3. **Read the sheet** with Google Drive `read_file_content`, fileId `14QnIV6xwqbB0dptqTL5rRjvdjx9n2R5yAHANcl9Xdyk`.
   - Weekly Rates tab: today's row is the one whose date reads like `Fri 12/4/2026`. Take Conv Rate, Conv APR, FHA Rate, FHA APR, VA Rate, VA APR.
   - If any of the six is blank, reply "Rates not entered yet" and stop (no text; a separate task sends reminders).
   - Previous row: the most recent EARLIER row with all six filled. Note its date and its three rates (Conv, FHA, VA).
   - Assumptions tab: loan amount, lock days, FICO and down payment for each program ("20.0%" means 0.20, "$400,000" means 400000).
4. **Held already?** If `sent/<date>.hold.json` exists and holds the same six numbers, reply "Still on hold, numbers unchanged" and stop.
5. **Make the cards**:
   `python3 kit/make_cards.py --date <date> --rates c,ca,f,fa,v,va --prev-date <prevdate> --prev pc,pf,pv --assumptions '{"loan":..,"lock":..,"conv_fico":..,"conv_down":..,"fha_fico":..,"fha_down":..,"va_fico":..,"va_down":..}'`
   - Exit 2 (HOLD): write `sent/<date>.hold.json` with the six numbers and the reasons, commit and push, text Jesse
     "Rate cards ON HOLD, nothing sent: <reasons>. Fix today's row in the sheet and I'll retry within the hour." Then stop.
   - Look at one card image (Read the jpg) to confirm it rendered with today's numbers.
6. **Publish images.** `git pull --rebase -q`, add `cards/<date>_*.jpg`, commit "Rate cards for <date>", push.
   Check each URL `https://raw.githubusercontent.com/jprogram24/1rhm-rate-cards/main/cards/<date>_<lo>.jpg` returns HTTP 200 and `content-type: image/jpeg` (curl -sI; retry for up to 3 minutes). If any fails, text Jesse and stop.
7. **Load cards into GHL.** For each LO in `kit/los.json`: `update-custom-value`, params
   `{"path":{"locationId":"eQCZcM2V2DPoVQrxxwCH","id":"<customValueId>"},"body":{"name":"<customValueName>","value":"<that LO's URL>"}}`, idempotencyKey `ratecard-cv-<lo>-<date>`. All 5 must succeed before going on.
8. **Collect agents.** `search-contacts-advanced`, params
   `{"body":{"locationId":"eQCZcM2V2DPoVQrxxwCH","pageLimit":100,"sort":[{"field":"dateAdded","direction":"desc"}],"filters":[{"field":"tags","operator":"eq","value":"real estate agent"}]}}`.
   Results are large and get saved to a file; run `python3 kit/agents.py collect /tmp/agents.json <saved file>`.
   Page with `"searchAfter": <last searchAfter printed>` until a page returns fewer than 100 contacts, collecting each page.
   Only agents assigned to one of the 5 LOs are kept; opted-out numbers are skipped.
   Sanity check: total to send must be between 50 and 1000. Otherwise text Jesse and stop.
9. **Send.** `python3 kit/agents.py batches /tmp/agents.json` prints arrays of up to 100 IDs. For each batch: `contacts.create-association`,
   params `{"path":{"type":"add"},"body":{"contacts":[...],"tags":["send rate card"]}}`, idempotencyKey `ratecard-tag-<date>-b<n>`. Check `errorCount` is 0.
   The published GHL workflow "Friday Rate Card" removes the tag and texts each agent their LO's card.
10. **Lock.** Write `sent/<date>.json` with `{"rates":"Conv x% / FHA y% / VA z%","counts":{...per LO...},"total":N,"sent_at_ms":<epoch milliseconds when tagging started>}`; commit and push. Do NOT commit agent names or phone numbers (the repo is public).
11. **Verify.** Wait about a minute, then search for contacts with tag `send rate card`; total should be 0 (the workflow picked them all up). Note it if not.
12. **Text Jesse**: "Rate cards sent to <N> agents: Logan <n>, Jesse <n>, Tanner <n>, Jesus <n>, Joseph <n>. Conv <x>% / FHA <y>% / VA <z>%." Reply with the same line.

## TEST run
If the run includes the words "TEST RUN":
- Skip the Friday check and step 2. If today has no complete row, use the most recent complete row's numbers.
- In step 5 add `--tag _test`. In step 6 publish `cards/<date>_test_*.jpg`.
- In step 7 update ONLY Jesse's custom value (`miI8noRGN2nhOOUlhu9O`) with `<date>_test_jesse.jpg`.
- Skip steps 8 to 10. Instead tag ONLY Jesse's own contact (found by +14809938554, it is assigned to Jesse) with `send rate card`.
- Step 11 as normal for that one contact. Step 12 text: "TEST complete: the Friday rate card task ran on its own. Your test card should arrive as a separate text from your GHL number."

# 5 PM recap email (separate task, Fridays ~5 PM)
Only if `sent/<date>.json` exists for today (or a TEST run). Otherwise reply "No send today, no recap" and stop.
1. Repo as in step 0. Read `sent/<date>.json` for `rates` and `sent_at_ms`.
2. Rebuild the agent list exactly as in step 8 into /tmp/agents.json (same filter; it reflects who is on each LO's list now).
3. Replies: `search-conversation`, params `{"query":{"locationId":"eQCZcM2V2DPoVQrxxwCH","lastMessageDirection":"inbound","sort":"desc","sortBy":"last_message_date","limit":100}}`.
   Save each result and run `python3 kit/recap.py replies /tmp/agents.json <sent_at_ms> /tmp/replies.json <file>`. If the oldest date printed is still >= sent_at_ms,
   fetch the next page (add `"startAfterDate": <that oldest date>`) and repeat.
4. `python3 kit/recap.py emails /tmp/agents.json /tmp/replies.json <date> "<rates>" "" /tmp/recap` writes one HTML per LO + summary.html + subjects.json.
5. Send each LO email with `send-a-new-message`: `{"body":{"type":"Email","contactId":"<contactId from subjects.json>","emailTo":"<LO email>","emailCc":["jessesingh@1rhm.com"],"subject":"<subject>","html":"<contents of /tmp/recap/<lo>.html>","attachments":["<card URL>"]}}`, idempotencyKey `ratecard-recap-<lo>-<date>`.
   For Jesse's own email leave out emailCc. Then send summary.html to Jesse's email contact (`1Ld3rIQMt8ceZmoXORl1`, emailTo jessesingh@1rhm.com), subject from subjects.json, no attachment.
6. Reply with one line: emails sent and reply count.

TEST recap: use the most recent `sent/*.json` if there is none for today; if none exist at all, use rates "Conv 6.490% / FHA 6.125% / VA 6.125%", sent_at_ms = 7 days ago, and the latest `cards/*_test_*.jpg` date with CARDTAG `_test`.
Build everything, but send ONLY Jesse's own LO email and the summary, both to jessesingh@1rhm.com, subjects prefixed "TEST: ". Email no one else.

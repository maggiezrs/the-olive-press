# the-olive-press
Freshly pressed marketing insights. A daily digital marketing publication exploring AI, paid media, creative inspiration and business growth.

## Edit and publish an edition

The ChatGPT project contains the editorial brief. Write one UTF-8 JSON file at
`content/YYYY-MM-DD.json`, using an existing issue as an example. The
schema in `scripts/publish.py` requires the edition date, label, joke, brief cards,
stories and an editorial research note. Each story includes a category, headline,
fact summary, implications, action, visual points, and dated HTTPS sources.
Keep the three-item brief and include The Idea to Steal and One Thing to Try Today.
Label older guidance, estimates and platform-reported outcomes.

Run `python3 scripts/publish.py _site`. The homepage shows the latest issue and
the full archive. The dated pages use stable links, and November 27 is retained
as the original HTML. The Pages workflow packages the generated site, saves print
PDFs as a run artifact, deploys, and checks every public page against its SHA-256
digest. A public verification or deployment error prevents mail delivery. If
publishing fails after the build, retrieve the corresponding PDF from the workflow
run. Routine emails contain only the verified dated URL. Fallback PDFs are
available from the workflow run for manual recovery.

## Configure delivery

Set GitHub Actions secrets `OLIVE_GMAIL_FROM`, `OLIVE_GMAIL_APP_PASSWORD` and
`OLIVE_RECIPIENT` privately. Use a revoked-and-replaceable Gmail app password
for the designated sending account. Confirm that account permits app passwords.
Keep `OLIVE_AUTO_SEND` unset until a manual run has passed. Dispatch from
`main` with a single `send_date`, then verify receipt in Gmail. Re-dispatch
with the same date and confirm the job reports an existing delivery. After
successful testing, setting the repository variable `OLIVE_AUTO_SEND=true`
enables delivery for the Vancouver date on a push. Dispatch older dates explicitly.

The delivery history is kept in date-only Git tags. If a claim exists without
a sent tag, check the sender’s Sent folder and the recipient’s inbox before
reconciling the claim. An uncertain SMTP submission stops retries for that date.
If Gmail did accept it, record the sent tag at the claim’s object. If the mailbox
confirms it was never sent, remove the claim and dispatch again. A successful
SMTP response confirms submission to Gmail. Verify inbox arrival separately.

After those checks, edit the paused ChatGPT task to retain the editorial brief
and write the daily JSON file into this repository. Confirm the scheduled
environment can commit to `main`, then enable Monday to Friday at 9 AM in
America/Vancouver. Keep the hourly retry schedule disabled.

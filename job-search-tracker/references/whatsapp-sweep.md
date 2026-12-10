# WhatsApp self-chat sweep

Many people save job links, study material and personal notes to their own WhatsApp chat ("Message yourself"). A sweep turns the messages since the last cutoff into tracker rows and a short list of other action items.

## Read the chat

1. Open https://web.whatsapp.com in a browser tab (reuse an open WhatsApp tab if there is one). Wait about 5 seconds for it to load. If it asks for a QR scan, stop and ask the user to link the device.
2. Click the self chat (its name is in the config, for example "Alex Doe (You)"). Take a screenshot to find it.
3. Read the page text. WhatsApp renders only the messages near the bottom. If the last cutoff is not in the text, scroll the message pane up with the mouse (about 10 ticks at a time) and read again until it is. Expand "Read more" on long messages before reading.
4. Don't run JavaScript on WhatsApp Web.
5. WhatsApp Web may not load older history. If the cutoff is older than the earliest message shown (the chat says "Use WhatsApp on your phone to see older messages"), tell the user which dates you couldn't read.

## Sort what you find

- **Job links** (LinkedIn `/jobs/view/`, company career sites, Google Forms for hiring drives): check each one with the page-reading notes in `tracker.md`. Record title, company, location, open or closed, years, must-haves.
- **Links already handled**: cross-check against the tracker and say "already in row N".
- **Study material** (reels, articles): list separately. If the config names a study-notes folder, add topics there only when the user asks for the study part of the sweep.
- **Personal notes** (payments, repairs, purchases): list them as action items; don't act on them.

## Browser tabs

Use one helper tab for all job pages and close it at the end. Leave WhatsApp open.

## After the sweep

- Add open roles in the preferred locations to the tracker as To Apply. A request like "add to the to apply list" covers this; otherwise ask first.
- Save the new cutoff (date, time and a short description of the last message) to your notes, so the next sweep starts after it.
- If the config names a sweep-report sheet, update it only when the user asks for the full report or a fit ranking.

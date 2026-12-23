# Reddit post (draft for the owner to post)

**Title:** Nixi: a small desktop companion for NixOS that watches your coding agents, reads your day, and stays quiet when it should

**Video:** `promo.mp4` (16:9) or `promo-square.mp4` (1:1), 89 s, captions burned in, with his voice, music and sound effects made with ElevenLabs.

**Body:**

I made a little companion that floats on my NixOS desktop (in the video he's a skull, one of twelve faces). You talk to him ("Hey Nixi" or a key, speech-to-text runs locally) or type, and he answers out loud or quietly.

What he does:

- **Watches your agents.** Claude Code, Codex and agy tell him when they finish or need you. Claude Code and Codex can ask for approval on his card, and you answer with one click. When he runs a task himself, you see each step ticked off.
- **Your day in one place.** Notifications, mail, WhatsApp and calls.
- **Knows when to be quiet.** Meetings, calls, do-not-disturb and a locked screen keep him silent: what he would have said shows as text instead.
- **Looks only when you ask.** A screen look checks the windows first and tries to refuse when a password manager, a private window, a banking page or a pop-up is in the way. It is a best-effort check on window names, not a guarantee.
- **Plugins.** Stages, props, characters and quips. There are twelve characters to choose from.
- **Part of your desktop.** He opens apps, follows your Omarchy theme and moves between screens.
- **Full control, when you allow it.** Nixi's agent can drive the desktop through [ai-mirror](https://github.com/olafkfreund/ai-mirror): an amber ring while it asks, a red ring and pointer while it acts.
- **Your desktop stays yours.** Super+Shift+Esc takes control back at once.

Everything in the video is staged with made-up data in a throwaway home; nothing in it comes from anyone's own desktop or accounts. In the full-control part the agent's mouse and keyboard are scripted (the label on screen says so); the rings, cards and Nixi's reactions are the real ones.

Code and a full tour: https://github.com/olafkfreund/nixoarchy-snowflake (see `docs/SHOWCASE.md`).

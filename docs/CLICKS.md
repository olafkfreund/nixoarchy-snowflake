# Which window actions need a click?

The key identifies the window that claimed it. It cannot protect against a script running inside that window.
Buttons that reach another device, expand a permission or clear a collection require the key.
Voice, keyboard shortcuts and command-line commands have their own entry points. A second claim locks the key until restart.

| POST route | Action | Needs the key | Why |
|---|---|---|---|
| `/api/agent-approve` | Request agent approval | No | The hook opens a question. The answer is checked separately. |
| `/api/agent-result` | Report agent result | No | The agent reports how an approved command ended. |
| `/api/agent-say` | Deliver agent speech | No | The agent speech command delivers the line. |
| `/api/agent-say/check` | Check whether speech can continue | No | The speech command checks whether it should stop. |
| `/api/agent-say/more` | Continue agent speech | No | The speech command continues a held turn. |
| `/api/agent-say/ready` | Check speech availability | No | The speech command checks readiness. |
| `/api/approve` | Request tool approval | No | The tool hook requests a decision. |
| `/api/approve/answer` | Answer an approval card | Depends on the approval | Agent approvals and click-required approvals need the key to allow. |
| `/api/approve/release` | Release a pending approval | No | Stops work or releases transient state. |
| `/api/ask` | Start a turn | No | A turn can start with voice or typed input. |
| `/api/askpass` | Request a sudo password | No | The sudo helper requests a password. |
| `/api/askpass/answer` | Answer the password prompt | No | Answers an existing password request. |
| `/api/attention` | Request attention | No | An agent requests attention from the command line. |
| `/api/attention/focus` | Focus the requesting app | No | Local settings or desktop action. |
| `/api/call` | Control a call | Yes | Acts on another device or account. |
| `/api/capture` | Request a capture | No | The capture command and voice flow use this route. Recipient consent is checked separately. |
| `/api/cd` | Change working directory | No | Accepts typed folder commands. |
| `/api/claim` | Exchange a ticket for the window token | No | Bootstraps the window. |
| `/api/click-key` | Claim the window key | No | Bootstraps the window. |
| `/api/compact` | Compact context | No | Available as a chat command. |
| `/api/companion-plugins` | Manage companion plugins | No | Changing the enabled list is reversible. Allowing a Folder program uses the separate consent route. |
| `/api/companion-plugins/consent` | Allow a plugin program | Yes | Explicit permission from the window. |
| `/api/companion-plugins/reload` | Reload companion plugins | No | Local settings or desktop action. |
| `/api/consent` | Answer or withdraw picture consent | Yes answer only | Allows the listed recipients. Denying or withdrawing tightens permission. |
| `/api/desk` | Show or put away the agent desktop | Yes | Explicit permission from the window. |
| `/api/devices` | List devices | No | Reads information or prepares an action. |
| `/api/diagnostics` | Read diagnostics | No | Reads information or prepares an action. |
| `/api/events` | Subscribe to events | No | Reads information or prepares an action. |
| `/api/floor` | Report audio playback | No | Local playback, listening or bookkeeping. |
| `/api/follow` | Control follow-up listening | No | Local playback, listening or bookkeeping. |
| `/api/grant` | Answer a desktop grant | Allow only | Denial grants no permission. |
| `/api/heard/not-me` | Correct a detection | No | Local playback, listening or bookkeeping. |
| `/api/history` | Read or clear conversation history | Clear only | Clear deletes all entries. Listing them is read-only. |
| `/api/listen` | Start listening | No | Push-to-talk starts listening. |
| `/api/listen/stop` | End recording | No | Stops work or releases transient state. |
| `/api/location` | Manage location preferences | No | Local settings or desktop action. |
| `/api/mail/cancel` | Discard a draft | No | Stops work or releases transient state. |
| `/api/mail/draft` | Prepare a mail reply | No | Reads information or prepares an action. |
| `/api/mail/hear` | Read a mail | No | Reads information or prepares an action. |
| `/api/mail/open` | Open the mailbox | No | Reads information or prepares an action. |
| `/api/mail/send` | Send the reviewed reply | Yes | Acts on another device or account. |
| `/api/meeting/note` | Read meeting notes | No | Reads information or prepares an action. |
| `/api/memory` | Manage notes | Clear only | Removes every note. Voice can remove one note. Nixi mode refuses Clear. |
| `/api/mirror/off` | Stop desktop control | No | Stops work or releases transient state. |
| `/api/music` | Control music | No | Media controls also respond to voice. |
| `/api/new` | Start a conversation | No | Available through a keyboard shortcut. |
| `/api/nixi-ask` | Open in Nixi | No | The owner can initiate the same handoff by voice. |
| `/api/notify` | Show a notification | No | Shell commands can post notifications. |
| `/api/notify/act` | Open, dismiss or invoke a notification button | Action only | A button invokes an action supplied by another app. |
| `/api/notify/seen` | Mark a notification seen | No | Local playback, listening or bookkeeping. |
| `/api/nudge` | Snooze or dismiss a reminder | No | Local settings or desktop action. |
| `/api/pause` | Pause or resume speech | No | Stops work or releases transient state. |
| `/api/phone/call-gateway` | Choose a calling gateway | Yes | Acts on another device or account. |
| `/api/phone/call-pick` | Choose a contact | Yes | Acts on another device or account. |
| `/api/phone/dial` | Dial a number | Yes | Acts on another device or account. |
| `/api/phone/draft` | Open a reply draft | No | Reads information or prepares an action. |
| `/api/phone/note-draft` | Prepare a notification reply | No | Reads information or prepares an action. |
| `/api/phone/note-reply` | Send a reply | Yes | Acts on another device or account. |
| `/api/phone/pick` | Choose the target of a note | No | Completes a note requested by voice using its device-specific token. |
| `/api/phone/ring` | Ring the chosen phone | Yes | The chooser rings another device. Voice uses the quick route. |
| `/api/phone/screen` | Probe the phone screen | No | Reads information or prepares an action. |
| `/api/phone/send` | Send a text | Yes | Acts on another device or account. |
| `/api/phone/share` | Share the clipboard or a screenshot | Yes | The chooser sends local content to another device. |
| `/api/phone/thread` | Open a text thread | No | Reads information or prepares an action. |
| `/api/phone/when-done` | Request a completion note | No | Also available by voice. |
| `/api/plugins` | List or toggle agent plugins | No | Local settings or desktop action. |
| `/api/projects` | Manage project shortcuts | No | Local settings or desktop action. |
| `/api/quick` | Run a quick phrase | No | Voice uses this route, including “ring my phone”. |
| `/api/report` | Open the issue form | No | Opens the project's fixed reporting address. |
| `/api/request-timing` | Record turn timing | No | Local playback, listening or bookkeeping. |
| `/api/restart` | Restart the companion | No | Recovery must work while the key is locked. |
| `/api/resume` | Resume a conversation | No | Restores a local conversation. |
| `/api/say` | Speak text | No | The speech command uses this route. |
| `/api/say/stop` | Stop speaking | No | Stops work or releases transient state. |
| `/api/settings` | Save settings | Truthy root, trust set to trust, or ElevenLabs on with cloud confirmation | The entire request is refused before saving. Mail, phone and WhatsApp have separate protected sends. |
| `/api/settings/reset` | Restore a setting | No | Restores the owner's declared value. |
| `/api/signin` | Act on a sign-in card | Yes | Explicit permission from the window. |
| `/api/sleep` | Set sleep state | No | Stops work or releases transient state. |
| `/api/speaking` | Report speech activity | No | Local playback, listening or bookkeeping. |
| `/api/stage/act` | Act on a stage card | No | Uses the stage's scoped action token. |
| `/api/steer` | Add instructions during a turn | No | Typed and spoken instructions can steer a turn. |
| `/api/stop` | Stop the current process | No | Stops work or releases transient state. |
| `/api/theme` | Reload desktop colours | No | The desktop theme hook refreshes local colours. |
| `/api/ticket` | Issue a browser ticket | No | Bootstraps the window. |
| `/api/tts` | Render speech | No | Local playback, listening or bookkeeping. |
| `/api/update` | Install an update | No | Installs the official release only. Disabled in Nixi mode. |
| `/api/update/check` | Check for an update | No | Reads information or prepares an action. |
| `/api/visit/allow` | Answer a visiting machine's command | Allow only | Denial grants no permission. |
| `/api/visit/end` | End a visit | No | Stops work or releases transient state. |
| `/api/wa/cancel` | Drop a draft | No | Stops work or releases transient state. |
| `/api/wa/chats` | Search chats | No | Reads information or prepares an action. |
| `/api/wa/download` | Download an attachment | Yes | Downloads the selected private attachment. |
| `/api/wa/file` | Prepare a file draft | No | Reads information or prepares an action. |
| `/api/wa/forget` | Forget the pairing | Yes | Erases the paired bridge stores. |
| `/api/wa/open` | Open WhatsApp | No | Reads information or prepares an action. |
| `/api/wa/pair` | Show pairing instructions | No | Pairing requires confirmation on the phone. |
| `/api/wa/pair-cancel` | Cancel pairing | No | Stops work or releases transient state. |
| `/api/wa/play` | Play a voice note | Yes | Playback of a private voice note requires a click. |
| `/api/wa/reply` | Prepare a reply | No | Reads information or prepares an action. |
| `/api/wa/send` | Send a message | Yes | Delivers the reviewed message to a contact. |
| `/api/wa/send-file` | Send a file | Yes | Delivers an attachment to a contact. |
| `/api/wa/stage` | Stage an attachment | Yes | Stages a local attachment for delivery. |
| `/api/wa/stop` | Stop a voice note | Yes | The existing voice-note playback controls both require the key. |
| `/api/wa/summary` | Summarize a conversation | Yes | Authorizes processing the selected chat. |
| `/api/word` | Handle a stop or resume phrase | No | Typed and spoken words stop or resume work. |

---
status: approved
issue: 169
intent: intent/2026-12-04-169-now-playing-art-lyrics.md
---

# Now Playing artwork and lyrics

## Design

### Track and player

Extend the existing music card in `app/static/index.html`. Show a small square
cover beside the title, artist, and album. Omit missing text fields and replace
missing or failed artwork with the music icon. Keep transport and volume
controls accessible at the compact size. Show command feedback separately so
pressing **Next** or **Quieter** does not erase the track information.

Reuse the packaged `playerctl` and current music/video classification. Select
a playing music player when the popup opens, using its full instance identity.
Read the card's metadata from that instance and send transport commands to the
same instance. Keep the displayed instance while it is paused from the card.
If it disappears, clear the old result and resolve a new player before accepting
another transport action. Volume remains system volume. The existing spoken
track answer and standalone media commands continue to work. [Playerctl][1]

Serve structured card data through the companion window's authenticated route
in `app/server.py` and reuse media operations from `app/quick.py`. Keep
track text, artwork and lyrics out of ambient events, agent context and logs.
Use a player instance and track identity to associate asynchronous responses
with the currently visible card. Refresh when the visible player's track
changes and after **Next**. Drop stale replies after a change, close or reopen.
Use a text and controls response that does not wait on image or lyrics I/O.

### Artwork

Use the active player's `mpris:artUrl`. Support readable artwork under the
local music or player cache locations and HTTPS artwork from a small allowlist
of media image hosts, initially Spotify's image CDN. Follow the fixed-host,
no-redirect pattern used by the video poster fetch in `app/stages.py`. The
window supplies no file path or fetch URL. Validate local paths after
resolution and reject escapes, remote file authorities, and special files.
Bound bytes, decode only supported raster formats, and limit pixel dimensions
before producing a thumbnail. Unknown image sources and download failures use
the music icon. Load artwork only for the open card. [MPRIS metadata][2]

### Optional lyrics

A **Lyrics** button opens a scrollable, plain-text view for the current track.
Prefer the player's `xesam:asText`, then a same-name `.lrc` or `.txt` file
beside a verified local track in the user's music directory. Show timestamped
lyrics as a transcript. Local sidecar reads stay inside the resolved music
directory, use regular files, and have a size limit.

Add an **Online lyrics** setting, off for new and existing installations.
When enabled, opening lyrics can fall back to LRCLIB if local sources are
empty. Send only track title, artist, and available album and duration for
matching. Use a fixed HTTPS endpoint, a bounded response and timeout. Show
clear messages for unavailable and instrumental tracks, and keep the lyrics
view responsive during lookup. Never look up lyrics for a hidden card or a
closed lyrics view. Clear the previous lyrics immediately on track changes.

Keep the existing popup interaction and the compact card's idle dismissal.
Give the lyrics view enough space to scroll within the native work area and
suspend idle dismissal while it is open. Escape returns to the card before
closing the popup. Preserve outside-click dismissal and existing quiet
conditions. Keep native input regions aligned with the visible controls and
lyrics panel. [LRCLIB API][3] · [Omarchy Media Controls][4]

## Alternatives considered

- A standalone player or shell plugin would put the richer controls in a
  second surface when listeners already use Nixi's music chip.
- Sending cover and lyrics requests with each ambient update would increase
  network traffic and share listening activity outside the open card.
- Synchronized line highlighting needs position and seek handling. The text
  transcript meets the first release's on-demand reading goal.

## Risks

- MPRIS players vary in which fields they export. The card must be useful
  with a title and no art or lyrics, and when a player disappears.
- Rapid track changes can leave requests out of order. Compare each reply
  with the visible player and track before applying it.
- URLs, media metadata, lyrics and image bytes come from other processes or
  network services. Bound and validate reads and render the text as text.
- The popup has limited native window space. Expansion can otherwise overlap
  unrelated windows or leave input regions where a closed panel used to be.

## Verification

- Mock multiple player instances and verify that the displayed instance
  receives transport actions. Check paused state, player removal,
  missing fields, track changes, and the existing spoken media path.
- Cover supported and rejected art sources, path escapes, invalid or
  oversized files, timeouts, and stale result handling. Verify lyrics
  source priority and that the default setting makes no online requests.
- Extend the existing reaction card browser checks in `tests/react_fit.mjs`
  for narrow layout, placeholder, control feedback, and lyrics expansion.
  Verify Escape, outside click, idle timeout, quiet suppression and native
  input region updates. Exercise fast track changes and closing during a load.
- Reproduce the native checks in a disposable microVM with controllable
  MPRIS fixtures. Validate the deployment configuration, roll out to the
  Nixi hosts, and verify the running revisions and service health.

[1]: https://github.com/altdesktop/playerctl#selecting-players-to-control
[2]: https://wiki.freedesktop.org/www/Specifications/mpris-spec/metadata/
[3]: https://lrclib.net/docs
[4]: https://github.com/ssupt/omarchy-media-controls#lyrics-and-artwork

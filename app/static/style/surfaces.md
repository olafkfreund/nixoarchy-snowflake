# Every surface, and whether it follows the style

`check.py` fails when a surface of the page has no row here. Verdicts:

- **Fits**: it follows the style. The page test checks its text, edges and stillness in both themes.
- **Change**: it will follow. The reason says how, and the next pull requests of issue #301 do it.
- **Own look**: it looks different on purpose. The rules on contrast, long text and reduced motion still count.
- **Part**: it stands inside another surface and shows in that one's pictures.

Every surface has a picture in `gallery.mjs` under its name, except Nixi himself and the things drawn on him. Names with `set:` are tabs of Settings, and names with `panel:` are the panels.

| Surface | Verdict | Reason | Test |
|---|---|---|---|
| `visit` | Fits | The scene the style comes from, with the small window for a visit here | visit_fit |
| `why` | Fits | Written answer from the other machine, with readings and their time | visit_why_fit |
| `stg` | Change | The shell of every card: its title becomes the plate, its footer the sill | stages_fit |
| `free` | Fits | Machine windows with processor and memory meters and the least busy machine named | visit_fit |
| `gauges` | Fits | Card; one group for each machine, with a meter for each reading | stages_fit |
| `commands` | Fits | Card; the first Run is the bright button | stages_fit |
| `facts` | Fits | Card; numbered points, with the source on the sill | stages_fit |
| `headlines` | Fits | Card; the headline first, then source and age. For CI the result is the large line | stages_fit |
| `calendar`, `status`, `day` | Fits | Card; the next event is the one large line | stages_fit |
| `mail`, `meeting_note` | Fits | Card; Send is the bright button, and only after the review | mail_fit |
| `phone_pick`, `phone_sms`, `phone_threads`, `phone_thread`, `phone_notes`, `phone_note_draft`, `phone_missed`, `phone_draft` | Fits | Card; a list of phones, messages or notices, or one message to send | phone_fit |
| `phone_call_gateway`, `phone_call_pick`, `phone_call_confirm` | Fits | Card; the button that calls is the bright one | phone_fit |
| `phone_screen` | Fits | Card; what stands on the phone's screen, as text | phone_screen_fit |
| `weather`, `place`, `video` | Fits | Scene; the sky by day or by night, the sketch of the way, and the thumbnails are the picture | stages_fit |
| `wa_pair`, `wa_chats`, `wa_thread`, `wa_draft`, `wa_file`, `wa_summary`, `wa_new` | Fits | Card in WhatsApp's green; the bubbles, read marks and the white edge around the QR code stay | stages_fit |
| `stgTab` | Change | The small shape of a card: the plate alone | stages_fit |
| `cap`, `wk`, `moreB`, `nixiB` | Change | Captions keep their own contrast floor; corners and sizes get names | caption_fit |
| `chip`, `phoneDone`, `remChip`, `musChip` | Change | Small shape; the text on the chip can't be read in a light theme | remember_fit |
| `musCard` | Change | Card in the small shape; the cover stays | react_fit |
| `ask`, `atts` | Change | Small shape; the grey hint in the empty box is too weak | heard_fit |
| `menu` | Change | Round buttons that ignore the desktop theme | settings_fit |
| `guideOffer` | Change | Question in the small shape; it has its own greens and reds | offer_mechanic_fit |
| `plugCons` | Change | Question in amber, inside Settings. Security work of its own | settings_fit |
| `plate`, `tabs`, `consentList` | Part | The back of a caption, the tabs of Settings, the list on the picture question | caption_fit, settings_fit, consent_fit |
| `lock` | Change | Question in the small shape | click_lock_fit |
| `appr` | Change | Question in amber; grey lines can't be read in a light theme. Security work of its own | agent_approve_fit |
| `consentCard` | Change | Question in amber, for sending pictures. Security work of its own | consent_fit |
| `pwbox` | Change | Question in the danger colour. Security work of its own | signin_fit |
| `panel`, `set` | Part | The frames of the panels and of Settings: every tab and panel below shows them | settings_fit |
| `panel:history`, `panel:memory`, `panel:actions`, `panel:plugins`, `panel:reply` | Change | Panel; follows the desktop theme already, a few raw values are left | test_ui_tokens |
| `set:look`, `set:voice`, `set:brain`, `set:plugins`, `set:phone`, `set:more` | Change | Panel; the language buttons can't be read in a light theme, and notes have colours in their markup | settings_fit |
| `stage`, `goo`, `flash`, `paint` | Own look | Nixi himself, how he melts into the bar, and his effects | character_fit |
| `hat`, `pop`, `wtc` | Own look | Things he holds or wears; they are drawings | accessories_fit |
| `barPill` | Own look | The notch belongs to the edge of the screen; a frame would cost the room for words | visit_fit |
| `code` | Own look | A terminal with fixed colours, decided in #223 | code_trail_fit |
| `hsLcd`, `hsPath` | Part | The screen and the line of the phone that rings | handset_fit |
| `handset`, `callPill` | Own look | A phone that rings has to look like a phone | handset_fit |
| `mailPop` | Own look | The envelope that opens is a drawing | notify_fit |
| `mirBar` | Own look | The red bar while an agent controls the desktop: it must stand out | mirror_fit |

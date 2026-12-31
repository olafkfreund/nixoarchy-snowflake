# Every surface, and whether it follows the style

`check.py` fails when a surface of the page has no row here. Verdicts:

- **Fits**: it follows the style. The page test checks its text, edges and stillness in both themes.
- **Change**: it will follow. The reason says how, and the next pull requests of issue #301 do it.
- **Own look**: it looks different on purpose. The rules on contrast, long text and reduced motion still count.

Pictures are the names in `gallery.mjs`. Names with `set:` are tabs of Settings, and names with `panel:` are the panels.

| Surface | Verdict | Reason | Pictures | Test |
|---|---|---|---|---|
| `visit` | Fits | The scene the style comes from, with the small window for a visit here | `visit`, `visit_long`, `visit_away`, `visit_gone`, `visit_here` | visit_fit |
| `stg` | Change | The shell of every card: its title becomes the plate, its footer the sill | | stages_fit |
| `gauges` | Change | Card; its flat terminal frame breaks with the window it follows | `gauges` | stages_fit |
| `commands` | Change | Card; the chalkboard and `chalk` go | `commands` | stages_fit |
| `facts` | Change | Card; the notebook goes | `facts` | stages_fit |
| `headlines` | Change | Card; the newspaper and the separate look of the CI card go | `headlines`, `ci` | stages_fit |
| `calendar`, `status`, `day` | Change | Card; the wooden desk and paper go, the order of the rows stays | `calendar`, `status`, `day` | stages_fit |
| `mail`, `meeting_note` | Change | Card; as the desk, with room for long text | `mail` | mail_fit |
| `phone_pick`, `phone_sms`, `phone_threads`, `phone_thread`, `phone_notes`, `phone_note_draft`, `phone_missed`, `phone_draft` | Change | Card; as the desk | `phone_pick` | phone_fit |
| `phone_call_gateway`, `phone_call_pick`, `phone_call_confirm` | Change | Question; the button that calls is the bright one | `phone_confirm` | phone_fit |
| `phone_screen` | Change | Scene; the phone's screen is the picture | | phone_screen_fit |
| `weather`, `place`, `video` | Change | Scene; the sky, the map and the film stay as the picture inside the frame | `weather`, `place`, `video` | stages_fit |
| `wa_pair`, `wa_chats`, `wa_thread`, `wa_draft`, `wa_file`, `wa_summary`, `wa_new` | Change | Card; the bubbles, read marks and the white edge around the QR code stay | `wa_chats`, `wa_thread`, `wa_draft` | stages_fit |
| `stgTab` | Change | The small shape of a card: the plate alone | `tab` | stages_fit |
| `cap`, `wk`, `moreB`, `nixiB` | Change | Captions keep their own contrast floor; corners and sizes get names | `caption` | caption_fit |
| `chip`, `phoneDone`, `remChip`, `musChip` | Change | Small shape; the text on the chip can't be read in a light theme | `chip` | remember_fit |
| `musCard` | Change | Card in the small shape; the cover stays | | react_fit |
| `ask`, `atts` | Change | Small shape; the grey hint in the empty box is too weak | `typebox` | heard_fit |
| `menu` | Change | Round buttons that ignore the desktop theme | `menu` | settings_fit |
| `lock` | Change | Question in the small shape | | click_lock_fit |
| `appr` | Change | Question in amber; grey lines can't be read in a light theme. Security work of its own | `approve`, `grant` | agent_approve_fit |
| `consentCard` | Change | Question in amber, also for plugins. Security work of its own | | consent_fit |
| `pwbox` | Change | Question in the danger colour. Security work of its own | | signin_fit |
| `panel`, `panel:history`, `panel:memory`, `panel:actions`, `panel:plugins`, `panel:reply` | Change | Panel; follows the desktop theme already, a few raw values are left | `history`, `memory`, `actions` | test_ui_tokens |
| `set`, `set:look`, `set:voice`, `set:brain`, `set:plugins`, `set:phone`, `set:more` | Change | Panel; the language buttons can't be read in a light theme, and notes have colours in their markup | `set_look`, `set_voice`, `set_brain`, `set_plugins`, `set_phone`, `set_more` | settings_fit |
| `stage`, `goo`, `flash`, `paint` | Own look | Nixi himself, how he melts into the bar, and his effects | | character_fit |
| `chalk`, `hat`, `pop`, `wtc` | Own look | Things he holds or wears; they are drawings | | accessories_fit |
| `barPill` | Own look | The notch belongs to the edge of the screen; a frame would cost the room for words | | visit_fit |
| `code` | Own look | A terminal with fixed colours, decided in #223 | | code_trail_fit |
| `handset`, `hsLcd`, `hsPath`, `callPill` | Own look | A phone that rings has to look like a phone | `handset` | handset_fit |
| `mailPop` | Own look | The envelope that opens is a drawing | | notify_fit |
| `mirBar` | Own look | The red bar while an agent controls the desktop: it must stand out | | mirror_fit |

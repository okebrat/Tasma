# Changelog

**English** · [O‘zbekcha](CHANGELOG.uz.md) · [Қазақша](CHANGELOG.kk.md) · [Русский](CHANGELOG.ru.md) · [Беларуская](CHANGELOG.be.md) · [Українська](CHANGELOG.uk.md)

## 1.37.0

- P2P for a large audience: when several thousand people watched at once, matching viewers with each other kept the server busy, the panel opened slowly and viewers got fewer pieces from each other. Now a separate light program does the matching. In our test a server with 2 processor cores handled more than 50,000 viewers at once without an error, and the panel kept opening at once
- P2P: the fixed limit of 20,000 viewers is gone. Tasma works out from the free power and memory of your server how many viewers can take part and shows the number in the panel, under the P2P switch. There is nothing to set
- P2P with several servers: when the panel server is nearly full, your other servers take the next viewers by themselves, so each added server makes room for more. If there is no room anywhere, the viewer simply watches from the server as usual
- P2P on live channels and webinars: viewers no longer ask the panel about every new piece, so a large broadcast loads the panel much less
- The web server of every Tasma server now accepts more connections at once. With Ubuntu's usual setting a few thousand viewers could already meet slow answers. If you have changed this setting yourself, it stays as it is
- What you need to do: nothing. If P2P is off on your server, it stays off

## 1.36.3

- AI subtitles are now in the window of the video itself, under “Subtitles”. The percent, the time left and the buttons are in one place, and the finished text can be checked or shown in the player right there. Before, you had to open a separate window each time to see them
- The progress and the result are also seen in the list of videos, next to each episode of a series and at the top of the video window: for example, “AI subtitles are being made: 34%, about 12 minutes left”. When the text is ready, the panel says so
- Series: one button makes AI subtitles for all episodes. They are made one after another from the main audio of each
- While AI subtitles were being made, a name or a shift you were typing in the list of subtitles could disappear before you saved it. This no longer happens
- The language of the text is now recognised and written as plain words. Before, there was a list of languages there, and choosing another one looked like a translation, while it only changed the name viewers see. If the name does not match the text, the panel warns you and corrects it with one button

## 1.36.2

- Statistics: the peak no longer gets smaller when you choose a longer period. Before, each point was an average: for example, an evening minute of 640 Mbit/s was shown as 455 Mbit/s in the 30-day view. Now each point shows the busiest minute (for a single video, the busiest hour), so the 30-day view tells you exactly how much bandwidth you needed
- The last point of the graph no longer dips while its time is not over yet: with a steady 40 Mbit/s it could show 32
- What you need to do: nothing. The traffic already recorded is shown the new way at once

## 1.36.1

- Nodes: the disk now empties by itself. Before, a node kept the pieces of films it had streamed for up to 14 days even if nobody watched them: on a 29 GB disk, for example, 12 GB could stay taken with no viewers at all. Now a piece that nobody has asked for in an hour is deleted. As viewers leave, the disk frees up, and about an hour after the last one these pieces are all gone
- Full copies that you keep on a node are not touched. If someone opens a film whose pieces were deleted, it plays as usual: the node fetches them again
- If the disk of a node is almost full, it stops saving new pieces instead of filling the disk completely, and the films keep playing
- What you need to do: nothing. Nodes update by themselves after the panel, and old pieces are gone within about an hour

## 1.36.0

- Your server can now write subtitles for a film by itself: it listens to the speech and puts the text on the right seconds. It is free, and neither the audio nor the text leaves your server. Uzbek, Russian, English, Kazakh, Kyrgyz, Tajik, Turkmen, Azerbaijani, Belarusian and 12 more languages; the subtitles are in the language spoken in the film
- Where to find it: open a video, and under “Subtitles” press “AI subtitles”. It is off at first: the panel says what will be installed and how much space it takes, and installs it after you agree
- Read the text before showing it: press ▶ next to a line to hear it, correct the words and times. Viewers see it after you press “Show in the player”. You can also download it as SRT or VTT. Your other subtitles stay as they are
- What your server needs: at least 4 GB of memory and about 2 GB of free disk space. A film takes a few times less than its own length to listen to. Video processing goes first, and the work continues by itself after a restart. You can remove it in Settings at any time, the finished subtitles stay
- A film with several audio tracks no longer stops because of one of them. Before, if a viewer had chosen, say, the Uzbek audio and its file was missing or damaged, the film did not start or froze in the middle. Now the player looks for that audio on another server, and if it is not there either, goes on from the same second with the main audio and tells the viewer. In the next video the chosen language is tried again

## 1.35.1

- An interrupted upload now resumes only with the same file. If you choose another file by mistake, even one with the same name and size, the panel notices it and the two are not mixed. A file that you have only renamed still resumes. With a large file this check takes a little while, and the page shows it in percent
- If different files with the same name and size are uploaded from two devices at once, each becomes a video of its own
- Power cut during an upload: until now, if a film was, say, 60% uploaded when the server lost power, the server could take the half film for the whole one and start processing it. Now the rest is uploaded first, from where it stopped, and only then is the film processed as usual
- What you need to do: if a video is being uploaded in another panel window while you update, refresh that window after the update. The upload then goes on, and for some files the panel asks you to choose the same file again

## 1.35.0

- Panel: the window of a video that is still being processed opens again, and the “Servers” page opens again while copies are moving back to the panel server
- Webinar: a viewer can no longer vote for their own question. Likes, poll votes and raised hands from one internet address are limited to 60 a minute, so one person cannot pile up votes by opening new browsers. Under “Polls” the panel explains how votes are counted
- Sign-in: until now, a page on another website that you opened could send wrong passwords to your panel from your own browser and so close the panel's sign-in to you for 15 minutes. Such attempts are now refused and do not count
- Search engines: in a video, under “Code with the description for search engines”, you can now set which page of your site search engines get for that video. Without it the page is chosen from visits, and one visitor can no longer change it by opening the video again and again
- Servers: one viewer can no longer make a healthy server look slow, so viewers are not moved away from it for no reason
- P2P: up to 20,000 viewers at the same time help each other, and the more viewers there are, the more they take from each other instead of the server. Past 20,000 at once, the next viewers simply watch from the server, so the server's memory stays within bounds
- The README explains what the list of allowed sites protects and what it does not, and how updates are downloaded

## 1.34.0

- When you turn on the live section under “Live”, a progress bar shows the percent and the current step, as during a panel update
- Recordings: a recording that is still going on no longer loses a few seconds near its end, and a recording that has just started is no longer deleted by mistake. Nothing to do: recordings made after the update are whole

## 1.33.0

- Viewers help each other (P2P) now also on live channels, 24/7 channels and webinars, not only in films. Each piece taken from another viewer is checked against the server's checksum, as in films, and a viewer who rewound gets the pieces from those who watched them a moment ago
- P2P: a separate audio track of a film is also passed between viewers, so the server sends even less
- The P2P description in the panel and the README say where it works: not in the own player of iPhones with iOS older than 17.1, not when the video is cast to a TV, and only on https:// sites
- P2P: an Android phone or tablet on Wi-Fi now also passes pieces to other viewers, while the battery is charging or above 30%. It stops at once when it moves to mobile data. iPhones and iPads, devices on mobile data and those with data saving turned on only receive
- P2P: old Smart TVs and set-top boxes, which do not report their memory, keep only 25 MB of pieces, so they no longer slow down. Computers with 8 GB of memory or more keep up to 300 MB, about 8 minutes of 1080p, so viewers further apart in a film can exchange too

## 1.32.0

- Webinar guests: tick “Guests speak from their browser” in the webinar section, open the studio in the panel and send the guest link. Guests join from any browser with a camera, a microphone and their screen, without installing anything, and viewers see everyone in one frame. In the studio the host can turn off a guest's microphone or camera, remove a guest and make a new link
- Webinar: a viewer who raised a hand can be called on air with one button. The viewer sees an invitation and joins as a guest
- The studio finishes the webinar by itself at the end time you set, or after 15 minutes of silence if nobody answers within 2 minutes
- Guests use LiveKit. It is installed together with the live section (servers where the section is on get it with this update) and opens TCP 7881 and UDP 7882. It runs only from 2 hours before a webinar with guests, during it and while the studio is open, and stops by itself after. When the webinar is finished, the guest link no longer works
- Turning the live section on now names both programs, the space they take and every port
- Webinar: the label “Host's answer” under a viewer's own question is readable again, the raise-hand button disappears once the webinar is finished, and the preview in the panel no longer says to the host that the host has not started

## 1.31.0

- The live section is now optional and off on a new server: nothing for it is installed, no live service runs and its ports stay closed. Under “Live” the panel says what will be installed, how much space it takes and which ports open, and installs it after you agree
- Servers that were updated to a version with live broadcasts but never used them (no channel and no unfinished recording) turn the section off on this update, and MediaMTX, its ports, its service and leftover files are removed. Servers that have a channel keep everything as it is, and later updates do not change your choice
- Moving the panel to a new server and restoring it from a backup keep the live section as it was on the old server
- New command: sudo tasma live on (or off)
- Webinar: an open page shows a changed start time, description, and chat or questions turned off, without a refresh
- Webinar settings in the panel say what happens at the start time
- “Webinar” is now a channel type of its own in the “New channel” window: it asks for the start time, the topic, how you go on air (OBS, a camera or a phone, or your videos) and whether the page also opens by its link. Right after “Add” the window shows the page link and the embed code, the webinar section stands at the top of the channel window, and the channel list marks it as a webinar with its time
- Webinar: the host can write to viewers and answer a question in writing. Viewers see these marked “Host”, which nobody can imitate by choosing a name, and a link in them can be clicked
- Webinar: the “Finish the webinar” button. Viewers then see that it has ended, writing stops, and so do recording and social networks. When the start time has passed and the host is not on air yet, viewers see that the host has not started
- Webinar: when a new start time is set after a webinar, the panel offers to start with an empty chat and deletes nothing without your word
- Webinar: the page link is always shown in the panel, with what to do if it does not open by link yet. The panel says what happens when the start time is empty
- The empty “Live” page lists every kind of channel. In the webinar section, messages or a poll being typed are no longer wiped by new messages

## 1.30.2

- Webinar start time: until the start, viewers see only the countdown in place of the video, on the webinar page and in the plain player, and the server does not give out the broadcast early. At the start time it begins by itself on open pages. A channel of finished videos starts at that moment from the beginning of the first video, shows the list once and ends. Recording and social networks also begin at the start time. You can still check the picture in the panel beforehand
- Recording: if the service is stopped at an unlucky moment or the disk is full, a recording no longer appears twice in “Videos” and its last seconds are no longer repeated
- 24/7 channel: a video set for the exact moment the previous one ends is no longer skipped
- The address of the camera page, which contains the channel key, is no longer written to the web server log
- Social networks: a channel with spare sources is always sent in the same form, so switching to a spare source (H.265 too) no longer breaks the broadcast to the networks
- Webinar: a hidden message disappears for its author too. Wrong values in the webinar settings, such as the text “false”, are refused
- OBS channel window: the SRT address is shown at once, with the key covered
- Panel: if the password was used before HTTPS was connected, the panel suggests changing it
- Panel: the word “null” no longer appears in the webinar section and in other places where a part is empty

## 1.30.1

- Webinar: clearing the chat or blocking a person who wrote many messages now reaches every open page, not only the first 300 messages. When the chat is cleared, the writer’s own messages disappear too
- Webinar: messages sent at the same moment by many viewers no longer get lost on open pages until a refresh
- Webinar: viewers’ IP addresses are no longer stored. Only an unreadable mark is kept for 10 minutes for the per-minute limit. Blocking now stops only that person, not others behind the same office or mobile network, and up to 60 messages a minute may come from one network
- Social networks: if the stream key is pasted into the server address, the panel hides it there too
- 24/7 channel: two videos with the same exact start time are refused with a clear message. Before, the second one was never shown
- Live channel: when a new broadcast starts after the previous one has ended, a viewer who opens it no longer first sees the last seconds of the old broadcast

## 1.30.0

- Webinar page: in the channel window, under “Webinar page”, the broadcast gets a page of its own with the start time and a countdown, a description, chat, questions that viewers can support, polls and raised hands. You put it on your site with its embed code, and if you allow it, it also opens by its own link
- The host sees questions waiting for an answer, raised hands and poll results in the channel window, marks questions as answered, hides messages, blocks a person who disturbs and clears the chat. Viewers do not sign up: they write with a name of their choice

## 1.29.0

- 24/7 channel: the viewer’s player shows what is on now and what comes next, with its start time in the viewer’s own time
- Technical information in the player: how many seconds the video took to start after it was asked to play, and the last five events with their time: stalls, server changes and errors. This helps find the cause when a viewer complains
- Servers: when a piece of the video does not start arriving within 0.3 s, the player asks a second server for the same piece and takes whichever comes first. A server that freezes for a moment no longer stalls the film. With a full buffer it does not do this, so there is no extra traffic
- 24/7 channel: the programme has its own time zone, chosen in the channel window. Exact start times and the schedule follow it even when you manage the panel from another country

## 1.28.1

- New channel: first choose where it comes from: by a link, from OBS, a camera or a phone, or your own videos around the clock. A link is asked for only in the first case, and the channel window shows the server and key for OBS at once
- The channel window tells why a broadcast is not received: the receiving program is not installed or keeps stopping, or someone tried to go live with a wrong key
- Phone camera: when the server’s outside address is not on its network card (the server is behind NAT), the panel and video domains are given to the browser too, so the picture reaches the server
- Yandex ads: if the ad keeps starting again and Yandex does not say it has ended, it is stopped after the allowed number of ads and the film starts
- P2P: when several panel workers open the new exchange file at the same moment, none of them gets “database is locked” any more
- Panel on narrow phones: the settings button no longer goes past the edge of the screen when the menu words are long, as in Kazakh: the menu scrolls sideways and its words are not cut

## 1.28.0

- 24/7 channels from your own videos: choose videos and series in the channel’s “Programme”, set the order, and the channel shows them one after another around the clock. A video can be given an exact time, and then it comes on at that time every day. Viewers see what is on now and what is next
- The programme follows the clock: after a restart of the service the channel goes on from where it should be by then, and there is no break between videos
- Social networks: a channel can be broadcast to Telegram, YouTube, VK Video, OK, Instagram, TikTok, Rutube, Twitch, Facebook and any other service that accepts RTMP, to several at once. If one breaks off, the others go on, and it is tried again by itself. Stream keys are not shown in the panel or written to the logs
- If a spare source has no lower quality, viewers watching that quality keep watching after the switch
- Moving the panel: if the new panel fails its check and the old server is started again, what the new panel wrote in those seconds is kept in a separate file next to the base

## 1.27.0

- Live channels can receive a broadcast: from OBS and other programs (RTMP), from cameras and encoders (SRT), and from a phone or computer camera straight in the browser, by a link that the panel gives. Each channel has its own secret key, and it can be changed at any time
- If nothing is being sent, the channel shows its spare source, and when the broadcast starts it switches over by itself
- A broadcast can be recorded: the recording appears under “Videos” and is prepared like any other video. A short break, a restart of the service or the spare source shown in between all stay in one video

## 1.26.1

- Moving the panel to another server: if `tasma move finish` is cut off after the new panel has started, running it again no longer takes the old base over the new one and loses what was added in between. The move is marked finished only after the old server has been told to pass requests on and not to start its services after a restart
- If the base is taken from the backup after a failed update, the saved copy of the broken base now also keeps the changes that were still in its WAL file
- P2P: the amount a viewer has passed on to others is no longer counted larger than it is

## 1.26.0

- New “Live” section: add TV channels, IP cameras and other streams by link (HTTP, HLS, UDP, RTP, RTMP, RTSP, SRT) and show them on your site in the same player, with the same embed code as a video
- Up to 5 sources per channel. If the main one stops, the next is used in a few seconds and viewers keep watching; when the main one is back, the channel returns to it. User-Agent and Referer can be set for each source, and a button checks it before saving
- An H.264 source is shown as it is, without converting. H.265, MPEG-2 and interlaced sources are converted to H.264, and lower qualities can be added
- Viewers can be allowed to rewind the broadcast by up to 6 hours
- Allowed sites, countries, picture and statistics work for channels as they do for videos, and nodes serve them too

## 1.25.5

- If an update is cut off, the base may be taken from the backup only once: a second cut-off no longer replaces it again and loses what was added in between
- iPhone: touching a field in the panel no longer enlarges the page and moves it to the left
- The site name in the player corner is no longer shown in the panel, only on sites
- Search engines: if the panel did not answer once, the description of the video appears the next time the player is opened on the page
- P2P: the call of a viewer who has already left is no longer delivered to others

## 1.25.4

- “Technical information” in the player is now off by default and is turned on in the panel settings when it is needed. When you open a video in the panel, it is always there
- On phones, “Technical information” and “Close” in the quality menu are always visible: with several qualities they used to stay below the edge of the menu
- Panel: no more gaps around the digit 1 in speeds, such as 6.12 Gbit/s

## 1.25.3

- P2P: viewers no longer call someone whose places are already taken. In the same simulation of 1,500 people the share of calls left unanswered fell from 22% to 6%, and half of the viewers are linked within 20 seconds instead of 30
- P2P: after going back to an earlier version, players that are already open no longer ask the panel too often

## 1.25.2

- P2P: with many viewers the exchange itself no longer loads the panel. In a simulation of 1,500 people watching one film the requests fell from about 600 to 40 a second, and most calls between viewers are now answered
- P2P: a viewer's address inside their home network is no longer passed to other viewers

## 1.25.1

- P2P: the addresses viewers use to find each other are now deleted in about a minute even when nobody is watching any more. Earlier the letters of the last viewers could stay on the disk
- README: what is new in the last versions, which ports are needed and how much traffic the original quality takes

## 1.25.0

- Videos can be processed on a graphics card (GPU): NVIDIA, Intel or AMD. Tasma finds the card and tries it on a short sample itself; if everything is right, the work moves to the card, otherwise the processor does it as before. In the settings you can choose the processor only. This has not been tried on a real card yet, only on a simulated one: please write how it works on yours in GitHub Issues
- If the card fails during the work, the video is finished on the processor, nothing has to be restarted
- If a card is found but its driver is missing, the panel shows the command that installs it
- P2P: viewers who are at nearly the same place in the film now find each other usually within 20 seconds, earlier it could take a minute
- P2P: viewers find each other through the nodes too, so it also works when the panel is behind a proxy (Cloudflare, Niqob)
- The switch of the exchange was removed from the quality menu of the player: it is turned on and off in the panel

## 1.24.0

- P2P: viewers who watch the same film at the same time can pass ready pieces to each other, so less traffic leaves your servers. Every piece is checked, and if it does not come in time, it is taken from the server as usual. Phones only receive. Off by default, turned on in the settings of the panel
- "Technical information" in the quality menu of the player (or the I key): frame size, codec, bitrate, the viewer's internet speed, which server the video comes from, and why the server was changed
- The panel now explains why Google Search Console may not accept the address of the video sitemap, and that the line in robots.txt is enough

## 1.23.4

- If the previous version cannot be put back after a cut-off update (for example the disk is full), the server now keeps trying by itself until it succeeds, and no new update starts before that. Earlier it tried once and forgot about it
- When the player on a page changes without reloading the page (the next episode, another film), the words for search engines change with it. Earlier the previous video stayed described too
- A video sitemap no longer gets larger than the 50 MB that search engines accept, even when there are thousands of very long descriptions

## 1.23.3

- Viewers stay on the other servers: the panel server as a spare is used only when they really do not answer or are full. A short error in the viewer's own internet no longer sends them to the panel
- Viewers with slow internet now return from the panel to the other server, usually within a minute. Earlier, one such move could keep them on the panel until the end of the film

## 1.23.2

- If an update is cut off halfway (power failure, lack of memory, lost SSH), the previous version now comes back by itself, also after the server is switched on again. The new version takes its place in one step, so the server is never left without a program
- The video sitemap has no limit now: with more than 5,000 videos it is split into parts by itself, and the address in robots.txt stays the same. Earlier, videos after the first 50,000 were left out
- The line for Yandex also finds a player that appears on the page late, for example after a tab is opened
- On very narrow screens the player style settings no longer go beyond the edge in Russian and Belarusian

## 1.23.1

- For Yandex, one line in the page template of the site is now enough: the panel describes its videos on every page by itself. Only players of this panel are recognised, players from other sources are not touched. The line is under “Show videos in search engines” in Settings, where you can also see whether it works
- The embed code is short again. The long code with the description for search engines is below it, for sites where the line cannot be added

## 1.23.0

- Search engines can show your videos: with the new setting “Show videos in search engines”, Google and Yandex can show the page of your site with the picture and length of the video. It is off until you turn it on
- The list of videos for Google is made by itself from the pages where viewers open them. Settings show one line to add to the robots.txt file of the site
- The embed code of a video or series now also describes it to search engines, and a separate description can be written for each. If some countries are closed, search engines are told about it
- The player opens for real search robots even where a country is closed: their address is checked through DNS, the name alone is not enough. Nothing changes for viewers, and ads are not shown to robots
- A separate setting “Play videos right in Yandex results”: there the next episode does not start by itself, and at most one ad is shown before the film and one in the middle

## 1.22.6

- The list of changes shown before an update is in the language of the panel; it used to be only in English and Uzbek
- An extra space before the full stop and the colon is removed in a few texts in Russian, Kazakh, Belarusian and Ukrainian

## 1.22.5

- The place where you stopped is no longer mixed up between episodes: if you moved to another episode and left before it opened, it used to get the time of the previous one
- When episodes are switched quickly, a late error of an episode you have already left does not cover the current one
- On slow internet the player waits until the new episode is ready and does not start the previous one meanwhile
- A backup interrupted at the very last step is always described correctly, even if the old and the new file have the same size

## 1.22.4

- Belarusian: thousands are separated by a space in Chrome too (1 912, not 1,912)
- Kazakh and Belarusian: country names are no longer in English in Chrome

## 1.22.3

- On a phone the icon and the name are shown at the top of the panel too
- On a phone: upload buttons fill their row, long hints are shortened with "…", and a number is not separated from its unit

## 1.22.2

- Fixed in English: an extra dot in the numbers of charts and speeds ("6. Gbit/s"). Processing stages are short in every language
- Installing a node no longer sometimes reports a failed check although everything works

## 1.22.1

- Tasma has its own icon: in the panel, on the browser tab and on GitHub
- Fixed: a few words of the panel (for example "just now") stayed in Uzbek in other languages

## 1.22.0

- Languages: English (the main one), Uzbek, Kazakh, Russian, Belarusian and Ukrainian. Chosen at the first sign-in and changed later in Settings. An updated panel stays in Uzbek
- The player has its own language: the viewer's browser language or one you choose
- Light and dark themes: switched with the button at the top, Settings also has "As on the device"
- Fixed: colours and checkboxes looked empty when choosing the player style
- Messages of the installer and the `tasma` command are in English

## 1.21.4

- "Strip": the "Continue" button is shown in a small window too
- During the intro only the "Skip intro" button is left: "Always skip" and "Go back" are removed

## 1.21.3

- "Side panel": episodes are always just numbers in one row. If there are many, the row slides and the current one stays in the middle
- "Strip" and "Top menus": the season is shown even if a series has only one

## 1.21.2

- No extra empty space under the player inside a site on iPhone; in "Strip" the row of episodes does not cover the middle buttons and starts from a whole episode
- Fixed: after switching to another episode the button said "playing" but the film did not move. Playback now starts once the video is ready, and the player retries by itself if it still does not move

## 1.21.1

- Restoring from a backup is more reliable: if the file is invalid or the disk is full, the panel data is not touched and you can try again
- A node checks the database inside a backup before accepting it. A new panel without videos does not overwrite a backup that has them
- If the server goes down at the moment a replacement finishes, no extra folder is left

## 1.21.0

- Player: the list shows the picture and title of every episode, the "Next episode" card shows those of the next one
- "Continue 16:12" and "From the start" buttons for a film or episode left halfway
- The film title is larger, with the season and episode under it. Long titles are shortened with "…" in every style and do not cover the picture

## 1.20.0

- Choosing the player style (Settings): Standard, Strip, Top menus, Side panel, Calm. The accent, buttons, text, background, its opacity and the corners can be changed, all previewed live before saving. Codes on your site do not change, and the look stays the same after the update
- The title can be shown only in full screen or hidden, the previous/next episode buttons removed and starting the next episode automatically turned off

## 1.19.12

- If replacing a file is interrupted halfway, the old video returns whole and the replacement is repeated later by itself. Unfinished work of the old file does not stay on disk
- If a site returns a different part than requested while downloading from a link, it is not added and the file is taken from the beginning
- When several things are saved together in the video window and one is wrong, none of them changes (subtitles, intro, audio, qualities)
- A file repeated in the import list is taken once. Automatic episode numbers do not go above 9999
- Viewers no longer gather on the spare panel server for no reason: a viewer whose internet slowed for a moment is not moved (both servers are compared at the same time), the spare is used only if the difference is very large, and the player returns when the main server recovers

## 1.19.11

- A daily backup of the database is kept on the nodes: titles, series, subtitles, pictures, settings, statistics. The videos themselves are not included. Each server keeps one copy: a new one replaces the old after it arrives in full and is checked. Its state and the "Make one now" button are in Settings
- If the panel server is lost completely: `tasma restore NODE_IP` on a new server. When a video whose file is lost is uploaded again, its link on your site does not change

## 1.19.10

- When resuming an upload, the contents of the file are compared too: another file of the same size does not get mixed in. The same file renamed by the phone resumes as before
- If the server goes down when the last piece arrives, the upload does not get stuck at 100%. Those stuck earlier also move on to processing
- Disk space is calculated ahead, including the rest of other uploads and the finished copy. If the file fits but processing would not, you are asked before the upload
- If the disk fills up during processing, the work stops at once and the reason is shown. Earlier it went on to hours of re-encoding
- Two episodes no longer get the same number in a series: if it is taken, the new one goes to the end of the season and you are told
- If an edit is rejected, the title does not change alone: either everything is saved or nothing
- Total views do not shrink after 400 days, and statistics are not lost in minutes when the database is busy

## 1.19.9

- The player shows the quality even if there is only one (for example, 720p HD)
- "Measure again" is in the same place for every server: in the list itself, under each one

## 1.19.8

- The channel width is no longer asked when adding a server: once connected, another server measures its speed. Numbers entered earlier are ignored. A limit can be set in the server window if needed
- `tasma move`: the move continues by itself even if the old server restarts while copying

## 1.19.7

- Under "Servers", where videos are kept is one question: on the panel server, on both, or only on other servers. Contradictory choices are not possible. You see how many GB will move or be freed before choosing, and the reason if there is not enough space
- While videos return to the panel, you see which one is on its way, its percentage and how much is left. A video that does not fit on disk is not moved
- Nodes reconnect faster after the panel restarts or moves

## 1.19.6

- Fixed false "the server cannot keep up" warnings. One viewer's complaint or mobile internet slowing for many in the evening used to be enough. Now it is only a suspicion: another server takes a file from it for a second or two, and the warning appears only if it is really slow. If the suspicion is wrong, checks become rarer
- The channel scale shows the measured speed, not the one promised by the seller. Servers measure each other once a week at a quiet time, and there is a "Measure again" button
- When moving the panel (`tasma move`), if the old server's password is not accepted or password sign-in is closed there, a way without a password is shown: one ready line to run on the old server
- If the server itself is fine but the route to most viewers is bad, this is said separately

## 1.19.5

- Image subtitles (Blu-ray PGS and DVD VobSub) are shown in the player too, chosen and turned off like text ones. They are also taken from videos whose original file was kept for this reason, after which it can be deleted

## 1.19.4

- Moving the panel to a new server: `tasma move OLD_IP` on the new one. Copying runs while the site works, continues after interruptions, and the files are compared at the end. After the switch the old server passes requests on until DNS is updated. Unfinished processing also continues on the new server. The steps are in "Settings"

## 1.19.3

- If processing is interrupted (the server restarts, the service stops or memory runs out), it continues where it stopped: finished pieces are kept and encoding starts exactly from the next frame. The same when you stop a video that is not open yet and press "Try again"
- If the choice of qualities changes during processing, the finished part of a needed quality is not re-encoded

## 1.19.2

- A "‹ Back" button at the top of the episode window returns to the series, to the same place in the list. The back button of the phone or browser no longer closes the panel, it returns one window back
- Buttons for the previous and next episode in the episode window

## 1.19.1

- Fixed: pressing "Skip intro" on a phone jumped to another place because the timeline covered the button. "Next episode" is now fully pressable too

## 1.19.0

- Skip intro: the sound of the episodes of a season is compared, and the part repeated in all of them is the intro. The player then shows a "Skip intro" button. It also works for series uploaded earlier, without the original file. The time can be corrected in the panel, applied to the whole season or turned off. End credits are found too: "Next episode" appears when they start
- Subtitles: text subtitles inside MKV and MP4 (SRT, ASS, MP4) are taken with their language. Viewers choose or turn them off and the choice is remembered (the C key on a computer). In the panel you can upload .srt, .ass, .vtt, rename them, shift the time and turn them on by default. Subtitles for several episodes can be uploaded to a series at once
- Black bars: bars burned into the file are detected and moved out of the window, the picture is larger and the poster has none either. The video is not re-encoded, and this can be turned off per video
- 7.1 audio: a 7.1 track is prepared together with 5.1 and given to devices with an 8-channel system
- The uploaded original file is deleted once the video is fully ready, so disk use is not doubled. Subtitles and chapters are taken first. If something is not carried over (image subtitles, the original H.265 picture), the file stays and the panel says why. To always keep it, tick the box in "Settings"
- "Reprocess" works for a video without its original file too: the top quality is not touched, lower ones are renewed from the finished copy. The old ones are shown until it is done
- Original files of videos uploaded earlier are not deleted by themselves, the "Clean up original files" button deletes them at once and says how much space is freed

## 1.18.0

- Viewers are shared between servers by the real speed of each server, not by the number entered in the panel. No separate test is run: if the speed of pieces drops for most viewers at once, the total output at that moment is taken as the real limit and new viewers go to another server. After a while the limit is checked again
- A viewer who is already watching does not freeze either: if pieces come slowly, the player takes the next one from another server to compare, and if that is much faster, switches without stopping the film. If the viewer's own internet is slow, the server stays and the quality adapts
- When a server goes down, the player does not reopen the film and keeps what is already loaded
- If many people arrive at once, they do not all land on one server
- "Servers" shows the measured limit and whether a server cannot keep up

## 1.17.3

- A common picture for a series: shown for every episode in the player. An episode with its own uploaded picture keeps it, and without a common picture each episode shows its own
- A permanent link to the series picture: `/s/<series>.jpg`

## 1.17.2

- Closed two cases where an update could interrupt a video being processed. The running converter is no longer touched at all: it finishes its work and switches to the new version by itself. The check at the end of an update does not run ffmpeg at that time either and does not compete for memory
- The video window says exactly why a file takes long: for example, "key frames are too rare" or "in H.265 format"
- 4K files with 50/60 frames (H.264) are no longer re-encoded needlessly and are ready in minutes
- Processing of a replacement file can also be stopped and started again: the uploaded file is kept
- The frame rate is shown beside the quality only from 60 up (2160p60), a 50-frame video is just 2160p
- Tenths of a percent are shown at the start (0.3%), and the time left appears earlier

## 1.17.1

- If the internet drops or the server does not respond, the panel says so at once and shows what time the numbers on screen are from. Earlier the old percentage and "about 6 hours left" stayed as if nothing had happened
- The video window shows three stages: the file is uploaded, being processed, takes the old one's place. The list also says "New file uploaded, processing: 42%"
- Numbers refresh as soon as the connection returns, and when you come back to the panel from another app
- If the panel is opened without internet, a half-finished upload also continues when it returns

## 1.17.0

- An upload from the device does not ask for the file again after the page is closed or refreshed: it continues where it stopped when the panel is opened. A temporary copy of the file is kept in this browser and deleted after the upload. If the file is over 4 GB or the device is short of space, the file has to be chosen again as before
- After a long break the upload continues without pressing a button when the internet returns or you come back to the panel. Earlier the queue could get stuck
- It also reaches the end on slow and unstable internet: the size of the pieces follows the speed, and a hung request is not waited on for 3 minutes
- The phone screen stays on until the upload ends, also after switching to another app and back
- One file is not uploaded in two panel windows at once
- If the phone has removed the chosen file, the panel asks to choose it again instead of waiting as if the internet were down

## 1.16.0

- Search in "Videos" and "Series": by title and file name. Cyrillic and Latin, "o‘" and "o", case and word order make no difference
- Episodes are found too: "bo'ri 5", "2-fasl 3-qism", "s01e05". Pressing one in the results opens its window
- Sorting: newest, title, most watched, size. The choice is remembered in the browser
- "In progress" and "Error" buttons show only those being processed or stopped
- A long list opens 40 at a time, the panel does not slow down even with a thousand videos
- Search and season buttons inside a series with many episodes. The list keeps its place after opening an episode and returning
- Search and "Select all" in the windows for choosing uploaded videos and files on the server; search in the lists of the statistics and node windows

## 1.15.2

- While a file is being replaced, the percentage, speed and bar are in the "Videos" list itself. The list of series also says which episode is uploading and its percentage
- The upload percentage does not freeze after opening and closing a window
- If an upload from the device stops halfway, a "Resume" button appears: choose the same file and it continues. When replacing there is also "Another file"
- While a file is being replaced, the button to download again from the old link is hidden and the old link is not restarted

## 1.15.1

- A button in "Videos" deletes entries stopped with an error at once: tick the ones you want, open videos are not touched
- Errors 400 and 410 when downloading from a link are explained

## 1.15.0

- Press a server under "Servers" to see all its videos: being copied with a percentage, queued, failed, stopped and ready. One or all can be stopped and started again there
- The percentage of copying to another server is also shown in the "Videos" list and beside episodes

## 1.14.1

- The processing percentage is shown with a moving bar in the list of series, in the series window and in the episode itself. After a button is pressed the state refreshes in 3 seconds (it took up to 10)
- Under "Servers" the total disk size is shown beside the free space of each server

## 1.14.0

- "Stop" button: reprocessing, adding a quality or downloading from a link can be stopped at any time, and an open video stays as it is. In the series window everything can be stopped at once
- Copying a video in full to another server can be stopped and started again: in the video window, under the list of its servers. Serving through the cache continues

## 1.13.3

- On a node, `tasma` shows only its own commands, and the panel's files are not copied to it

## 1.13.2

- "Reprocess" is beside each episode in the series window, and all episodes can be queued at once. The old copies are shown until it is done
- In low-bitrate films the lower qualities differ clearly: each gets a share of the original bitrate that fits its size. For example, if the original is 1.4 Mbit/s, 720p is about 0.8 and 480p about 0.4 Mbit/s

## 1.13.1

- The bitrate of lower qualities is limited by that of the original file: the 720p copy of a low-bitrate film is not heavier than the original 1080p. Disk and bandwidth are saved

## 1.13.0

- Episodes are uploaded in the window of the series and are shown only there, not in the common "Videos" list. The upload and processing state is beside each episode
- If the file of a video or episode is wrong, "Replace the file" uploads the right one: from the device, a link or the folder on the server. The link, title, picture, statistics and place in the series do not change, and the old one is shown until the new one is ready
- A video uploaded earlier can be added to a series from its own window too. When choosing from uploaded videos, those whose titles match the series come first

## 1.12.1

- The window of a new video shows only qualities below its own. The original quality is determined while the file is still uploading

## 1.12.0

- The site name in the corner of the player: a screen recording shows where it came from. It is the name of the allowed site where the player is opened, or your own text. The text is small and faint, moves to another corner every two minutes and is hidden during ads. Turned on in Settings

## 1.11.0

- If the uploaded file itself is HEVC (H.265), it can also be served as is, without re-encoding, with HDR10 and HLG kept. Turned on in the window of each video, or in Settings for all new ones. HEVC is not made from files in other codecs
- An H.264 copy is always made too: the player chooses HEVC if the device can open it, and H.264 if it cannot or the internet is slow. The quality menu shows "1080p HEVC" or "2160p HDR"

## 1.10.0

- 5.1 audio is no longer turned into stereo, it is served as 5.1 and marked "5.1" in the player. For a video uploaded earlier, open it and press "Reprocess"

## 1.9.0

- Splitting into qualities is optional: a new video is made only in its original quality. Lower ones are chosen in the window of each video and can be added or removed at any time
- For all new videos to be split as before, there is a checkbox in Settings
- If the choice changes during processing, the work stops and continues with the new choice
- A quality can be added even if the original file is deleted

## 1.8.0

- Limits by region: videos open only in the chosen countries or are closed in them. For all videos in "Settings", for one video in its own window
- A viewer in a closed region sees a message instead of the player
- The country database is on the server itself and is updated weekly, the viewer's address is not sent anywhere

## 1.7.1

- Every server under "Servers", the panel server included, shows its CPU and RAM. Updated every 3 seconds

## 1.7.0

- Casting to a TV: AirPlay in Safari, Chromecast in Chrome (computer and Android). The TV takes the video from the server itself and the phone becomes a remote: pause, time, volume, language, next episode
- On a phone the bottom bar no longer covers "Try again" in the error window

## 1.6.3

- The quality button in the player also shows the current quality: "Auto (720p)"
- Coloured marks beside the qualities: HD (720p), FHD (1080p), 2K (1440p), 4K (2160p)
- Previous and next episode buttons for series: at the bottom on a computer, on both sides of the pause button on a phone

## 1.6.2

- Ads in a row are shown in the full size of the player. The "Ad 2/3" count is in the corner for VAST, and while the ad is loading for Yandex
- A button to turn the sound of a VAST ad off and on (the M key on a computer too). The choice carries over to the next ad in the row, and the film starts with its own sound

## 1.6.1

- Ads before the film play in a row: Yandex first, then several VAST ones, counted as "Ad 1/3", "2/3"
- Two separate numbers for VAST: how many before the film and how many more during it
- "Watch the sequence" button: tests all of them together in the panel and shows the result of each
- If another script of the site opens a new window on the first press, the ad at the start is not lost: it waits for the viewer to return
- Impressions are sent to the network even when the same VAST ad plays a second time

## 1.6.0

- Upload from a link: the server downloads the file itself and continues even if you close the page. Several links can be pasted at once, and it works for series too
- If the connection drops or the server restarts, the download continues where it stopped
- Public sharing links of Yandex Disk, Google Drive and Dropbox are accepted too
- A VAST ad is requested only once per break: some networks answered "no ad" to a second request
- "Test it" also shows which server gave which answer

## 1.5.0

- Ads in the player: Yandex (РСЯ) video ads and a VAST link of any network, both turned on and off in the panel
- For Yandex, enter the Page ID (partnerId), category and block ID (impId) or paste the ready code
- For VAST, enter the link and choose how many times it plays in a video
- "Test it" says why an ad did not play. If an ad does not load, the film goes on without waiting

## 1.4.3

- For videos with 50 or 60 frames per second, the frame rate is shown beside the quality, for example 1080p60

## 1.4.2

- The quality menu shows the current quality beside "Auto", for example "Auto (480p)"
- On a phone, buttons for 10 seconds back and forward appear on both sides of the pause button

## 1.4.1

- During an update the panel shows a coloured bar, the percentage and the current step
- Tapping the screen of a phone during playback shows a large pause button in the middle

## 1.4.0

- An uploaded video opens in its original quality at once, without waiting in the queue. Other qualities join the player when they are ready
- The original quality is not re-encoded even if several are chosen, only the lower ones are made
- A frame from the video is shown until playback starts, and it can be replaced with your own picture in the panel
- Every video has a permanent picture link: /v/ID.jpg
- The automatic frame is chosen from five places of the video, so dark frames are rarer

## 1.3.2

- Videos with a slightly different pixel ratio (for example 852x480) are not re-encoded either

## 1.3.1

- A video being processed no longer starts over when Ubuntu or Tasma is updated
- H.264 videos with one quality are not re-encoded, only split into pieces: ready sooner, with the same quality
- If memory is short, the converter switches to an economical way by itself and does not restart endlessly
- While the panel restarts, a page that refreshes by itself is shown instead of "502"

## 1.3.0

- Nodes: videos are kept and served by servers separate from the panel, a new server is connected with one command
- The load is shared: when the channel of a server fills up, other nodes serve the pieces being watched from their cache
- If a server goes down, the player continues from another one
- The panel and video links have separate domains: for example panel.example.com and video.example.com. The panel is not visible on the video domain
- When a domain changes, player codes with the old one keep working
- The channel, viewers and disk of every server in the statistics

## 1.2.0

- Statistics page: how many viewers there are now and how much bandwidth is in use
- Viewers, bandwidth, traffic and views for every video and series
- An "Update" button in the panel: a backup is made first, and if the new version does not work, the previous one returns

## 1.1.0

- The server's own domain and SSL are connected in the panel
- Episodes can be chosen in the player before the video starts

## 1.0.0

- The first version

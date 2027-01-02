<p align="center"><img src="docs/logo.png" width="128" alt="Tasma"></p>

# Tasma

**English** · [O‘zbekcha](README.uz.md) · [Қазақша](README.kk.md) · [Русский](README.ru.md) · [Беларуская](README.be.md) · [Українська](README.uk.md)

Video hosting that runs on your own server. Upload a film or a series and Tasma streams it as m3u8 (HLS), in several qualities if you want. Videos open only on the sites you allow.

![The panel on a computer, tablet and phone](docs/panel.jpg)

*Sample data.*

## Features

- **Any format:** MP4, MKV, AVI, MOV, TS, VOB, FLV, WebM and everything else ffmpeg can read.
- **5.1 and 7.1 audio:** served as it is in the file.
- **HEVC and HDR:** if your file is H.265, it can also be served as is. Devices that cannot open it get an H.264 copy.
- **Several qualities:** the original quality is always there. Choose lower ones (720p, 480p, 360p…) per video or automatically for all.
- **Opens at once:** an H.264 (avc1) video can be watched in its original quality right after the upload. Other qualities join the player when they are ready.
- **Graphics card (GPU):** if the server has an NVIDIA, Intel or AMD card, videos are processed on it several times faster. Tasma tests the card itself, and if it does not work, the processor does the job. New: so far tested without a real card.
- **Upload from a link:** paste a link to a file, Yandex Disk, Google Drive or Dropbox, and the server downloads it itself.
- **Picture:** a frame from the video or your own picture is shown until playback starts.
- **Subtitles:** text and image (Blu-ray, DVD) subtitles are taken from the file, and .srt, .ass, .vtt can be uploaded. Viewers choose them in the player.
- **AI subtitles:** the server listens to a film and writes subtitles with exact times by itself, free of charge and without sending anything anywhere. You check the text next to the video and show it in the player with a button. 21 languages, among them Uzbek, Russian, English and Kazakh. Off by default: the program and the model (about 500 MB) are installed when you agree in the panel, at least 4 GB of memory is needed.
- **Skip intro:** the intro of a series is found by comparing the sound of its episodes, and a button appears in the player.
- **Black bars:** bars burned into the file are detected and hidden without re-encoding.
- **Audio languages:** every audio track of the file is in the player menu. Names, order and the default one are set in the panel.
- **Series:** all seasons and episodes in one link and one player. Viewers pick an episode, otherwise the next one starts by itself.
- **Live channels:** TV channels, IP cameras and other streams (HTTP, HLS, UDP, RTP, RTMP, RTSP, SRT) are added by link and play on your site in the same player. Spare sources take over when the main one stops, and viewers can be allowed to rewind by up to 6 hours. A channel can also receive a broadcast from OBS, a camera or a phone and record it, show your own videos around the clock by a programme, and be broadcast to social networks at the same time. For a webinar it gets a page of its own with a countdown, chat, questions, polls and raised hands. Guests can speak in a webinar from their browser, without installing anything, and a viewer who raised a hand can be called on air.
- **Player styles:** five looks, with your own colours and rounding, previewed live.
- **Technical information:** the quality menu can show the codec, bitrate, speed and which server the video comes from, how fast it started and the last stalls, server changes and errors. It is turned on in the settings.
- **Regions:** show videos only in chosen countries or close them in some, for everything or per video.
- **Search engines:** Google and Yandex can show the page of your site with the picture and length of the video. The video sitemap and the markup for the page are ready-made.
- **TV:** AirPlay (Safari) and Chromecast (Chrome) right from the player.
- **Ads:** Yandex (РСЯ) video ads and VAST links are connected in the panel. They play in a row before the film ("Ad 1/3") and one at a time during it.
- **Allowed domains:** the player does not open on other sites, and m3u8 addresses are signed and temporary. This stops other sites from embedding and hotlinking your videos; it does not identify viewers and is not a login: anyone who can open your page can watch.
- **Several servers:** videos can live on servers separate from the panel. When a channel fills up, the load is shared, and if a server goes down, the player moves to another one. A piece that is late from one server is also asked from another.
- **Viewers help each other (P2P):** those who watch the same film, series episode, recording or broadcast (a live or 24/7 channel, a webinar) at the same time can pass ready pieces to each other, so less traffic leaves the servers. Off by default. It works in browsers that play through the site's player; it does not work in the own player of iPhones with iOS older than 17.1 or when the video is cast to a TV. Computers pass pieces on; an Android phone or tablet does so only on Wi-Fi with enough battery, and iPhones, iPads and devices on mobile data only receive.
- **Statistics:** live viewers and bandwidth in total, per video and per series, with 30 days of history.
- **Search:** by title, episode or file name, Cyrillic and Latin alike, with sorting and filters.
- **Languages:** the panel and the player speak English, Uzbek, Kazakh, Russian, Belarusian and Ukrainian. Light and dark themes.
- **Large files:** an interrupted upload continues where it stopped. SFTP works too.

![Player styles: strip, standard, top menus, side panel, calm](docs/player.jpg)

## Installation

You need a clean Ubuntu 22.04, 24.04 or 26.04 server and two subdomains whose DNS A records point to its IP address:

- `panel.example.com` – the panel, viewers never see this address
- `video.example.com` or `cdn.example.com` – links placed on sites (optional: without it, links use the panel domain)

If your hosting has its own firewall, open TCP ports 80 and 443 there. The exchange between viewers (P2P) also needs UDP port 3478, on the nodes too. To receive broadcasts on the panel server: TCP 1935 (OBS), UDP 8890 (SRT) and TCP and UDP 8189 (phone and browser). The live section is off on a new server: nothing for it is installed and these ports stay closed until you turn it on in the panel, under “Live”. Webinar guests use TCP 7881 and UDP 7882, which are opened together with the others.

```bash
curl -fsSL https://raw.githubusercontent.com/okebrat/Tasma/main/install.sh | sudo bash
```

The installer asks for the domain. If it is not ready, leave it empty: the panel opens at `http://SERVER_IP` and you connect the domain there. Tasma gets the SSL certificate (Let's Encrypt) by itself. At the end you see the panel address and password.

Then in the panel:

1. Choose the language and sign in.
2. Under **Domains**, connect the panel domain and the video links domain (if you did not enter them during installation) and add the sites where videos will be placed.
3. Under **Videos**, upload a file and wait until it is ready.
4. Open the video, copy its embed code and paste it into your site.

Without a domain the panel works over HTTP and the password is sent unprotected. Change the password in the settings after connecting the domain.

## Several servers

When one server's channel is not enough, add nodes. In the panel open **Servers**, press "Add server", enter the new server's domain (for example `n1.example.com`, with its A record pointing to the new server) and run the given command on that clean Ubuntu server.

- Files are uploaded to the panel server, processed there and then copied to the node by themselves.
- Links on your site do not change. The panel decides which server each viewer gets.
- A permanent copy is kept on one server (or as many as you choose). When its channel is over 60% full, the other nodes serve the pieces being watched from their cache: each piece is taken from the server with the copy only once. A piece that nobody has asked for in an hour is deleted from the cache, so the disk empties as viewers leave; permanent copies stay.
- A node has no panel, ffmpeg or database, only nginx and a small service. When the panel is updated, nodes update themselves too.

## Updating

When the panel says there is a new version, press "Update" under **Settings**. Or on the server:

```bash
sudo tasma update
```

Videos, series, domains, settings and the password stay in place. The program and the database are backed up first (`/var/backups/tasma`, the last 5 are kept). The new version checks itself, and if it does not work, or the update is cut off halfway, the previous one comes back by itself. The new version is downloaded over HTTPS from the project's GitHub page; it has no separate signature.

## Moving to a new server

All commands are run on the new server. First install Tasma there as usual and leave the domain empty.

```bash
sudo tasma move OLD_SERVER_IP    # copies in the background, the old site keeps working
sudo tasma move                  # progress
sudo tasma move finish           # takes the latest changes and switches to this server
```

Then point the domains' A records to the new server's IP address. Until DNS is updated, the old server passes requests on to the new one. If anything fails during the switch, the old server keeps working as before. At the end: `sudo tasma move clean`.

## If the panel server is lost

A daily backup of the database is kept on every node (`/var/lib/tasma/backup`, one copy, without the videos). Install Tasma on a new server and run there:

```bash
sudo tasma restore NODE_IP
```

Then connect the domains to this server. Videos that have a copy on a node open at once. For the others the file has to be uploaded again, and links on your site do not change.

## Commands

| Command | What it does |
| --- | --- |
| `sudo tasma password` | change the panel password |
| `sudo tasma move OLD_IP` | move the panel from the old server to this new one |
| `sudo tasma domain panel.example.com` | change the panel domain and get SSL (also in the panel) |
| `sudo tasma video-domain video.example.com` | change the video links domain (also in the panel) |
| `sudo tasma ssl` | request the SSL certificate again |
| `sudo tasma ai on` / `off` | install or remove AI subtitles (also in the panel) |
| `sudo tasma rollback` | go back to the version before the last update |
| `sudo tasma test` | check that everything works |
| `sudo tasma status` | state of the services and disk |
| `sudo tasma logs` | latest log lines |

## Good to know

- **Time:** on a server with 2 cores, a 1080p film takes about its own length or a little longer to process. More cores make it faster. A graphics card makes it several times faster.
- **Graphics card:** you install the NVIDIA driver yourself: `sudo ubuntu-drivers install`, then restart the server. For Intel and AMD Tasma installs what is needed.
- **Live channels:** a source in H.264 is passed on as is and puts almost no load on the server. Other formats and each lower quality are converted all the time while the channel is on. Without rewinding the last minutes are kept in memory, about 60 MB per channel.
- **Receiving and social networks:** an IP camera behind a home router is not reachable by its link from outside: forward its port on the router, or let the camera send to Tasma itself over RTMP or SRT (the channel type “From OBS, a camera or a phone”). Instagram gives a new stream key for every broadcast, so it is not suited to a 24/7 channel. TikTok gives a server and a key not to every account. Rebroadcasting someone else’s TV channel to social networks can get the account restricted for copyright.
- **Memory:** 2 GB of RAM for 1080p, at least 4 GB for 4K.
- **Network:** a re-encoded 1080p takes up to 5 Mbit/s per viewer. The original quality is usually served as is, with the bitrate of your file.
- **Statistics:** no IP addresses or personal data of viewers are stored, each opened page is counted by a random mark.
- **P2P:** viewers who exchange connect directly, so one can find the other's IP address in the browser. Tasma deletes these addresses in about a minute. It works only on `https://` sites.
- **Protection:** this is not DRM. It stops simple copying, but not screen recording or special software.

## Structure

- `app/` – panel and player (`app.py`), converter (`worker.py`, graphics card in `gpu.py`), live channels (`live.py`, receiving in `ingest.py`, programme in `schedule.py`, social networks in `push.py`, webinar page in `talk.py`, webinar guests in `kit.py`), speech recognition for AI subtitles (`ai.py`, installer `aiset.py`), statistics (`stats.py`), servers (`cluster.py`, `node.py`, speed measuring in `probe.py`, exchange between viewers in `p2p.py`)
- `app/lang/` – translations; the source text (English) is in the code itself
- `deploy/` – the `tasma` command and systemd services
- `tests/` – tests, including a real Chrome against an installed server

The player uses [hls.js](https://github.com/video-dev/hls.js), which is downloaded during installation.

AI subtitles use [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) (Apache 2.0), [GigaAM Multilingual](https://github.com/salute-developers/GigaAM) (MIT) and [Silero VAD](https://github.com/snakers4/silero-vad) (MIT), which are downloaded only when you turn them on.

## License

Tasma is free to use, change and distribute under the [MIT license](LICENSE).

Author: [okebrat](https://github.com/okebrat)\
Independent tests: Codex (GPT-6 Astra), [reports](tests/NATIJA.md)

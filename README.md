# Tasma

O'z serveringizda ishlaydigan video xosting. Film yoki serialni yuklaysiz, Tasma uni bir nechta sifatga ajratib, m3u8 (HLS) formatda uzatadi. Video faqat siz ruxsat bergan saytlarda ochiladi.

## Imkoniyatlar

- **Har qanday format:** MP4, MKV, AVI, MOV, TS, VOB, FLV, WebM va ffmpeg taniydigan boshqa formatlar.
- **Bir nechta sifat:** videoning o'z sifati va undan pastdagilari (1080p, 720p, 480p, 360p) avtomatik tayyorlanadi.
- **Ovoz tillari:** fayl ichidagi barcha ovoz yo'laklari player menyusida chiqadi. Nomi, tartibi va boshida yoqiladigani panelda o'zgartiriladi.
- **Seriallar:** barcha fasl va qismlar bitta havolada, bitta playerda. Keyingi qism o'zi boshlanadi.
- **Domen ruxsati:** ro'yxatda yo'q saytda player ochilmaydi, m3u8 manzillar imzolangan va vaqtinchalik.
- **Katta fayllar:** yuklash uzilsa, qolgan joyidan davom etadi. SFTP orqali ham qo'shish mumkin.

## O'rnatish

Kerak: toza Ubuntu 22.04, 24.04 yoki 26.04 server va DNS A yozuvi shu serverga yo'naltirilgan domen (masalan `video.sayt.uz`).

```bash
curl -fsSL https://raw.githubusercontent.com/okebrat/Tasma/main/install.sh | sudo bash -s -- video.sayt.uz email@sayt.uz
```

Email SSL sertifikat (Let's Encrypt) xabarlari uchun, yozmasangiz ham bo'ladi. Oxirida panel manzili va paroli chiqadi.

Keyin panelda:

1. **Domenlar** bo'limida video qo'yiladigan saytni qo'shing.
2. **Videolar** bo'limida faylni yuklang va tayyor bo'lishini kuting.
3. Videoni ochib, "Saytga qo'yish kodi"ni nusxalang va saytingizga joylang.

## Yangilash

```bash
sudo tasma update
```

Videolar, sozlamalar va parol joyida qoladi.

## Buyruqlar

| Buyruq | Vazifasi |
| --- | --- |
| `sudo tasma password` | panel parolini almashtirish |
| `sudo tasma domain video.sayt.uz` | server domenini almashtirish va SSL olish |
| `sudo tasma ssl` | SSL sertifikatni qayta so'rash |
| `sudo tasma test` | hammasi ishlayotganini tekshirish |
| `sudo tasma status` | xizmatlar holati va disk |
| `sudo tasma logs` | oxirgi yozuvlar |

## Bilib qo'ying

- **Vaqt:** 2 yadroli serverda 1080p film taxminan o'z davomiyligicha yoki undan biroz uzoqroq tayyorlanadi. Yadro ko'p bo'lsa, tezroq.
- **Xotira:** 1080p uchun 2 GB, 4K uchun kamida 4 GB RAM.
- **Tarmoq:** 1080p da bir tomoshabinga 5 Mbit/s gacha ketadi.
- **Himoya:** bu DRM emas. Oddiy ko'chirishning oldini oladi, lekin ekrandan yoki maxsus dastur bilan yozib olishni to'liq to'smaydi.

## Tuzilishi

- `app/` – panel, player (`app.py`) va konvertor (`worker.py`)
- `deploy/` – `tasma` buyrug'i va systemd xizmatlari
- `tests/` – o'rnatilgan serverni haqiqiy Chrome orqali tekshiradigan sinov

Player [hls.js](https://github.com/video-dev/hls.js) kutubxonasidan foydalanadi, u o'rnatish paytida yuklab olinadi.

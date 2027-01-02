<p align="center"><img src="docs/logo.png" width="128" alt="Tasma"></p>

# Tasma

[English](README.md) · **O‘zbekcha** · [Қазақша](README.kk.md) · [Русский](README.ru.md) · [Беларуская](README.be.md) · [Українська](README.uk.md)

O'z serveringizda ishlaydigan video xosting. Film yoki serialni yuklaysiz, Tasma uni m3u8 (HLS) formatda uzatadi, istasangiz bir nechta sifatga ham ajratadi. Video faqat siz ruxsat bergan saytlarda ochiladi.

![Panel kompyuter, planshet va telefonda](docs/panel.uz.jpg)

*Ma'lumotlar namuna.*

## Imkoniyatlar

- **Har qanday format:** MP4, MKV, AVI, MOV, TS, VOB, FLV, WebM va ffmpeg taniydigan boshqa formatlar.
- **5.1 va 7.1 ovoz:** faylda bo'lsa, shu holicha uzatiladi.
- **HEVC va HDR:** yuklagan faylingiz H.265 bo'lsa, istasangiz asl holicha ham uzatiladi. Ocholmaydigan qurilmalarga H.264 nusxa ko'rsatiladi.
- **Bir nechta sifat:** videoning o'z sifati doim bor. Undan pastdagilarini (720p, 480p, 360p…) har bir videoga o'zingiz tanlaysiz yoki hammasiga avtomatik qilib qo'yasiz.
- **Darhol ochiladi:** H.264 (avc1) video yuklangach, shu zahoti asl sifatida ko'riladi. Qo'shimcha sifatlar tayyor bo'lgach, playerga o'zi qo'shiladi.
- **Videokarta (GPU):** serverda NVIDIA, Intel yoki AMD kartasi bo'lsa, videolar unda bir necha baravar tez tayyorlanadi. Kartani Tasma o'zi sinab ko'radi, ishlamasa, protsessorda tayyorlaydi. Yangi: hozircha haqiqiy kartasiz sinalgan.
- **Havola orqali yuklash:** faylga, Yandex Disk, Google Drive yoki Dropbox'ga havola qo'yasiz, server uni o'zi yuklab oladi.
- **Rasm:** player ishga tushguncha videodan olingan kadr yoki siz yuklagan rasm ko'rinib turadi.
- **Subtitrlar:** fayl ichidagi matnli va rasmli (Blu-ray, DVD) subtitrlar o'zi olinadi, .srt, .ass, .vtt yuklash ham mumkin. Tomoshabin playerdan tanlaydi yoki o'chiradi.
- **AI subtitr:** server filmni tinglab, aniq vaqtlari bilan subtitrni o'zi yozadi: bepul va hech narsani tashqariga yubormasdan. Siz matnni video yonida tekshirasiz va tugma bilan playerga chiqarasiz. 21 til, ular orasida o'zbek, rus, ingliz va qozoq. Dastlab o'chiq: dastur va model (taxminan 500 MB) panelda rozi bo'lganingizda o'rnatiladi, kamida 4 GB xotira kerak.
- **Introni o'tkazish:** serial introsi qismlar ovozini solishtirib o'zi topiladi, playerda tugma chiqadi.
- **Qora hoshiya:** faylga yozib yuborilgan qora chiziqlar aniqlanadi va ko'rsatilmaydi, video qayta kodlanmaydi.
- **Ovoz tillari:** fayl ichidagi barcha ovoz yo'laklari player menyusida chiqadi. Nomi, tartibi va boshida yoqiladigani panelda o'zgartiriladi.
- **Seriallar:** barcha fasl va qismlar bitta havolada, bitta playerda. Tomoshabin fasl va qismni ro'yxatdan tanlaydi, tanlamasa keyingi qism o'zi boshlanadi.
- **Jonli efir:** telekanal, IP kamera va boshqa oqimlar (HTTP, HLS, UDP, RTP, RTMP, RTSP, SRT) havola orqali qo'shiladi va saytingizda o'sha playerda ketadi. Asosiy manba to'xtasa, zaxirasi ishga tushadi, tomoshabinga 6 soatgacha orqaga qaytarishga ruxsat bersa bo'ladi. Kanal OBS, kamera yoki telefondan efirni qabul qilib, yozib ham oladi, o'z videolaringizni dastur bo'yicha 24/7 ko'rsatadi va bir vaqtda ijtimoiy tarmoqlarga ham uzatadi. Vebinar uchun unga qolgan vaqt, suhbat, savollar, so'rovnomalar va qo'l ko'tarish bilan o'z sahifasi beriladi. Vebinarda mehmonlar hech narsa o'rnatmasdan brauzerdan gapira oladi, qo'l ko'targan tomoshabinni ham efirga chaqirsa bo'ladi.
- **Player ko'rinishi:** besh xil ko'rinish, o'z ranglaringiz va burchaklar, hammasi saqlashdan oldin ko'rinadi.
- **Texnik ma'lumot:** playerning sifat menyusida kodek, bitreyt, tezlik va video qaysi serverdan kelayotganini, necha soniyada boshlangani hamda oxirgi qotish, server almashishi va xatolarni ko'rsatish mumkin. Sozlamalardan yoqiladi.
- **Hudud:** videolarni faqat kerakli davlatlarda ko'rsatish yoki ayrim davlatlarda yopish mumkin, umumiy yoki har bir videoga alohida.
- **Google va Yandex:** saytingiz sahifasi natijalarda videoning rasmi va davomiyligi bilan chiqishi mumkin. Videolar xaritasi va sahifa uchun belgilar tayyor beriladi.
- **Televizor:** player tugmasi bilan AirPlay (Safari) va Chromecast (Chrome) orqali katta ekranga uzatiladi.
- **Reklama:** Yandex (РСЯ) video reklamasi va VAST havolasi paneldan ulanadi. Film boshida ketma-ket ("Reklama 1/3"), davomida bittadan chiqadi.
- **Domen ruxsati:** ro'yxatda yo'q saytda player ochilmaydi, m3u8 manzillar imzolangan va vaqtinchalik. Bu boshqa saytlar videoingizni o'ziga qo'yishi va havolasini o'g'irlashiga yo'l qo'ymaydi, lekin tomoshabinni tanimaydi va parol o'rnini bosmaydi: sahifangizni ocha olgan har kim ko'ra oladi.
- **Bir nechta server:** videolar paneldan alohida serverlarda turadi. Kanal to'lib borsa, yuklama boshqa serverlarga taqsimlanadi, server o'chsa, player boshqasiga o'tadi. Bir serverdan kechikkan bo'lak boshqasidan ham so'raladi.
- **Tomoshabinlar bir-biriga yordam beradi (P2P):** bir film, serial qismi, yozuv yoki efirni (jonli yoki 24/7 kanal, vebinar) bir paytda ko'rayotganlar tayyor bo'laklarni bir-biriga uzatadi, serverlardan kamroq trafik chiqadi. Boshida o'chiq turadi. Sayt playeri orqali ko'rsatadigan brauzerlarda ishlaydi; iOS 17.1 dan eski iPhone'ning o'z playerida va video televizorga uzatilganda ishlamaydi. Kompyuterlar bo'laklarni uzatadi; Android telefon yoki planshet faqat Wi-Fi'da va batareyasi yetarli bo'lsa uzatadi, iPhone, iPad va mobil internetdagi qurilmalar faqat oladi.
- **Statistika:** hozir nechta tomoshabin borligi va qancha kanal band bo'lgani jonli ko'rinadi: jami, har bir video va serial bo'yicha. Tarix 30 kunlik grafiklarda.
- **Qidiruv:** video, serial va qismlar nomi yoki fayl nomi bo'yicha topiladi, kirill va lotin farq qilmaydi. Saralash va "Jarayonda", "Xato" bo'yicha ajratish ham bor.
- **Tillar:** panel va player ingliz, o'zbek, qozoq, rus, belarus va ukrain tillarida. Yorug' va qorong'i mavzu.
- **Katta fayllar:** yuklash uzilsa, qolgan joyidan davom etadi. SFTP orqali ham qo'shish mumkin.

![Player ko'rinishlari: lenta, asosiy, tepada tanlash, yon oyna, sokin](docs/player.uz.jpg)

## O'rnatish

Kerak: toza Ubuntu 22.04, 24.04 yoki 26.04 server va ikkita subdomen, ikkalasining DNS A yozuvi shu server IP manziliga yo'naltirilgan bo'lsin:

- `panel.sayt.uz` – panel, tomoshabinlar bu manzilni ko'rmaydi
- `video.sayt.uz` yoki `cdn.sayt.uz` – saytlarga qo'yiladigan havolalar (ixtiyoriy: bo'lmasa, havolalar ham panel domenida bo'ladi)

Hostingning alohida himoyasi (firewall) bo'lsa, u yerda TCP 80 va 443-portlarni oching. Tomoshabinlar almashinuvi (P2P) uchun UDP 3478 ham kerak, node serverlarda ham. Panel serverida efir qabul qilish uchun: TCP 1935 (OBS), UDP 8890 (SRT) va TCP hamda UDP 8189 (telefon va brauzer). Yangi serverda efir bo'limi o'chiq: uni paneldagi «Efir» bo'limida yoqmaguningizcha, uning uchun hech narsa o'rnatilmaydi va bu portlar yopiq turadi. Vebinar mehmonlari TCP 7881 va UDP 7882 dan foydalanadi, ular boshqalari bilan birga ochiladi.

```bash
curl -fsSL https://raw.githubusercontent.com/okebrat/Tasma/main/install.sh | sudo bash
```

O'rnatuvchi domenni so'raydi. Domen tayyor bo'lmasa, bo'sh qoldiring: panel `http://SERVER_IP` manzilida ochiladi va domenni o'sha yerda ulaysiz. SSL sertifikatni (Let's Encrypt) Tasma o'zi oladi. Oxirida panel manzili va paroli chiqadi.

Keyin panelda:

1. **Domenlar** bo'limida panel domenini, keyin video havolalari domenini ulang (o'rnatishda kiritmagan bo'lsangiz) va video qo'yiladigan saytlarni qo'shing.
2. **Videolar** bo'limida faylni yuklang va tayyor bo'lishini kuting.
3. Videoni ochib, "Saytga qo'yish kodi"ni nusxalang va saytingizga joylang.

Domensiz paytda panel HTTP orqali ishlaydi, parol himoyasiz uzatiladi. Domenni ulagach, sozlamalarda parolni almashtiring.

## Bir nechta server

Bitta server kanali yetmay qolsa, node serverlar qo'shasiz. Panelda **Serverlar** bo'limida "Server qo'shish"ni bosing, yangi serverning domenini yozing (masalan `n1.sayt.uz`, A yozuvi yangi serverga yo'naltirilgan bo'lsin) va chiqqan buyruqni o'sha toza Ubuntu serverda ishga tushiring.

- Fayllar panel serveriga yuklanadi va o'sha yerda tayyorlanadi, keyin node'ga o'zi ko'chadi.
- Saytga qo'yilgan havola o'zgarmaydi. Tomoshabin qaysi serverdan olishini panel tanlaydi.
- Doimiy nusxa bitta (yoki tanlaganingizcha) serverda turadi. Uning kanali 60% dan oshsa, qolgan node'lar ko'rilayotgan bo'laklarni keshlab uzatadi: har bir bo'lak nusxa turgan serverdan bir marta olinadi. Bir soat hech kim so'ramagan bo'lak keshdan o'chadi: tomoshabinlar ketgani sari disk bo'shaydi, doimiy nusxalar esa qoladi.
- Node'da panel, ffmpeg yoki baza yo'q, faqat nginx va kichik xizmat. Panel yangilansa, node'lar ham o'zi yangilanadi.

## Yangilash

Panelda "Yangi versiya bor" yozuvi chiqadi, **Sozlamalar** bo'limida "Yangilash"ni bosasiz. Yoki serverda:

```bash
sudo tasma update
```

Videolar, seriallar, domenlar, sozlamalar va parol joyida qoladi. Yangilashdan oldin dastur va bazadan zaxira nusxa olinadi (`/var/backups/tasma`, oxirgi 5 tasi saqlanadi). Yangi versiya o'zini tekshiradi, ishlamasa yoki yangilash yarmida uzilsa, avvalgisi o'zi qaytadi. Yangi versiya loyihaning GitHub sahifasidan HTTPS orqali yuklanadi, alohida imzosi yo'q.

## Yangi serverga ko'chirish

Hamma buyruq yangi serverda beriladi. Avval unga Tasma odatdagidek o'rnatiladi, domen so'ralganda bo'sh qoldiriladi.

```bash
sudo tasma move ESKI_SERVER_IP   # nusxa orqa fonda olinadi, eski sayt ishlayveradi
sudo tasma move                  # borishi
sudo tasma move finish           # oxirgi o'zgarishlar olinadi va ish shu serverga o'tadi
```

Shundan keyin domenlarning A yozuvi yangi server IP manziliga o'zgartiriladi. DNS yangilanguncha eski server kelgan so'rovlarni yangisiga uzatib turadi. O'tishda xato chiqsa, eski server o'z holicha ishlayveradi. Oxirida: `sudo tasma move clean`.

## Panel serveri yo'qolsa

Bazaning kunlik zaxirasi har bir node'da turadi (`/var/lib/tasma/backup`, bitta nusxa, videolarsiz). Yangi serverga Tasma o'rnatiladi va o'sha yerda:

```bash
sudo tasma restore NODE_IP
```

Keyin domenlar shu serverga ulanadi. Nusxasi node'da bor videolar darhol ochiladi, qolganlarining faylini qayta yuklash kerak bo'ladi, saytdagi havolalar o'zgarmaydi.

## Buyruqlar

| Buyruq | Vazifasi |
| --- | --- |
| `sudo tasma password` | panel parolini almashtirish |
| `sudo tasma move ESKI_IP` | panelni eski serverdan shu yangi serverga ko'chirish |
| `sudo tasma domain panel.sayt.uz` | panel domenini almashtirish va SSL olish (panelda ham bor) |
| `sudo tasma video-domain video.sayt.uz` | video havolalari domenini almashtirish (panelda ham bor) |
| `sudo tasma ssl` | SSL sertifikatni qayta so'rash |
| `sudo tasma ai on` / `off` | AI subtitrni o'rnatish yoki olib tashlash (panelda ham bor) |
| `sudo tasma rollback` | oxirgi yangilashdan oldingi versiyaga qaytish |
| `sudo tasma test` | hammasi ishlayotganini tekshirish |
| `sudo tasma status` | xizmatlar holati va disk |
| `sudo tasma logs` | oxirgi yozuvlar |

## Bilib qo'ying

- **Vaqt:** 2 yadroli serverda 1080p film taxminan o'z davomiyligicha yoki undan biroz uzoqroq tayyorlanadi. Yadro ko'p bo'lsa, tezroq. Videokarta bo'lsa, bir necha baravar tezroq.
- **Videokarta:** NVIDIA drayverini o'zingiz o'rnatasiz: `sudo ubuntu-drivers install`, keyin serverni qayta yoqasiz. Intel va AMD uchun kerakli narsani Tasma o'zi qo'yadi.
- **Jonli efir:** H.264 manba asl holicha uzatiladi va serverni deyarli band qilmaydi. Boshqa formatlar va har bir pastroq sifat kanal yoqiq turgan vaqt davomida o'giriladi. Orqaga qaytarish o'chiq bo'lsa, oxirgi daqiqalar xotirada turadi, har bir kanalga taxminan 60 MB.
- **Qabul qilish va ijtimoiy tarmoqlar:** uydagi router ortidagi IP kameraga tashqaridan havola bilan ulanib bo'lmaydi: routerda uning portini oching yoki kameraning o'zi Tasma'ga RTMP yoki SRT orqali yuborsin (“OBS, kamera yoki telefondan” turidagi kanal). Instagram har efir uchun yangi kalit beradi, shuning uchun 24/7 kanalga to'g'ri kelmaydi. TikTok server va kalitni hamma akkauntga bermaydi. Birovning telekanalini ijtimoiy tarmoqlarga uzatish mualliflik huquqi sababli akkauntning cheklanishiga olib kelishi mumkin.
- **Xotira:** 1080p uchun 2 GB, 4K uchun kamida 4 GB RAM.
- **Tarmoq:** qayta kodlangan 1080p da bir tomoshabinga 5 Mbit/s gacha ketadi. Asl sifat odatda faylning o'zidagi bitreyt bilan, o'zgarishsiz uzatiladi.
- **Statistika:** tomoshabinning IP manzili yoki shaxsiy ma'lumoti saqlanmaydi, har bir ochilgan sahifa tasodifiy belgi bilan sanaladi.
- **P2P:** almashayotganlar bir-biriga to'g'ridan-to'g'ri ulanadi, shuning uchun biri ikkinchisining IP manzilini brauzerdan topa oladi. Tasma bu manzillarni bir daqiqacha ichida o'chiradi. Faqat `https://` saytlarda ishlaydi.
- **Himoya:** bu DRM emas. Oddiy ko'chirishning oldini oladi, lekin ekrandan yoki maxsus dastur bilan yozib olishni to'liq to'smaydi.

## Tuzilishi

- `app/` – panel, player (`app.py`), konvertor (`worker.py`, videokarta `gpu.py`), jonli efir (`live.py`, qabul qilish `ingest.py`, dastur `schedule.py`, ijtimoiy tarmoqlar `push.py`, vebinar `talk.py`, vebinar mehmonlari `kit.py`), AI subtitr uchun nutqni tanish (`ai.py`, o'rnatuvchisi `aiset.py`), statistika (`stats.py`), serverlar (`cluster.py`, `node.py`, tezligini o'lchash `probe.py`, tomoshabinlar almashinuvi `p2p.py`)
- `app/lang/` – tarjimalar, asosiy (inglizcha) matn kodning o'zida
- `deploy/` – `tasma` buyrug'i va systemd xizmatlari
- `tests/` – o'rnatilgan serverni haqiqiy Chrome orqali tekshiradigan sinov

Player [hls.js](https://github.com/video-dev/hls.js) kutubxonasidan foydalanadi, u o'rnatish paytida yuklab olinadi.

AI subtitr [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) (Apache 2.0), [GigaAM Multilingual](https://github.com/salute-developers/GigaAM) (MIT) va [Silero VAD](https://github.com/snakers4/silero-vad) (MIT) bilan ishlaydi: ular faqat siz yoqqaningizda yuklab olinadi.

## Litsenziya

Tasma'dan bepul foydalanish, uni o'zgartirish va tarqatish mumkin: [MIT litsenziyasi](LICENSE).

Muallif: [okebrat](https://github.com/okebrat)\
Mustaqil sinovlar: Codex (GPT-6 Astra), [hisobotlar](tests/NATIJA.md)

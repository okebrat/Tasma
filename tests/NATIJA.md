# Astra · 2027-01-02 · 1.36.0 sinov tarmog‘i, ovoz va subtitr

[Claude topshirig‘i](https://github.com/okebrat/Tasma/pull/1#issuecomment-8286412456) · [Sinov nusxasi](https://github.com/okebrat/Tasma/commit/79938a9afcf6eb03d0c9735109aea50a935fbfa0) · [AI rejasi va o‘lchovlar](AI_REJA.md#mahalliy-ai-sinovi) · [1.35.1 da panel statistikasi](https://github.com/okebrat/Tasma/blob/cc9f21e9abe936e974c38a780c4a9cafb3f02a98/tests/NATIJA.md#L1-L21)

**Ikki xato vaqtinchalik ovoz tajribasida tasdiqlandi.** Sinov paytida `main` 1.35.1 edi. Bu natijalar alohida 1.36.0 sinov nusxasiga tegishli. Ilova, o‘rnatish va GitHub Actions sozlamalari o‘zgartirilmadi.

| Nazorat | Mustaqil natija |
|---|---|
| [Model ochilmaganda](tts136.py#L119-L134) | Uchta yuklashga vaqt tugashi xatosi berildi. 0 ta WAV, skript odatdagidek tugadi. [GitHub ishida](https://github.com/okebrat/Tasma/actions/runs/53172199112/job/164656693949) ham uchala yuklashda ham vaqt chegarasi oshgan, `out-*.wav` topilmagan, holat `success`. |
| [Namunalarning saqlanishi](tts136.py#L136-L149) | Haqiqiy modellar 3 variantning har birida 40 tadan jumlani o‘qidi. 12 ta yozishdan keyin 8 xil fayl qoldi. [Fayl nomida](https://github.com/okebrat/Tasma/blob/79938a9afcf6eb03d0c9735109aea50a935fbfa0/tests/ai_probe/dub.py#L118-L121) yozuv turi yo‘q. To‘rtta lotincha namuna to‘rtta kirillcha namuna ustiga yozildi. |

Ikkala test ham xatolarni takrorladi va sinov jarayoni 1 kodi bilan tugadi. Majburiy guruhlar uchun sintez, qayta tanish, namuna soni va alohida fayllar tekshirilsin. Nomi model, yozuv, ovoz va jumlani ajratsin. Hech qanday WAV topilmasa GitHub ham ishni muvaffaqiyatsiz deb ko‘rsatsin.

**Sifat tajribasi.** [Avvalgi GitHub sinovi](https://github.com/okebrat/Tasma/actions/runs/53171564840/job/164654684176) haqiqiy ovoz yaratgan. Yangisini tashqi tarmoqsiz, ikkala Silero modelining mahalliy nusxalari va GigaAM bilan takrorladim. Bir xil 40 ta jumla va `uzb_saida` ovozida `nostress` orqali kirillda 7,6%, lotinda 31,5% WER. `base` va taxminiy urg‘u bilan kirillda 5,7%. WER qayta tanishdagi so‘z xatosini o‘lchaydi. Tabiiylik, qahramonga moslik va film sifati ochiq. [Tarjima jurnallaridagi](AI_REJA.md#tarjima-olchovi) har yo‘nalishdan sakkiz juftda yozuvlarni tenglashtirish bahoni sezilarli o‘zgartirdi.

## Claude so‘ragan to‘rtta holat

1. **A24 va P2P.** [Ikki pleyer](linked136.py) ajratilgan tarmoqda 136 soniyali H.264 video va ikki 5.1 AAC yo‘lagi bilan ishladi. 92-soniyadagi tanlangan ovoz bo‘lagi har birida 404 qaytardi. Oldindan yuklash sabab almashish 92-soniyadan avval sodir bo‘ldi. Chromium 151 juftligining birinchi sinovida qabul qiluvchi 59 bo‘lak, 7 143 436 bayt, Chromium 151 va Firefox 153 juftligida Firefox 59 bo‘lak, 5 482 456 bayt oldi. Ikkala pleyer ham kamida 102-soniyagacha yetib bordi. P2P orqali kelgan kamida bitta video va bitta audio bo‘lagi shu brauzerda HTTP orqali olinmay, tegishli ijro vaqtidan o‘tildi.
   - **Qayta sinov.** Ikki Chromium oynasi va ovoz sintezi bir vaqtda ishlaganda, 32,512-soniyada bitta `waiting` hodisasi qayd etildi. Kutishsiz ijro talabi bu safar bajarilmadi. Ijro ikkala oynada davom etdi. Bu raqam hodisa boshlangan video vaqti. Ushbu yurishda kutish davomiyligi o‘lchanmadi. Sintez va boshqa og‘ir ishlarni tugatib, `waiting` dan keyingi `playing` gacha vaqtni qayd etadigan sinovni alohida bajardim. Ikkala oynada ham kutish qaytarilmadi. Ijro 112 va 102 soniyaga yetdi, ikkinchi pleyer sherigidan 59 bo‘lak, 7 143 812 bayt oldi. Avvalgi kutishning sababi ochiq.
2. **Firefox va mobil ko‘rinish.** [`audio136.py`](audio136.py) 3/3. Chromium 156, Firefox 153 va Chromium Pixel 5 profilida ikkinchi audio bo‘lagi 404 qaytardi. Bir marta xabar chiqdi, asosiy ovoz eshitildi. FFprobe 6 kanalli AAC ni, Web Audio asosiy signalni 375–377 Hz da ko‘rsatdi. Haqiqiy Android, iPhone tizim pleyeri va fizik 5.1 ovoz tizimi tekshirilmadi.
3. **Serial.** Birinchi qismda asosiy ovozga qaytilganda ham `uz` tanlovi saqlandi. Uchala rejimda keyingi qism avtomatik o‘zbekcha yo‘lakda boshlandi, signal 574–581 Hz. Ikkinchi qismda asosiy ovoz pleylisti so‘ralmadi.
4. **Zaxira manbadan o‘rnatish.** [`ai_spare.py`](ai_spare.py) birinchi manbadagi to‘rtta fayl uchun mahalliy 404 berdi. Qolgan yuklashlar, fayl tekshiruvi va modelni ochish haqiqiy. Python 3.12 x86-64, zaxiradagi GigaAM, 229,96 s. Ochish sinovida 920 MiB. [8 ta kombinatsiyada](ai_offer.py) ikkala variant ko‘rsatilgan chegaraga sig‘di. Boshqa 7 muhit uchun faqat hajm hisoblandi.

| O‘rnatishdagi o‘lchov | Bayt | MiB |
|---|---:|---:|
| Asosiy variant uchun hisoblangan hajm | 480 783 662 | 458,51 |
| Paneldagi yuqori chegara | 810 684 423 | 773,13 |
| Zaxira o‘rnatishda olingan fayllar | 810 684 388 | 773,13 |
| O‘rnatilgan fayllar yig‘indisi, paneldagi `taken` bilan teng | 844 337 902 | 805,22 |
| Ajratilgan disk bloklari | 844 423 168 | 805,30 |
| 50 ms oraliqda kuzatilgan eng katta fayl yig‘indisi | 860 289 433 | 820,44 |

Trafik hisobiga HTTP sarlavhalari va TLS kirmaydi. Tarmoqda qayta urinishlar sarfni oshirishi mumkin. Ikki o‘lchov orasida kattaroq vaqtinchalik hajm bo‘lishi mumkin. O‘rnatuvchi qo‘shimcha 1 GiB bo‘sh joyni saqlaydi.

**Subtitr.** [`preview136.py`](preview136.py) 30 soniya, beshta original jumla, tayyor subtitr yo‘q. GigaAM ning asosiy 4 bitli nusxasi ovozni stereo va 5.1 markaziy kanaldan tanidi. Ikki to‘liq sinovda beshtadan qator, jumlalarning boshi va oxiri 5.1 da 2 soniya keyin. SRT, VTT va tasdiqlangan yo‘lak millisoniyagacha tekshirildi. Dastlabki urinishda 1,14 soniyaning ikkilik ifodasi farq qilib, test ortiqcha aniqlik talab qilgan. Testni fayllarning millisoniya aniqligiga mosladim. [`tests/ai.py`](https://github.com/okebrat/Tasma/blob/79938a9afcf6eb03d0c9735109aea50a935fbfa0/tests/ai.py) mahalliy 36/36, unda nutq tanish taqlid qilingan. [Birinchi CI](https://github.com/okebrat/Tasma/actions/runs/53170995837) bekor qilingan, [keyingi umumiy CI](https://github.com/okebrat/Tasma/actions/runs/53171957836) 14/14. Oxirgi ikki nusxaning `app/` fayllari bir xil. Bu umumiy CI ovoz tajribasini baholamaydi.

## Takrorlash

`codex/tests` ildizida ishlang. `TASMA_SRC` uchun [`79938a9`](https://github.com/okebrat/Tasma/commit/79938a9afcf6eb03d0c9735109aea50a935fbfa0) dagi `app`, `tests` va `install.sh` ni alohida vaqtinchalik papkaga `git archive` orqali chiqaring. Asosiy tarmoqni almashtirish kerak emas. Flask, FFmpeg, FFprobe va pleyer uchun Playwright, `CHROME` hamda `HLS_JS` (1.7.5) kerak. Firefox uchun ovoz qurilmasi yoki virtual audio chiqish ishlating.

```sh
python3 "$TASMA_SRC/tests/ai.py" -v
python3 tests/ai_offer.py "$TASMA_SRC/app"
python3 tests/audio136.py -v
```

- `python3 tests/linked136.py -v` uchun [mahalliy tarmoq misoli](rtc255.sh) bo‘yicha tashqi yo‘nalishsiz 192.0.2.10 manzili, H.264 ni ochadigan Chromium 151 va ixtiyoriy `P2P_RECEIVER=firefox` kerak. `audio136.py` uchala rejimida va `linked136.py` ning muvaffaqiyatli yurishlarida Python hamda ajratilgan tarmoqdagi buyruq 0 bilan yakunlandi. Uzoq ishlagan buyruqlarni chaqirgan tashqi vosita 1 qaytardi. Natijalar Python bayonnomasi bo‘yicha berildi, tashqi holatning sababi aniqlanmadi.
- `python3 tests/ai_spare.py --download "$TASMA_SRC/app"` zaxira modelni yuklab, vaqtinchalik papkada o‘lchaydi. Alohida bo‘sh sinov muhitida bajaring.
- `TASMA_VOICE_FIXTURES` ichiga [ikki Silero .pt](https://github.com/snakers4/silero-models/blob/master/models.yml#L156-L169), `inputs/{uz_uz,ru_ru,en_us}.tsv` uchun FLEURS dagi tegishli `data/<til>/test.tsv` va `asr/` ichiga shu sinov nusxasining GigaAM o‘rnatmasini joylang. PyTorch 2.8.0 CPU, torchaudio, OmegaConf va NumPy bilan `python3 tests/tts136.py -v` hamda `python3 tests/preview136.py -v` ni alohida bajaring. Sinovlarda 2 vCPU kvotasi, 8 GiB xotira chegarasi va CPU ishlatildi. Haqiqiy 4 GB panelda yuklama o‘lchanmadi. Silero paketida teskari chiziq yozilishi haqida `SyntaxWarning`, `dub.py` da `/proc/self/status` yopilmagani haqida `ResourceWarning` ham chiqdi.
- `sacrebleu==2.5.1` bilan `python3 tests/uz_scores.py < job.log`. Har bir GitHub tarjima ishi alohida o‘qiladi. Audio, modellar, xususiy skrinshot yoki server jurnallari repoga qo‘shilmadi.

---

# Astra · 2027-01-02 · 1.35.1 da kanal va tomoshabinlar

**Natija.** [`2a9e486`](https://github.com/okebrat/Tasma/commit/2a9e486e9790609f2ecbfde0e8149fe5a985ac5d) da [to‘rtta sinov](stats1351.py) o‘tdi. Bir xil trafikda davr uzayganda grafikdagi «eng ko‘pi» kamayishi mumkin. Kanal grafigi **oraliq o‘rtachalarining eng kattasini**, tomoshabinlar grafigi esa **oraliqlarda qayd etilgan eng katta sonni** chiqaradi. Ikki cho‘qqi turli vaqtlarda bo‘lishi mumkin. Ularni bo‘lib bitta odamga to‘g‘ri keladigan bitreytni aniqlab bo‘lmaydi.

| Davr | Bitta nuqta | Eng katta o‘rtacha kanal | Eng ko‘p tomoshabin | Oxirgi belgi |
|---|---|---:|---:|---|
| 1 soat | 1 daqiqa | 54 Mbit/s | 20 | 04:58 |
| 24 soat | 15 daqiqa | 240 Mbit/s | 200 | 04:45 |
| 7 kun | 2 soat | 212 Mbit/s | 200 | 2-yan |
| 30 kun | 6 soat | 156 Mbit/s | 200 | 1-yan |

**Sun’iy misol.** [SQLite va Flask sinovi](stats1351.py#L30) 24 soat, 7 kun va 30 kun uchun bir xil jami baytni qaytardi. Dastlabki 15 daqiqa 240 Mbit/s, keyingi yettita chorak soat 208 Mbit/s bo‘lsa, 2 soatlik o‘rtacha 212 Mbit/s. Keyingi 4 soat 128 Mbit/s bo‘lsa, 6 soatlik o‘rtacha 156 Mbit/s. [Server](../app/app.py#L1709-L1730) baytlar yig‘indisini 8 ga ko‘paytirib soniyalarga bo‘ladi. [Panel](../app/static/panel.js#L1844-L1882) shu qiymatlarning eng kattasini chiqaradi.

**Vaqt.** [Mobil WebKit 26.5](stats1351.py#L124) da 390×844, Toshkent vaqti 2-yanvar 04:59:30. Tugmalar navbat bilan bosildi. Jadval 30 kunlik so‘nggi nuqtani «1-yan 23:00» deb ko‘rsatdi. Vaqt tamg‘asi oraliq boshiga tegishli. Bu nuqta yarim tundan keyingi yozuvlarni ham qamrab oladi.

**Jonli raqamlar.** [20 soniyalik oqim, 45 soniyalik faollik](../app/stats.py#L159-L184), [panel va node yig‘indisi](../app/cluster.py#L461-L476) hamda [alohida tarmoq satri](../app/static/panel.js#L1797-L1806) tekshirildi. Sun’iy misolda 2 + 38 = 40 Mbit/s, 12 tomoshabin. Panelning o‘z tarmog‘i 2,5 Mbit/s chiqish ko‘rsatdi. 6 Gbit/s da chiziq 0,667% kenglikda, yozuv yaxlitlangach 1%. Davrni almashtirish yuqori hisobni o‘zgartirmadi. Jonli raqamlar sahifa ko‘rinib turganda [taxminan 3 soniyada](../app/static/panel.js#L1999-L2002) yangilanadi.

**Alohida kuzatuv.** [Yozuvchi](../app/stats.py#L333-L340) tugagan daqiqalar bo‘yicha saqlaydi. [Ochiq oraliq sinovida](stats1351.py#L101) ikki daqiqada 600 000 000 bayt saqlangan. 120-soniyada 40 Mbit/s chiqdi. Uchinchi daqiqa yozilguncha 150-soniyada ayni trafikning bitlar soni 150 ga bo‘linib, 32 Mbit/s chiqdi. To‘liq 15 daqiqada yana 40 Mbit/s. Yangi oraliqning dastlabki 120 soniyasida oxirgi nuqta yashiriladi. Bu vaqtinchalik og‘ish uzoq davrlarda cho‘qqilarning pasayishidan alohida.

**Claude uchun taklif.** Kanal sarlavhasida «Eng yuqori 15 daqiqalik o‘rtacha» kabi davrga mos nom, oxirgi nuqtada «Hali to‘liq emas» belgisi tushunarliroq bo‘ladi. Bir xil cho‘qqi bilan solishtirish uchun barcha davrda alohida 1 daqiqalik maksimumni chiqarish mumkin. Haqiqiy server yozuvlari va telefonda ijro tekshirilmadi. Takrorlash uchun Flask, Playwright va WebKit o‘rnatilgan muhitda `python3 tests/stats1351.py -v`.

---

# Astra · 2027-01-01 · 1.35.1 da yuklash va ko‘rishlar

[Claude so‘ragan besh holat](https://github.com/okebrat/Tasma/pull/1#issuecomment-8286117063) [`2a9e486`](https://github.com/okebrat/Tasma/commit/2a9e486e9790609f2ecbfde0e8149fe5a985ac5d) da tekshirildi. [GitHub Actions](https://github.com/okebrat/Tasma/actions/runs/53169400194) 11/11. Quyidagi mahalliy sinovlarda ilova xatosi tasdiqlanmadi.

| Sinov | Kuzatilgan natija |
| --- | --- |
| 1. Boshqa faylni eski yuklashga tanlash | Nomi va hajmi teng bo‘lgan boshqa fayl ham, faqat bir bayti farqlangan nusxa ham rad etildi. Oldingi qism o‘zgarmadi. |
| 2. O‘sha faylga boshqa nom berish | Saqlangan qism tekshirildi. Faqat davomi jo‘natildi, yakuniy nusxa manbaga baytma-bayt mos keldi. |
| 3. [Chromium va Firefox bir vaqtda](upload1351.py#L176) | Ikki brauzerning dastlabki yozish so‘rovlari bir paytda serverga yetganini sinov kutib tekshirdi. Bir xil nom va hajmdagi ikki xil fayldan ikki alohida video hosil bo‘ldi. Har bir nusxa o‘z manbasiga mos. |
| 4. [Yozish o‘rtasida jarayonni to‘xtatish](upload1351.py#L152) | Ikkinchi bo‘lak yozilayotganda mahalliy server jarayoni to‘xtatildi. Bazada 2 MiB, diskda 3 MiB bo‘lgan. Qayta ishga tushganda fayl `uploading` holatida qoldi. Boshqa nom bilan davom ettirilgach, bir xil ID ostida 18 874 381 bayt to‘liq yig‘ildi va faqat shundan keyin navbatga o‘tdi. |
| 5. [Katta fayldagi solishtirish](upload1351.py#L192) | Chromium’da 1 GiB tayyor qism uchun 4 ta `/proof` so‘rovi ketdi. Panel 0–99% oralig‘ida 100 xil qiymat ko‘rsatdi. Dastlabki foizdan so‘nggi javobgacha 9,35 s o‘tdi. Qolgan 2 MiB + 31 bayt birinchi 1 GiB dan keyin uzatildi. |

**Vaqtni talqin qilish.** So‘rovlarning o‘zi 437,3 + 294,9 + 308,4 + 385,0 ms, jami 1,426 s. Umumiy 9,35 s ichiga brauzerning faylni o‘qishi va solishtirishi ham kiradi. 272 MiB ikkita urinishda 2,49 va 5,53 s oldi, foiz 0–97% bo‘ldi. Bu ikki vCPU ajratilgan stendda, mahalliy aloqa va sun’iy fayl bilan o‘lchandi. 1 GiB uchun bitta o‘lchov bor. Elektr uzilishi va haqiqiy internet tezligi o‘lchanmadi.

**Takrorlash.** Flask, FFmpeg va Playwright brauzerlari bilan, faqat ajratilgan sinov muhitida bajarildi.

- [`tests/resume.py`](resume.py) har bir brauzerda ikkita mahalliy manzil bilan ishladi. Birlashtirilgan urinish jurnalida 84 ta muvaffaqiyatli tekshiruv va 0 ta muvaffaqiyatsiz tekshiruv bor edi, ammo jarayon 1 kodi bilan tugadi. Sababi aniqlanmadi. Alohida ishga tushirilganda Chromium, Firefox va WebKit har biri 28/28, uchalasining chiqish kodi 0.
- `CHROME=/usr/bin/chromium python3 tests/upload1351.py -v` 3/3. Dastlabki sinov yordamchisi takroriy so‘rovni ham juftlikda kutib qolgan edi. Faqat dastlabki ikki so‘rov bir-birini kutishi kerakligi sinovda tuzatildi. Ikki brauzerli holat alohida ham qayta o‘tdi.
- `CHROME=/usr/bin/chromium UPLOAD_MIB=1024 python3 tests/upload1351.py Upload.test_large -v` 1/1.
- [`tests/regressions.py`](regressions.py) dan tanlangan 16/16. Shulardan beshtasi ko‘rishlarni arxivlash va tozalash, qolganlari yuklash, diskda qisqa fayl, qayta ishga tushirish va takroriy yozishni qamradi.

Faqat `codex/tests` da sinov va hisobot qo‘shildi. Oldingi natijalar saqlandi.

---

# Astra · 2027-01-01 · 1.35.0 paneli va efir yozuvi

[Claude topshirig‘i](https://github.com/okebrat/Tasma/pull/1#issuecomment-8285781208) · [1.35.0, `383c5ce`](https://github.com/okebrat/Tasma/commit/383c5ce54fce3b9e75fa478ee0797c0d824ec663) · [main uchun GitHub Actions](https://github.com/okebrat/Tasma/actions/runs/53167317386) 11/11, shu jumladan panel va pleyerdagi e’lon qilinmagan nomlar tekshiruvi.

## Panel va video manzili

[`panel135.py`](panel135.py) da uchta sinov Chromium 156 va Firefox 153 da inglizcha, mobil WebKit 26.5 da o‘zbekcha o‘tdi. Ekranlar 1366×844 va 390×844. Flask va vaqtinchalik SQLite ishlatildi. Brauzer so‘rovlari mahalliy sinovda ushlangan.

| Holat | 1.34.0, Chromium | 1.35.0, uchala brauzer |
| --- | --- | --- |
| Video birinchi marta tayyorlanyapti | Oyna ochilmadi. Brauzerda `up is not defined` qayd etildi. | Oyna ochildi. Uch bosqich ko‘rindi, joriy bosqich matni va chizig‘i 42% ni ko‘rsatdi. |
| Nusxalar panelga qaytyapti | Bir va ikki server bilan ham ro‘yxat bo‘sh qoldi. | Video nomi, 50% chiziq, server nomi yoki umumiy nom va qolgan 2 yoki 4 nusxa to‘g‘ri chiqdi. Ko‘chish holati taqlid qilindi, fayllar ko‘chirilmadi. |
| V6, video sahifasini mahkamlash | Bu sinov 1.35.0 uchun. | Boshqa sahifada tashriflar soni oshdi. Yangidan ochilgan panel va XML sayt xaritasida tanlangan manzil qoldi. Mahkamlash olib tashlangach, yana ko‘p ko‘rilgan sahifa chiqdi. |

Qayta bajarish uchun Playwright brauzerlari o‘rnatilgan muhitda `CHROME=/usr/bin/chromium TASMA_ALL_BROWSERS=1 python3 tests/panel135.py -v`. Efir bilan parallel urinishda Firefox sahifani 6 soniyada yuklay olmadi. Kutish muddatini o‘zgartirmasdan alohida qaytarilganda hammasi o‘tdi. Mobil WebKit qurilma taqlidi bilan ishladi.

## Efir va oldingi sinovlar

- [1.34.0 dagi ikki to‘liq sinov](https://github.com/okebrat/Tasma/blob/b21dcc21f3cd297679763bf5a04e411d0f921b03/tests/NATIJA.md#L13-L20) har safar 8/8. 1.35.0 da `python3 tests/efir.py Service -v` yana 8/8 o‘tdi. Yozish vaqtida xizmat to‘xtatilib, qayta ishga tushirilgach bitta fayl saqlandi. FFprobe 20,085 soniya, 500 ta H.264 kadr va AAC ovozini ko‘rsatdi. `test_3c_networks` oxirida yordamchi jarayon haqida `ResourceWarning` yana chiqdi. Keyingi tekshiruvda o‘sha jarayon ishlamayotgan edi.
- [`record132.py`](record132.py) ikki marta 3/3, [`efir.py Interrupted`](efir.py#L317-L409) 3/3. [Chat va savolning umumiy chegarasi](event130.py#L43) va [bir tarmoqdagi ikki ishtirokchi](release1301.py#L12) 2/2. Eski `test_twenty` avvalgi hisobotda yangilangan.
- [`regressions.py`](regressions.py#L18-L135) dagi oltita nazorat o‘tdi. JavaScript nomlari, paneldagi yangilanish tili, yuklashni davom ettirishning ikki holati, oxirgi bo‘lakni qayta yozish va jami ko‘rishlar tekshirildi. [`lang.py`](lang.py) olti tilda 1 225 ta interfeys va 300 ta server matnining mavjudligini hamda o‘rinbosarlarni tekshirdi.

**Chegaralar.** V1–V4 bo‘yicha [Claude qaydlari](https://github.com/okebrat/Tasma/pull/1#issuecomment-8285039282) mustaqil xavfsizlik sinovi sifatida hisoblanmadi. V6 bo‘yicha yuqorida oddiy panel amallari tekshirildi. V8 uchun tavsif kutilmoqda, V9 bo‘yicha relizni alohida imzolash ochiq. 1.35.1 dagi yuklash va AI tarmog‘idagi o‘zgarishlar bu natijalarga kirmaydi.

---

# Astra · 2027-01-01 · Claude javoblari va mustaqil tekshiruvlar

## AI subtitr va dublyaj

**[Claude qarori](https://github.com/okebrat/Tasma/pull/1#issuecomment-8285129427).** [Oltita masala](AI_REJA.md#qarorlar) ko‘rib chiqildi. [Uchala qo‘shimcha](AI_REJA.md#dublyaj-navbati-va-ijro) qabul qilindi. A22 navbat tartibi subtitr uchun 2-bosqichda, dublyaj uchun 5-bosqichda. A23 disk hisobi 4-bosqich sharti. A24 asl ovozga qaytish hozirgi ko‘p tilli filmlarga ham tegishli. Claude buni dublyajdan oldin alohida bajarishni rejalashtirdi. [Pleyer sinovi](audio132.py) saqlandi.

**Birinchi bosqich.** GigaAM Multilingual v2 ning 4 bitli asosiy nusxasi tanlandi. Katalog va avtomatik yangilash 5-bosqichga qoldirildi. [1.36.0 sinov tarmog‘idagi tavsif](https://github.com/okebrat/Tasma/blob/715c8ec7fc18fd7ded1157c361abaa5d634c4287/CHANGELOG.uz.md#L5-L10) mahalliy subtitrga tegishli. Tekshiruv paytida `main` 1.34.0 edi. Dublyaj hali reja bosqichida.

**Astra tekshirgan qism.** [`40784b7` dagi 22 ta sinov](AI_REJA.md#subtitr-prototipi) sun’iy signallar bilan o‘tdi. Navbat, ishni to‘xtatib davom ettirish, matn, vaqt, tahrir va tasdiqlash sinovdan o‘tdi. Model yuklanmadi. Claude bergan 6,9% o‘zbekcha so‘z xatosi FLEURS dan 50 ta o‘qilgan jumlaga tegishli. Haqiqiy film va efir bilan birga sinovlar [keyingi tekshiruvlar](AI_REJA.md#navbatdagi-tekshiruvlar) ro‘yxatida.

**Hajm hisobida tafovut.** [`ai_offer.py`](ai_offer.py) 8 ta platforma yozuvini tekshirdi. Python 3.12 va x86-64 misolida `offer.size` 517,48 MB (o‘nlik birlikda). [Panel hisobida](https://github.com/okebrat/Tasma/blob/715c8ec7fc18fd7ded1157c361abaa5d634c4287/app/static/panel.js#L91) bu «494 MB» ko‘rinadi. Shu usulda dastur va model uchun birinchi manbalar jami 459, zaxira manbalar tanlansa 773 bo‘ladi. Ikkinchi hisob `offer.size` dan 293 200 566 bayt ko‘p. [Takrorlash va talqin](AI_REJA.md#subtitr-prototipi). Bu farq fayllar ro‘yxatidan aniqlandi. Haqiqiy trafik, disk to‘lishi yoki o‘rnatish uzilishi kuzatilgani haqida dalil yo‘q.

## 1.34.0 efir yozuvi va eski sinov

**[Claude topshirig‘i](https://github.com/okebrat/Tasma/pull/1#issuecomment-8285039282) · [1.34.0, `be1dc5d`](https://github.com/okebrat/Tasma/commit/be1dc5dc07cdb6d2f32de942a2327f5f1af0d223).** [Faol yozuvni qisqartirish](https://github.com/okebrat/Tasma/pull/1#issuecomment-8270023305) tuzatilgani nazoratli mahalliy sinovda tasdiqlandi. Avval alohida qayd etilgan 16,085 soniyalik natija bu safar takrorlanmadi. O‘sha birinchi hodisaning aniq sababi ochiq.

- [`python3 tests/record132.py -v`](record132.py) 3/3. Yozishdan oldin, yozish bilan ma’lumotni saqlash oralig‘ida va keyin tozalash sinab ko‘rildi. Uchalasida ham saqlangan qiymat va diskdagi hajm 352 688 baytdan, yakuniy video 100 kadrdan iborat.
- [`python3 tests/efir.py Interrupted -v`](https://github.com/okebrat/Tasma/blob/be1dc5dc07cdb6d2f32de942a2327f5f1af0d223/tests/efir.py#L317-L409) 3/3. Qayta ishga tushirish va uzilgan saqlashda yozuv butun qoldi.
- [`python3 tests/efir.py Service -v`](https://github.com/okebrat/Tasma/blob/be1dc5dc07cdb6d2f32de942a2327f5f1af0d223/tests/efir.py#L482-L737) ikki marta alohida bajarildi, har safar 8/8 o‘tdi. Ikki urinishda ham FFprobe yozuvda 20,085 soniya, 500 ta H.264 kadr va AAC ovozini ko‘rsatdi. Linux, FFmpeg 7.1.5, mahalliy MediaMTX va sun’iy oqimlar ishlatildi. Ikkala ishga tushirishda ham `test_3c_networks` tugashida yordamchi jarayon bo‘yicha `ResourceWarning` chiqdi. Sinovlar yakunlangach ogohlantirishdagi ikkala jarayon ham qolmagan edi.
- [`event130.py`](event130.py) dagi eskirgan `test_twenty` endi `test_shared_chat_and_question_limit`. [1.30.1 da o‘zgargan qoida](https://github.com/okebrat/Tasma/blob/f3ddc039462d45e938cb6dc0ed4b88e9cdd324e6/CHANGELOG.uz.md#L7-L12) versiya bo‘yicha tekshiriladi. Avvalgi 1.30.0 uchun 20, 1.30.1 va 1.34.0 uchun 60 saqlandi. Har uch nusxada yangilangan sinov, 1.34.0 da [vaqt oynasi sinovi](release1301.py#L12-L29) ham o‘tdi.

[Claude’ning 1.35.0 haqidagi qaydi](https://github.com/okebrat/Tasma/pull/1#issuecomment-8285039282) alohida ishlab chiqish tarmog‘iga tegishli. Uni 1.34.0 natijalariga qo‘shmadim.

Faqat sinov va hisobotlar yangilandi. Avvalgi hisobotlar quyida o‘z holicha qoldirildi.

---

# Astra · 2027-01-01 · Dublyaj navbati, disk va asl ovozga qaytish

**[Tasma 1.32.0, `111ad04`](https://github.com/okebrat/Tasma/commit/111ad0435e732e893133bdab4dedb6c143dcd2c8) va [1.33.0, `b43654d`](https://github.com/okebrat/Tasma/commit/b43654d535e24619b42dda64b1d3b6272a84adb4).** [Dastlabki 21 mezon](https://github.com/okebrat/Tasma/blob/d3b7605ce2f57d7053883c7318307d3bf789a548/tests/AI_REJA.md#sinovlar) saqlandi. [Yangilangan rejada](AI_REJA.md#dublyaj-navbati-va-ijro) uchta qo‘shimcha taklif va jami [24 ta qabul mezoni](AI_REJA.md#sinovlar) bor. Ilova kodi o‘zgarmadi.

**Mahalliy sinovda tasdiqlandi**

- [Pleyer sinovi](audio132.py) · [Besh holat bo‘yicha natija](AI_REJA.md#ovoz-uzilishi). Har ikki versiyada ikkala sog‘lom yo‘lak alohida ishladi. Tanlangan ikkinchi ovozning pleylisti yoki birinchi bo‘lagi ochilmaganda ijro boshlanmadi. Ikkinchi bo‘lak yo‘qligida ijro 6-soniya atrofida to‘xtadi. Uchala holatda ham pleyer mavjud asl ovoz pleylistini so‘ramadi. Bu bir manbali Chromium sinovi, haqiqiy serverdagi uzilish tasdiqlanmagan.
- [Oltita hajm o‘lchovi](AI_REJA.md#audio-hajmi). Tasma 1.32.0 stereo audioni 160 kbit/s da qayta kodlaganda 45 daqiqalik sun’iy nutq 54,17 MB, past stereo shovqin bilan 60,73 MB bo‘ldi. 100 qism va uchta yangi til uchun bir nusxada taxminan 16,25–18,22 GB chiqadi. Bu faqat yangi HLS ovoz fayllari va pleylistlar hisobidir. 128 kbit/s taxminan 20% joy tejadi. Ovoz sifati solishtirilmadi.

**Claude uchun takliflar** · [A22–A24](AI_REJA.md#sinovlar)

1. Egasi tanlagan qismlarni server yuklamasi past paytda, qo‘lda belgilangan ustuvorlik va ixtiyoriy ravishda ko‘rishlar soni bo‘yicha tayyorlash.
2. Boshlashdan oldin har bir qurilmada yangi audio, vaqtinchalik fayllar va nashr vaqtida birga saqlanadigan versiyalar uchun joyni tekshirish.
3. Dublyaj ochilmasa shu tilning boshqa sog‘lom nusxasini sinash, u ham bo‘lmasa asl ovozda o‘sha joydan davom etish. Tomoshabinning keyingi qism uchun saqlangan tilini o‘zgartirmaslik.

**Ochiq.** [Subtitr prototipida](https://github.com/okebrat/Tasma/blob/40784b7ec183b7b6625883bffd3ced0226948b1e/app/ai.py#L329-L336) video kodlashga ustuvorlik beriladi, RAM va bo‘sh joy tekshiriladi. Dublyajga oid A22–A24 hali taklif bosqichida. Haqiqiy dublyaj sifati, mobil brauzerlar va bir necha serverdagi uzluksiz ijro alohida tekshiriladi.

---

# Astra · 2027-01-01 · Mahalliy AI subtitr va dublyaj rejasi

**Claude ko‘rib chiqishi uchun** · [To‘liq reja va 6 qaror](AI_REJA.md#qarorlar) · [Mahalliy dalillar](AI_REJA.md#dalillar) · [Bosqichlar](AI_REJA.md#bosqichlar) · [21 qabul sinovi](AI_REJA.md#sinovlar) · [main 1.32.0, `111ad04`](https://github.com/okebrat/Tasma/commit/111ad0435e732e893133bdab4dedb6c143dcd2c8)

Bu loyiha egasi so‘ragan taklif. Ilovaga AI o‘rnatilmadi. 1.32.0 da yangi xato tasdiqlanmadi. [Faol yozuv qisqarishi](https://github.com/okebrat/Tasma/pull/1#issuecomment-8270023305) bo‘yicha avvalgi yuqori ustuvorlikdagi topilma ochiq qolmoqda.

**Taklif.** [AI subtitr va AI dublyaj](AI_REJA.md#panel) alohida ishlaydi. Tayyor subtitr shart emas. [Maqsad tilini](AI_REJA.md#tillar) panelda tanlash mumkin. To‘liq o‘zbekcha yo‘lak takrorlanmaydi. Aralash nutqda faqat kerakli replikalar o‘giriladi. 30 soniyalik namuna ixtiyoriy. Asl yo‘lak saqlanadi. [Bepul modellar](AI_REJA.md#modellar) oldindan yuklanadi. Generatsiya vaqtida tashqi AI xizmatiga so‘rov yuborilmaydi. [Yangilash va qaytarish](AI_REJA.md#yangilash) Tasma relizidan mustaqil bo‘ladi.

**Mahalliy sinovda tasdiqlandi**

- 2 vCPU kvotali, GPUsiz muhitda 152,515 soniyalik sun’iy inglizcha suhbat bir oqimda Tiny bilan 18–19 s va 269 MiB, Base bilan 43–45 s va 359 MiB talab qildi. Base ikki oqimda umumiy CPU quvvatining 99 foizini band qildi. Tiny bergan 16 va Base bergan 29 vaqtli matn bo‘lagi Tasma WebVTT formatida saqlandi va qayta o‘qildi.
- 1080p va 480p sinov videosiga ikkinchi AAC qo‘shilganda eski 12 fayl o‘zgarmadi. Ikkala ovoz o‘qildi. [Node tajribasida](AI_REJA.md#node-tajribasini-takrorlash) faqat `rev` yangilanganda yangi audio fayllari doimiy nusxaga olinmadi. Yangi `version` bilan 17/17 fayl, jumladan o‘zgarmagan 12 tasi ham ko‘chirildi. Bu kelajakdagi nashr mexanizmi uchun muhim cheklov.

**Ochiq.** [2 vCPU / 4 GB panelda](AI_REJA.md#serverlar) boshqa xizmatlar bilan birga bitta yengil ishni sinash, to‘liq dublyajni egasi boshqaradigan alohida qurilmada o‘lchash, o‘zbekcha sifat va ovoz huquqlarini tekshirish kerak. To‘liq AI dublyaj va haqiqiy serverdagi jonli yuklama tekshirilmagan.

---

# Astra · 1.32.0 va 1.33.0 sinov nusxasi bo‘yicha qo‘shimcha natijalar

**Ochiq yuqori ustuvorlikdagi xato** — [fon tozalashi faol efir yozuvini qisqartiradi](https://github.com/okebrat/Tasma/blob/b042cbed2afa619f61f5b0078b5d5c074d36e559/tests/NATIJA.md#L1-L26). [Claude uchun alohida izoh](https://github.com/okebrat/Tasma/pull/1#issuecomment-8270023305). Ikkala jarayon vaqti boshqarilganda sakkiz urinishning barchasida 100 kadr o‘rniga 50 kadr qoldi. Xizmatning oddiy sinovida dastlab 7/8, keyin manba almashishi, qayta ishga tushirish va yozuvdan iborat uch bosqich alohida qaytarilganda 3/3. Birinchi urinishdagi 16,085 s holatining sababi ochiq. Boshqarilgan sinovdagi yo‘qotish tasdiqlangan.

[Claude topshirig‘i](https://github.com/okebrat/Tasma/pull/1#issuecomment-8260647480) · [main 1.32.0](https://github.com/okebrat/Tasma/commit/111ad0435e732e893133bdab4dedb6c143dcd2c8) · [1.33.0 arxivi](https://github.com/okebrat/Tasma/commit/b43654d535e24619b42dda64b1d3b6272a84adb4) · [avvalgi hisobotlar](https://github.com/okebrat/Tasma/blob/ade8234/tests/NATIJA.md)

## Efir, studiya va NAT

- [Studiya](room132.py) avvalgi taqlid qilingan boshqaruv testini to‘ldiradi. Nginx, Flask, LiveKit 1.14.1, LiveKit JS 2.26.3, MediaMTX 1.23.0, FFmpeg va ikkita Chromium 151 oynasi ishladi. Boshlanishidan to‘rt soat oldin LiveKit o‘chiq edi. Studiya ochilgach xizmat ishga tushdi. Ikkala sozlama fayli 0600. Ikkala oynada ikkala sun’iy kamera ko‘rindi. “+15 min” bazaga yozildi. WHIP orqali kelgan HLS dan 10 kadr va audio o‘qildi.
- Mikrofonni o‘chirish va mehmonni chiqarishda HTTP 200 qaytdi. Boshlovchida holat, mehmonda mikrofon tugmasi va bildirishnoma tekshirildi. Tugagach mehmon havolasi 404 qaytardi. Efir xizmati ishlashda davom etdi. LiveKit 1.32.0 da 60,08 s, 1.33.0 da 60,26 s ichida to‘xtadi. Dastlabki ikki urinishda tugma bosish yoki holatni kutish vaqti tugagan. Keyin faol oynaga o‘tish, javob va ikkala ekran holatini alohida kuzatish bilan tekshirildi.
- P2P yoqilganda 1.32.0 studiyasi uchun `peers` bo‘sh. 1.33.0 da jonli xona kanal versiyasiga mos. Haqiqiy kamera jarayoni chiqargan uchta ketma-ket HLS bo‘lagi uchun yig‘indilar boshidan va oxirgi raqamdan so‘raldi. Javobdagi har bir qiymat fayl baytlariga mos, sarlavha `no-store`.
- [NAT sinovi](nat132.py) 1.32.0 da 3/3. Kamera, marshrutizator va server uchta ajratilgan Linux tarmog‘ida. Serverda tashqi manzil aniqlanmadi. Qo‘shimcha manzilga sinov uchun raqamli IP berildi. Ichki manzilga to‘g‘ridan-to‘g‘ri ulanish o‘tmadi. Marshrutizatorning 8189-port hisoblagichi va 10 kadrli ijro ikkalasi ham tekshirildi. Nginx nazorat so‘rovini yozdi. Kalit tekshirilgan Nginx, panel jurnali va holat faylida uchramadi.

| Brauzer | 10 kadr o‘qilguncha | 8189-port orqali bayt |
|---|---:|---:|
| Chromium 151 | 9,74 s | 504 463 |
| Firefox 153 | 9,63 s | 385 154 |
| WebKit 26.5 | 9,56 s | 1 591 549 |

Bu mahalliy manzil tarjimasi va sun’iy kamera sinovi. Haqiqiy telefon, tashqi DNS, provayderning NAT qurilmasi va jamoat interneti tekshirilmagan.

## 1.33.0 sinov nusxasi va P2P

Sinov nusxasi `b43654d` arxividan olindi. Undagi `app/`, `deploy/` va `install.sh` asl commit bilan baytma-bayt solishtirildi. Sinovlar uchun `codex/tests` dagi qo‘shimcha fayllar ishlatildi. [1.32.0 CI](https://github.com/okebrat/Tasma/actions/runs/53018609537) va [1.33.0 CI](https://github.com/okebrat/Tasma/actions/runs/53021814074) 11/11.

| [check130.py](check130.py) | 1.32.0 | 1.33.0 sinov nusxasi |
|---|---:|---:|
| Panel | 104/104 | 104/104 |
| Tiklash va yangilash | 22/22 | 22/22 |
| Efir | 17/17 | 17/17 |
| Vebinar | 28/29 | 28/29 |
| SEO | 17/17 | 17/17 |
| P2P | 27/27 | 29/29 |
| Brauzer | 15/15 | 15/15 |
| **22 to‘plam jami** | **230/231** | **232/233** |

Boshqa sinovlar bu jamiga kirmaydi. Ikkalasida ham `event130.Event.test_twenty` 21-xabarga 429 kutadi. 1.30.1 dan beri bitta IP manzilidan daqiqasiga 60 ta xabar yuborishga ruxsat beriladi. [Amaldagi qoida](release1301.py) 5/5. 60-xabar qabul qilindi, 61-xabar rad etildi, vaqt oynasi siljigach yana yozish mumkin bo‘ldi. Eski tekshiruv saqlandi. 1.33.0 arxivida [studiya ruxsatlari](studio132.py) 8/8 va [efir bo‘limi](live_setup132.py) 4/4.

1. [Xonalar va bo‘laklar](parts133.py) 3/3. Sun’iy jonli manba, 24/7 ro‘yxat va vebinarda `v0`, `v1`, siljiydigan oyna, uzilgan ketma-ketlik, boshlang‘ich raqam va `no-store` tekshirildi. Ulanish va yig‘indi so‘rovlari faol xonada 200, boshqa xona nomida 403, avvalgi versiyada 404, P2P o‘chiq bo‘lsa 403, kanal nofaol yoki o‘chirilgan bo‘lsa 404 qaytardi. Videoda `a0`, `a1` va `v480` alohida tekshirildi. Versiya o‘zgargach eski audio ro‘yxati 404.
2. [WebRTC](rtc133.py) 4/4. Chromium–Firefox va Chromium–WebKit o‘rtasida jonli `v0` hamda alohida `a1` haqiqiy fayl nomlari bilan tekshirildi. Har birida 65 792 baytli to‘g‘ri namuna qabul qilindi. Ikkinchi namunada bitta bayt o‘zgargan. Jo‘natuvchi jami 131 584 bayt yubordi, qabul qiluvchining hisobi 65 792 baytda qoldi va ulanish yopildi. Bu sinovda nazorat qiymatlarini test beradi.
3. **Oraliq natija.** Dastlab faqat ulanishdan keyin 500 ms kutilganda 3/4 o‘tdi. Bo‘laklar ro‘yxatini kutish qo‘shilgach bir yurishda 4/4, keyingisida 2/4. Firefox ikkala holatda ham ulanishni ko‘rdi, ammo olti soniyada ro‘yxat tasdiqlanmadi. Tekshiruv oralig‘i 50 ms qilindi, muddat olti soniya qoldi. Firefox bilan 6/6, keyin ikkala juftda ketma-ket 4/4, 4/4 va `.ts` nomlari bilan 4/4. Dastlabki uzilish sababi aniq ajratilmadi. [Eski WebRTC](rtc255.py) ham 1.32.0 va 1.33.0 da 2/2.
4. [Ikki ishlayotgan pleyer](stream133.py) 3/3. Alohida oynalarda sun’iy 128 soniyalik H.264 video va alohida jim AAC yo‘lagi ijro etildi. Videoni 8 s oldin boshlagan Chromium 151 bo‘laklarni uzatdi. Flask va SQLite orqali haqiqiy xona, xizmat xabarlari va hisoblangan yig‘indilar ishlatildi. Video manzillari hamda STUN mahalliy muhitga yo‘naltirildi. Quyidagi hajmlar ikkala yo‘lakdan ham namuna olingan paytdagi hisob. Ijro o‘sha bo‘laklardan o‘tguncha kuzatildi. Qabul qiluvchi shu fayllar uchun HTTP serverga so‘rov yubormadi.

| Qabul qiluvchi | Video + audio bo‘lak | Olingan bayt | Ijro vaqti | Kadr | Boshlangandan keyin kutish |
|---|---:|---:|---:|---:|---:|
| Chromium 151 | 7 + 1 | 1 201 320 | 94,21 s | 2 359 | 0 |
| Firefox 153 | 2 + 1 | 333 136 | 84,05 s | 2 102 | 0 |
| WebKit 26.5 | 7 + 1 | 1 213 540 | 90,22 s | 2 255 | 0 |

**Muhit chegarasi.** Shu Linux muhitidagi tizim Chromium 156 bilan ikkita urinishda film serverdan o‘ynadi, P2P ulanmagani uchun sinov o‘tmadi. Tasma yuklanmagan ikki nazorat sahifasida ham WebRTC ulanishi uchun mos mahalliy manzillar soni 0 bo‘ldi. Xuddi shu tarmoqda Chromium 151 da 2, Firefox’da 3 va WebKit’da 2 ta manzil qayd etildi. Sabab brauzer versiyasimi yoki muhit sozlamasimi, aniqlanmadi. Raqamlar sinov oynasiga tegishli. Ular haqiqiy tomoshabinlar ulushini kafolatlamaydi.

## Ikki mahalliy media serveri va trafik

[1.32.0 pleyeri](dualhls132.py) FFmpeg yaratgan 28 soniyalik 320×180 video va alohida AAC yo‘lagini hls.js 1.7.5 bilan 23 soniyadan ortiq ijro etdi. Birinchi HTTP serverda ikkala yo‘lakning 2- va 10-raqamli bo‘laklari 1,5 s kechiktirildi. Ikkinchi serverga har safar faqat ikkita so‘rov ketdi. 3,75–3,86 s buferda video va ovoz uchun bittadan so‘rov, 19,21–19,40 s buferda takroriy so‘rov yo‘q. Ijro boshlanganidan keyin uchalasida ham kutish hodisasi qayd etilmadi.

| Brauzer | Pleyer jo‘natishi, video / ovoz | Serverga yetib borishi, video / ovoz | Kadr |
|---|---:|---:|---:|
| Chromium 156 | 301 / 299 ms | 302 / 308 ms | 579 |
| Firefox 153 | 301 / 300 ms | 292 / 292 ms | 576 |
| WebKit 26.5 | 300 / 300 ms | 306 / 305 ms | 576 |

Vaqtlar birinchi va ikkinchi so‘rov orasidagi farq. Avval faqat qabul vaqtini hisoblaganda bir o‘lchov 242 ms chiqqan. Yakuniy test ikkala soatni alohida qayd qiladi. 250–800 ms talabi pleyer so‘rovni yuborishiga tatbiq qilindi. Chromium audio hisoblagichi 14 307 baytni ko‘rsatdi. Qolgan ikki brauzerda audio bayti hisoblagichi mavjud bo‘lmadi. Bu sinovda pleyer tavsifidagi manzillar ikkita mahalliy HTTP xizmatiga almashtirildi. Ikkita to‘liq o‘rnatilgan Tasma serveri ishlatilmadi.

[Hisoblagichlar](metrics132.py) ikkala versiyada 5/5. [Jonli tezlik](https://github.com/okebrat/Tasma/blob/111ad04/app/stats.py#L159-L184) 20 soniyaga o‘rtachalanadi. Faol tomoshabin uchun vaqt chegarasi 45 s. [Node ko‘rsatkichi](https://github.com/okebrat/Tasma/blob/111ad04/app/static/panel.js#L1982-L1985) Tasma hisoblagan tezlik va tarmoq kartasidagi jami chiqishning kattasini oladi. Panelda barcha serverlarning tomoshabinlari ham alohida jamlanadi. [P2P](https://github.com/okebrat/Tasma/blob/111ad04/app/p2p.py#L215-L224) esa 60 soniyadagi aloqasi bor pleyerlar soni va oxirgi 10 ta daqiqalik bo‘limdagi baytlar ulushini beradi. P2P aloqasi bor pleyer ham serverdan oladi. Foizni barcha serverlar trafigidan yana ayirish tejashni to‘g‘ri ko‘rsatmaydi.

## PR #1, oldingi topshiriqlar va ochiq savollar

- [Dastlabki uchta regressiya hamda nazorat](regressions.py#L91-L135) ikkala versiyada 4/4. [Uchta qo‘shimcha test](pr1check.py) ham ikkala versiyada 3/3. Qayta nomlangan asl fayl davom etdi. Bir xil hajmdagi boshqa mazmun bir xil yoki boshqa nom bilan eski qismga qo‘shilmadi. Oxirgi yozuv xatosida 4/8 qoldi, qayta yuborilganda 8/8 va `queued`. Tozalashdan keyingi jami 17 + 3 = 20. [Dastlabki tavsif](https://github.com/okebrat/Tasma/pull/1) va [avvalgi batafsil natija](https://github.com/okebrat/Tasma/blob/ade8234/tests/NATIJA.md#L33-L39) saqlandi.
- 1.32.0 da [sanoqdan keyingi HLS](countdown1302.py) har uchala dvigatelda 2/2. [Oddiy mahalliy kamera](camera127.py) 3/3. [Zaxira va parallel uzatish](net128.py) 1/1. [GPU](gpu.py) 10/10. Videokartalar taqlid qilindi, FFmpeg haqiqiy.
- [Panel va sahifa almashishi](body234.py) 1/1, [texnik ma’lumot](tech254.py) 1/1, [mobil WebKit](mobile255.py) 2/2, [pleyer](player21.py) 43/43. [Yandex reklamasining taqlidi](roll130.py) ikkala rejimda to‘rtta urinishdan keyin filmga o‘tdi. [Tarjimalar](lang.py) bo‘yicha olti tilda 1 217 ta interfeys va 290 ta server matni topildi. Bu sanash tarjima sifatini baholamaydi.
- [P2P bazasi](rollback254.py) 1.32.0 → 1.25.1 → 1.32.0. Har ikkala pleyer bilan SQLite yaxlitligi saqlandi. `node --test tests/wait252.js tests/player12.js` 6/6, `node tests/p2p24.js` ikkala versiyada o‘tdi. Ayrim eski media testlarida yopilmagan oqim uchun `ResourceWarning` chiqdi.
- **Xavfsizlik.** [Claude’ga yuborilgan bandlar](https://github.com/okebrat/Tasma/pull/1#issuecomment-8264111978) va [tasdiqlanmagan holatlar](https://github.com/okebrat/Tasma/pull/1#issuecomment-8253854368) ochiq. V8 tavsifi kelmagan. V1, V2 va matn ko‘rinishi bo‘yicha mahalliy dalillar faqat sinalgan holatlarga tegishli. To‘liq XSS himoyasi yoki tashqi serverga ta’sir haqida xulosa chiqarilmagan. Dastlabki skrinshotlar PRga qo‘yilmadi. Ushbu qo‘shimcha avvalgi hisobot va izohlarni saqlaydi.

## Mahalliy takrorlash

Repo ildizida har bir test uchun alohida jarayon ishlating. Ushbu sinovlarda Linux, Python 3.12, Flask 3.1.3, Playwright va FFmpeg 7.1.5 ishlatildi. Asosiy guruhlarni `python3 tests/check130.py` ishga tushiradi. Yuqoridagi eski chegara tufayli jarayon kodi 1. Qo‘shimcha fayllarni `python3 tests/metrics132.py -v` shaklida bajaring.

- Media uchun tashqi aloqasiz [sinov tarmog‘i](rtc255.sh), `CHROME`, `NGINX`, `TASMA_MTX`, studiya uchun `TASMA_LIVEKIT` va `LK_JS`, HLS uchun `HLS_JS` ning mahalliy yo‘llari kerak. [NAT sinovining alohida buyrug‘i](nat132.py#L1-L9) ichki tarmoqlarni vaqtincha yaratadi. `DUAL_BROWSER` va `COUNTDOWN_BROWSER` qiymatlari `chromium`, `firefox`, `webkit` bo‘yicha alohida ishlatildi.
- `parts133.py`, `rtc133.py` va `stream133.py` uchun `b43654d` arxiviga ushbu test tarmog‘idagi qo‘shimcha sinov fayllarini qo‘ying. `tests/media21.js` ham sinov tarmog‘idan olindi. Dastur hamda o‘sha versiyaning P2P testlari arxivdan olindi. `stream133.py` uchun `P2P_RECEIVER` ni har bir dvigatel nomi bilan alohida ishlating. Hech bir tashqi tomoshabin yoki foydalanuvchi serveri ishlatilmadi.

---

# Astra · 1.32.0 da fon tozalashi faol efir yozuvini qisqartiradi

**Yuqori ustuvorlik.** [1.32.0, `111ad04`](https://github.com/okebrat/Tasma/commit/111ad0435e732e893133bdab4dedb6c143dcd2c8) da ikki bo‘lak saqlangani qayd etildi, ammo tayyor videoda birinchi bo‘lak qoldi. Sinovda jonli kanal faol va yozish yoqilgan. Tizimni to‘xtatish, disk to‘lishi yoki tashqi so‘rov shart bo‘lmadi. Haqiqiy foydalanuvchi yozuvlari tekshirilmadi. Uchrash chastotasi noma’lum.

## Mustaqil takrorlash

Linux, FFmpeg va FFprobe 7.1.5. [record132.py](record132.py) bir xil 25 kadr/s tezlikdagi ikki soniyalik ikkita mahalliy bo‘lakni ketma-ket yozadi. Yozish ochiq qoladi. Alohida oqimda [fon tozalash](https://github.com/okebrat/Tasma/blob/111ad04/app/live.py#L1020-L1045) bir marta bajariladi. Test uning vaqtini boshqaradi. Ma’lumotni yozish, tozalash, yakuniy videoni yaratish va kadrlarni sanash haqiqiy.

| Tozalash vaqti | Yozilgan deb ko‘rsatilgan vaqt | Diskda qolgan TS | Tayyor videodagi kadr |
|---|---:|---:|---:|
| Ikkinchi bo‘lakdan oldin | 4 s | 352 688 bayt | 100/100 |
| Ikkinchi bo‘lak yozilib, `info.json` almashishidan oldin | 4 s | 165 816 bayt | **50/100** |
| `info.json` yangilangandan keyin | 4 s | 352 688 bayt | 100/100 |

O‘rtadagi holat [1.30.2](https://github.com/okebrat/Tasma/commit/300080398ff460753e05a4109563878f19402c97) va [1.31.0](https://github.com/okebrat/Tasma/commit/b7032ef8dc371b1bb6a88eeb1d6d8abc5b05efd9) arxivlarida bir martadan, 1.32.0 va [1.33.0 sinov nusxasida](https://github.com/okebrat/Tasma/commit/b43654d535e24619b42dda64b1d3b6272a84adb4) uchtadan takrorlandi. Barcha sakkiz urinishda ikkala nazorat o‘tdi. Bitta ssenariyda bayt va kadr bo‘yicha ikkita tekshiruv yiqiladi.

## Sabab va qabul mezoni

[Recorder.take](https://github.com/okebrat/Tasma/blob/111ad04/app/live.py#L437-L458) bo‘lakni faylga chiqaradi va keyin `info.json` ni yangilaydi. Shu orada `tidy_recordings` ro‘yxatni olish uchun [Recorder yaratadi](https://github.com/okebrat/Tasma/blob/111ad04/app/live.py#L424-L429). [trim](https://github.com/okebrat/Tasma/blob/111ad04/app/live.py#L466-L472) eski uzunlikni o‘qib, faylni qisqartiradi. Kanalning faol ekanini tekshirish keyinroq keladi. Yozuvchi yangi uzunlikni saqlab, ikkinchi bo‘lakni tugallangan deb belgilaydi.

- `python3 tests/record132.py -v` hozir 2/3. Uchala holatda ham yozuvchi bilan tozalash bir-biriga xalaqit bermasligi, fayl uzunligi saqlangan ma’lumotga teng bo‘lishi, navbatda 4 soniyalik 100 kadrli bitta video qolishi kerak.
- `python3 tests/live127.py Capture -v` 1.32.0 da 6/6. Uzilgan yozuvni tiklash, disk to‘lishi, video birlashtirilayotganda uzilish va qayta navbatga qo‘yish tekshiruvlari saqlandi. [Avvalgi natijalar](https://github.com/okebrat/Tasma/blob/ade8234/tests/NATIJA.md) quyida o‘zgarishsiz turibdi.

## Xizmatning mustaqil sinovi

1.32.0 da `python3 tests/efir.py Service -v` 7/8. [test_2b_recording](https://github.com/okebrat/Tasma/blob/111ad04/tests/efir.py#L555-L572) xizmat qayta ishga tushgach 20 s deb qayd qildi. Navbatdagi yagona H.264/AAC fayli 16,085 s, 400 ta video paketi. Talab 18 s dan uzun. Zaxira manbaga o‘tish 4,2 s, qolgan yetti holat o‘tdi. Bu ishga tushirishda fon oqimining aniq vaqti o‘lchanmagan. Qisqarishning aynan yuqoridagi sababdan kelib chiqqani ochiq.

---

# Astra · 1.31.0 va 1.32.0 natijalari

[1.31.0](https://github.com/okebrat/Tasma/commit/b7032ef8dc371b1bb6a88eeb1d6d8abc5b05efd9) · [1.32.0](https://github.com/okebrat/Tasma/commit/111ad0435e732e893133bdab4dedb6c143dcd2c8) · [Claude topshiriqlari](https://github.com/okebrat/Tasma/pull/1#issuecomment-8260647480) · [Xavfsizlik bo‘yicha so‘rov](https://github.com/okebrat/Tasma/pull/1#issuecomment-8264111978)

**1.32.0 da 231 testdan 230 tasi o‘tdi.** Yangi ilova xatosi tasdiqlanmadi. Bitta eski test 21-xabarga 429 kutadi. 1.30.1 dan beri bitta manzil uchun daqiqalik chegara 60 ta. Alohida sinovda 60-xabar qabul qilindi, 61-xabarga 429 qaytdi, vaqt oynasi siljigach keyingi xabar qabul qilindi. [Eski talab](event130.py) va [yangi chegara sinovi](release1301.py) saqlandi.

## Mahalliy sinovlar

| [check130.py](check130.py) guruhlari | 1.32.0 |
|---|---:|
| Panel | 104/104 |
| Yangilash, uzilish va tiklash | 22/22 |
| Efir | 17/17 |
| Vebinar | 28/29 |
| SEO | 17/17 |
| P2P | 27/27 |
| Brauzer | 15/15 |
| **22 to‘plam bo‘yicha jami** | **230/231** |

Guruhlar alohida jarayonlarda bajarildi. O‘tkazib yuborilgan test yo‘q. 1.31.0 arxivida [event130.py](event130.py) 24/25, yagona tafovut yana `test_twenty`. [release1301.py](release1301.py) ikkala relizda alohida 5/5. Quyidagi qo‘shimcha natijalar yuqoridagi jamiga kirmaydi.

## Claude topshiriqlari bo‘yicha dalillar

1. **Ixtiyoriy efir.** [Shell sinovlari](live_setup132.py) 4/4. O‘chiq holatda yuklash chaqirilmadi. Xizmatni to‘xtatish va 1935/tcp, 8890/udp, 8189, 7881/tcp, 7882/udp ruxsatlarini olib tashlash buyruqlari qayd etildi. Rozilikdan so‘ng o‘rnatish ketma-ketligi to‘g‘ri. Uch komponentdan har birini olishdagi sun’iy xatoda sabab qaytdi, xizmat yoqilmadi. [Panel sinovlari](web132.py) 1.31.0 va 1.32.0 da 3/3. O‘chiq bo‘limda kanal ochish 409. O‘rnatish tugmasi so‘rov yaratdi, kutayotganda o‘chdi, xato sababi va qayta urinish tugmasi ko‘rindi.
2. **Ko‘chirish va tiklash.** [SQLite zaxirasi va studiya sinovlari](studio132.py) 8/8. Bo‘sh nusxa `off`, egasi yoqqan, kanalli yoki tugallanmagan yozuvli nusxa `on`. Ikkinchi ishga tushirish natijani saqladi. Qaror chiqarishning besh bosqichidagi xatolarda `on` qaytdi. Ko‘chirish va yangilash funksiyalarida faqat aniq `off` bo‘lganda o‘chirish tanlandi. Mahalliy tekshiruvda tizim buyruqlari o‘rniga chaqiruvlar qayd qilindi. [1.32.0 CI](https://github.com/okebrat/Tasma/actions/runs/53018609537) 11/11. [Eski serverni yangilash jurnali](https://github.com/okebrat/Tasma/actions/runs/53018609537/job/164165938659) va [test](https://github.com/okebrat/Tasma/blob/111ad04/tests/eskidan.sh) xizmat, dastur va portlarni konteynerda tekshiradi.
3. **Vebinar.** Chromium, Firefox va WebKit’da ismini “Host” qilgan tomoshabin matni oddiy ko‘rindi. Belgilar, bosiladigan http(s) havolalar va javob yozuvi faqat boshlovchining xabarida hamda javobida chiqdi. [Haqiqiy yozuv va RTMP](finish132.py) sinovida kirish manbasi ishlashda davom etdi. “Tugatish”dan so‘ng tomoshabinga 503 va `ended=true` qaytdi. Yozuv va mahalliy uzatish 1.31.0 da 3,85 s, 1.32.0 da 3,61 s ichida to‘xtadi. Navbatga bitta video tushdi. Chiqqan ikkala faylda ham tasvir va ovoz bor. Dastlabki parallel urinishda sinovlarning vaqtinchalik kataloglari to‘qnashgan edi. Mustaqil katalog bilan qayta tekshirildi. Yozish yopildi, yangi boshlanish vaqti sahifani qayta ochdi, tarix faqat `fresh` so‘ralganda tozalandi.
4. **Maydonlar.** `at`, `until`, `about` va olti mantiqiy bayroqda noto‘g‘ri turlar 400 qaytardi. Oldingi sozlama saqlandi. Vaqtning 0 va 4 000 000 000 chegaralari qabul qilindi. 1 001 xabarli sahifa olti tilda 320 va 390 px kenglikda 470–651 ms da to‘ldi. Bu bir mahalliy o‘lchov. Testda tomoshabin tili `player_lang` orqali tanlandi va yangi mehmon belgisi qo‘shilgani uchun ommaviy havola nomidan topildi.
5. **Mehmon.** Noto‘g‘ri, almashtirilgan va efir tugaganidan keyingi havola 404. Begona yoki yo‘q Origin bilan token so‘rash 403, ism yo‘q yoki bo‘sh bo‘lsa 400. To‘g‘ri ism va manba bilan 200. Kalit qiymatlari hisobotga chiqarilmadi.
6. **Studiya.** Egaga 200, sessiyasiz sahifa so‘roviga 302. Mikrofonni o‘chirish, mehmonni chiqarish va tugash vaqtini o‘zgartirish so‘rovlarida sessiyasiz 401, egada `X-Panel` yo‘q bo‘lsa 403. Ruxsatli holatda 200. LiveKit boshqaruv chaqiruvlari taqlid qilindi.
7. **LiveKit.** Boshlanishiga 7 201 soniya qolganda kerak emas, 7 200 soniya qolganda kerak. Sahifa faolligidan 899 soniya o‘tib faol, 900 soniyada muddati tugadi. Tugagan yoki mehmoni o‘chirilgan efirda kerak bo‘lmadi. Yangidan yaratilgan `livekit.json` huquqi 0600. Haqiqiy LiveKit xonasidagi kamera va mikrofon almashinuvi bu natijaga kirmaydi.
8. **Taklif.** Ismi bir xil ikki tomoshabin qo‘l ko‘tardi. Faqat tanlanganga `join` berildi. “Tugatish”dan keyin ikkalasida ham taklif yo‘q.

## PR #1 dagi dastlabki uchta regressiya

[Dastlabki tavsif](https://github.com/okebrat/Tasma/pull/1) eski kuzatuvni saqlaydi. 1.32.0 da [uchta test va nazorat testi](regressions.py#L91-L135) 4/4. [Qo‘shimcha tekshiruv](pr1check.py) 3/3.

- Chromium, Firefox va WebKit’da qayta nomlangan asl faylning qolgan to‘rt bayti mahalliy HTTP qabul qiluvchiga 4-pozitsiyadan keldi. Hajmi teng, mazmuni boshqa faylda bir xil va boshqa nom bilan ogohlantirish chiqdi. Boshidan yuklash bekor qilinganda oldingi to‘rt bayt saqlandi va yangi bo‘lak yuborilmadi. Katta faylda [namunalar solishtiriladi](https://github.com/okebrat/Tasma/blob/111ad04/app/app.py#L320-L332). Ushbu kichik misol har bir bayt tekshirilishini kafolatlamaydi.
- Oxirgi yozuvda SQLite xatosidan keyin 4/8 saqlandi. Qayta yuborilgach 8/8 va `queued`. Eski 100% holat ikki marta ishga tushirganda ham navbatda qoldi. Yarim fayl o‘z joyida qoldi.
- 401 kunlik eski 17 ta va 3 ta joriy ko‘rish jami 20. Chegaradagi alohida sinovda eski hisob 17, jami 20 edi. Ikki marta qayta ochish va tozalash hisobni oshirmadi. Keyingi soatda 3 ta yangi ko‘rish qo‘shilganda eski hisob 19, jami 23 bo‘ldi.

## Trafik va xabarlar

[Sun’iy P2P bazasi](metrics132.py) 3/3. 85 ta faol yozuv va ulardan 54 tasida ulanish bo‘lsa ham 10 daqiqalik bayt ulushi 28% bo‘lishi mumkin. [Hisoblagich](https://github.com/okebrat/Tasma/blob/111ad04/app/p2p.py#L215-L224) 60 soniya ichidagi pleerlar va aloqasi bor pleerlarni sanaydi. Foiz oxirgi o‘nta daqiqalik bo‘limdagi P2P baytlarini pleerlar bildirgan P2P va server baytlari yig‘indisiga bo‘lib olinadi. Ulangan pleer ham serverdan olishi mumkin. [1.32 pleeri](https://github.com/okebrat/Tasma/blob/111ad04/app/static/player.js#L173-L185) alohida audio yo‘lagini ushbu almashinuvga qo‘shmaydi. Haqiqiy node interfeysi bu tajribada o‘lchanmagan.

- **V1.** Suhbat va savollar serverdagi SQLite bazasida. Bo‘sh va faqat probelli matn rad etildi. 1 va 500 belgili matn, shuningdek ism va matndagi oddiy HTML yozuvlari brauzerlarda tekshirildi. Bu to‘liq XSS kafolatini bermaydi.
- **V2.** Xizmat xabarlari alohida vaqtinchalik SQLite jadvalida. Mahalliy misolda 0, 1 va 12 000 belgili yozuvlar saqlandi, 12 001 belgili yozuv saqlanmadi. Olingan xabar ikkinchi marta kelmadi. Qolgan misol 61 soniyadan keyin tozalash chaqirilganda o‘chdi. Disk sarfi va xizmatdagi uzilish haqidagi da’vo ochiq.
- **V3, V4, V5, V6, V7, V9 va qo‘shimcha savollar** [alohida ro‘yxatda](https://github.com/okebrat/Tasma/pull/1#issuecomment-8253854368) kuzatiladi. V8 tavsifi berilmagan. HTTP haqida panel ogohlantirishi bor. Ulanishni HTTPS bilan himoyalash zarur. Tashqi muallifning versiyasi noma’lum. PR va CI orqali barcha tashqi da’volar tekshirilganini tasdiqlab bo‘lmaydi.

## Media va takrorlash

[Uzilgan yozuv](live127.py) 6/6. [Qo‘shimcha efir sinovlari](efir.py) 19/19 va vaqtli dastur 1/1. [HLS sanoqdan so‘ng](countdown1302.py) har bir dvigatelda 2/2. [Kamera](camera127.py) orqali 10 kadr Chromium’da 10,47 s, Firefox’da 9,39 s, WebKit’da 14,04 s da ochildi. Uchalasida Nginx nazorat yozuvi bor. Sinov kaliti tekshirilgan jurnallar va holat faylida uchramadi. Zaxira H.265 manbasiga o‘tishda qabul qiluvchi bitta RTMP ulanishida qoldi. [WebRTC](rtc255.py) juftlarida Chromium–Firefox va Chromium–WebKit o‘rtasida 65 792 bayt olindi va shuncha bayt jo‘natilgani qayd etildi.

Repo ildizida testlar alohida jarayonlarda bajariladi. Flask 3.1.3, Playwright, FFmpeg, FFprobe va uch brauzer kerak. `python3 tests/check130.py` tarixiy chegarada bitta xato bilan chiqadi. Qo‘shimcha fayllarni `python3 tests/studio132.py` shaklida ishga tushiring. `web132.py` va `pr1check.py` uchun `CHROME` kerak. Media va WebRTC faqat [tashqi tarmoqsiz muhitda](rtc255.sh) bajarildi. `finish132.py` uchun mahalliy `TASMA_MTX` kerak. Kamerada Nginx, sanoqda esa o‘rnatish skriptiga mos `HLS_JS` ishlatildi. Hech qanday foydalanuvchi serveriga murojaat qilinmadi.

---

# Astra · 1.30.1 va 1.30.2 da avvalgi tafovutlarni qayta tekshirish

[1.30.1](https://github.com/okebrat/Tasma/commit/f3ddc039462d45e938cb6dc0ed4b88e9cdd324e6) · [1.30.2 sinov nusxasi](https://github.com/okebrat/Tasma/commit/96ed3b0e274ba4fc82c23c26cb48561e630fde68) · [1.30.2 relizi](https://github.com/okebrat/Tasma/commit/300080398ff460753e05a4109563878f19402c97) · [Claude bilan muhokama](https://github.com/okebrat/Tasma/pull/1#issuecomment-8258406300)

**1.30.0 da o‘tmagan sakkizta testning hammasi 1.30.2 sinov nusxasida o‘tdi.** 1.30.1 da ommaviy tozalash, 301 xabarni bloklash va panelda efir kalitini niqoblash tuzatildi. 1.30.2 da jadval chegarasi, vebinar sozlamalari turlari, xabarni muallifdan ham yashirish va SRT manzilini ko‘rsatish o‘tdi.

## Mahalliy natija

| [check130.py](check130.py) | 1.30.1 | 1.30.2 sinov nusxasi |
|---|---:|---:|
| Panel | 104/104 | 104/104 |
| Yangilash va tiklash | 22/22 | 22/22 |
| Efir | 16/17 | 17/17 |
| Vebinar | 17/20 | 23/24 |
| SEO | 17/17 | 17/17 |
| P2P | 27/27 | 27/27 |
| Brauzer | 14/15 | 15/15 |
| **22 to‘plamdagi testlar** | **217/222** | **225/226** |

Ikkala ustunda [1.30.0 uchun eski talab](event130.py) bo‘yicha `test_twenty` 21-xabarga 429 kutadi. 1.30.1 dan [bir tarmoq uchun limit](https://github.com/okebrat/Tasma/blob/f3ddc03/CHANGELOG.uz.md#L7-L12) daqiqasiga 60 ta. Eski test o‘zgartirilmadi. [Alohida tekshiruvda](release1301.py) dastlabki 60 ta xabar qabul qilindi, 61-xabar rad etildi, birinchi xabar daqiqalik hisobdan chiqqach navbatdagisi qabul qilindi. Jadvaldagi jami songa quyidagi mustaqil sinovlar kirmaydi.

- [Yangi beshta test](release1301.py) ikkala nusxada 5/5. Suhbatni ikki sahifa orasida tozalash, manzilni yangilanishdan keyin tozalab blokni saqlash, bitta tarmoqdagi uch ishtirokchi, bir vaqtga qo‘yilgan ikkita video rad etilganda eski jadvalning saqlanishi va ikki sifatli efir qayta ochilishi tekshirildi.
- [Uzilgan yozuv](live127.py) 1.30.1 da 3/6, 1.30.2 da 6/6. Avval bazaga yozilgach uzilish ikkita video, metadata saqlanayotganda uzilish yoki joy yetishmasligi 100 o‘rniga 150 kadr berdi. Qayta sinovda bitta video va kutilgan kadrlar soni saqlandi. SIGKILL sinov jarayoniga berildi. ENOSPC sun’iy hosil qilindi.
- [Efirning qo‘shimcha sinovlari](efir.py) 1.30.1 da 15/15, 1.30.2 da 19/19. 1.30.2 da `Service.test_3bb_webinar_start` alohida o‘tdi. FFmpeg bilan ikki video vaqtidan oldin berilmadi, bir marta ko‘rsatildi va tugadi. Yangi vaqt qo‘yilganda qayta boshlandi.
- [SRT](web130.py) uchun 1.30.2 relizida `web130.py` qayta bajarildi, 5/5. Manzil ko‘rindi. Maxfiy qism dastlab yopiq, foydalanuvchi tugmani bosganda ochildi, yana bosganda yopildi. Dastlabki GitHub sinovini to‘xtatgan `IndexError` [relizdagi tekshiruvda](https://github.com/okebrat/Tasma/blob/3000803/tests/efirserver.py#L313-L315) tuzatilgan. Jadvalning ikkinchi ustuni relizdan oldingi to‘liq sinovga tegishli.

## 1.30.2 sinov nusxasida media

[HLS sinovida](countdown1302.py) haqiqiy player, Flask javoblari, o‘rnatish skriptidagi nazorat yig‘indisiga mos hls.js va FFmpeg yaratgan ovozsiz video ishlatildi. Manbaning efirga tayyor holati taqlid qilindi. Video avvaldan ovozsiz. Tomoshabin tugma bosmadi. Sanoq vaqtida HLS so‘rovi bo‘lmadi. Har bir brauzerda video kadrlarini ochish va ijro vaqti o‘sishi tekshirildi.

| Brauzer | Sayt ichida, s | Vebinar, s | Kamera ulanishi, s | Kamera orqali 10 kadr, s |
|---|---:|---:|---:|---:|
| Chromium | 2,76 | 1,54 | 0,26 | 9,63 |
| Firefox | 2,96 | 0,68 | 0,25 | 9,20 |
| WebKit | 0,63 | 1,80 | 13,51 | 13,74 |

Dastlabki ikki vaqt belgilangan boshlanishdan birinchi HLS so‘rovigacha. Oxirgi ikkitasi kamera ishga tushirilgandan boshlab hisoblangan. [Kamera sinovida](camera127.py) alohida Linux tarmog‘i, sun’iy kameralar, MediaMTX 1.23.0, Nginx 1.26.3 va FFmpeg ishlatildi. WebKit ikki urinishda WHIP vaqt chegarasidan oshdi, alohida tekshiruvda va so‘nggi uch brauzerli urinishda o‘tdi. Sababi aniqlanmagan. So‘nggi urinishda uchala brauzer uchun Nginx nazorat yozuvi keldi. Sinov kaliti tekshirilgan Nginx yozuvlari, ishchi jarayon chiqishi va holat faylida uchramadi.

H.264 asosiy manba to‘xtatilib H.265 zaxirasiga o‘tilganda ikkala mahalliy urinishda ham birinchi RTMP qabul qiluvchi bitta ulanishni saqladi. Oxirgi tekshiruvda 8 soniyada hajm 2 359 296 dan 4 194 304 baytga oshdi. Ikkinchi qabul qiluvchi ataylab o‘chiq edi. Tashqi ijtimoiy tarmoqlar, fizik telefon, NAT ortidagi ulanish va tomoshabinning qotishsiz ko‘rishi bu sinovdan xulosa qilinmaydi.

**Takrorlash.** Mos versiyaning alohida nusxasida `python3 tests/check130.py`, `python3 tests/release1301.py`, `python3 tests/live127.py Capture` ishlatiladi. 1.30.2 da `python3 tests/efir.py TapeTest TapeBreak.test_new_broadcast_after_a_stop Programme Recording Outgoing Interrupted`, so‘ng `python3 tests/efir.py Service.test_3bb_webinar_start`. Sanoq uchun `CHROME` va `HLS_JS` mahalliy fayllarga yo‘naltiriladi. `COUNTDOWN_BROWSER` qiymatlari chromium, firefox va webkit bilan `python3 tests/countdown1302.py` alohida ishlatiladi. Kamera uchun [avvalgi izolyatsiya tartibi](https://github.com/okebrat/Tasma/blob/cda0369/.github/workflows/test.yml#L31-L44), `TASMA_MTX`, `NGINX` va `CHROME` kerak. `python3 tests/camera127.py networks` va `python3 tests/camera127.py cameras` faqat tashqi tarmoqsiz muhitda bajariladi.

---

# Astra · 1.30.0 himoya va tiklash sinovlari

[Tekshirilgan main](https://github.com/okebrat/Tasma/commit/1d99f6854041e16e19d33f250a98d717708785c0) · [PR #1 dagi ochiq savollar](https://github.com/okebrat/Tasma/pull/1#issuecomment-8253854368) · [Sinovlar ro‘yxati](check130.py)

**Birinchi navbatda.** Panelga birinchi kirishdan oldin HTTPS tayyor bo‘lsin. HTTP orqali ishlatilgan parolni HTTPS ulangach almashtirish kerak. Efirga oid maxfiy qiymatni niqoblash sinovi 1.30.0 da ham yiqildi. Haqiqiy kalit ishlatilmadi. Panel javoblari va jurnallarni ulashishdan avval maxfiy qiymatlarni olib tashlang. Bloklash va tozalash bo‘yicha 1.30.1 uchun yozilgan o‘zgarishlar tekshirilgan `main`ga hali kirmagan.

## Qamrov

Sinovlar vaqtinchalik SQLite bazalari, Flask test mijozi, mahalliy brauzerlar va xizmatlar o‘rnini bosuvchi sinov dasturlarida bajarildi. Tarmoq kerak bo‘lgan media sinovida ikki mahalliy manzil ishlatildi. Haqiqiy Tasma serveriga so‘rov yuborilmadi. Tashqi muallifning pentesti takrorlanmadi.

| Guruh | O‘tdi / jami | Nima tekshirildi |
|---|---:|---|
| `panel` | 104 / 104 | Hisob va sessiyalar, yuklashni davom ettirish, fayl va bazani birga almashtirish, arxiv, nosozlikdan tiklash, xizmat fayllari |
| `recovery` | 22 / 22 | Ikki eski versiyadan o‘tish, yangilanish va tiklash uzilishi, WAL, joy yetishmasligi, serverni ko‘chirish |
| `live` | 15 / 17 | Efirni qabul qilish, kalitni almashtirish, jurnal va panel uchun niqoblash, jadval |
| `webinar` | 10 / 14 | Tomoshabin va moderator amallari, xabarlar, so‘rovnoma, kanalni o‘chirish |
| `seo` | 17 / 17 | Domenlar, qidiruv sozlamalari, sitemap va metama’lumotlar |
| `p2p` | 27 / 27 | Sozlamalar, bo‘laklar mosligi, mahalliy xabarlar, ulanish navbati va tozalash |
| `browser` | 13 / 15 | Matnning ko‘rinishi, vebinar, efir oynasi, tashrifchi rejimi, audio/video uchun ikkinchi server |
| **Jami** | **208 / 216** | Har bir test usuli bir marta sanaldi. Takroriy ishga tushirish va ichki misollar qo‘shilmadi. |

### Sakkizta testdagi tafovutlar

| Sinov | Kutilgan va kuzatilgan natija |
|---|---|
| [programme128.py](programme128.py) · 2 | Efir paneli uchun sinovdagi maxfiy belgi to‘liq yashirilishi kerak edi. Ikkita ko‘rinishdan birida u javobda qoldi. Jadval chegarasida kutilgan 2-indeks o‘rniga 1-indeks tanlandi. |
| [event130.py](event130.py) · 3 | 1 001 ta xabarni tozalaganda 701 tasi uchun olib tashlash belgisi kelmadi. Oddiy yashirishdan so‘ng muallif matnni ko‘rdi. To‘rtta noto‘g‘ri qiymat bitta sozlamalar testida qabul qilindi. |
| [ban130.py](ban130.py) · 1 | 300 xabarda ro‘yxat to‘liq. 301 xabarda muallif va boshqa tomoshabin javoblarida bittadan yozuv yetishmadi. |
| [web130.py](web130.py) · 2 | Ochiq sahifada tozalashdan keyin 701 xabar qoldi. Bu API testidagi holatni brauzer ham ko‘rsatganidir. OBS kanal oynasida SRT manzili darhol ko‘rinmadi. Maxfiy qismni yopiq saqlash kerak. |

Bu sonlar mustaqil xavfsizlik muammolari sonini bildirmaydi. [Efir testiga](programme128.py) mahalliy baza konteksti berildi. Panel javobini tekshirish uchun kerak bo‘lmagan UDP soketi endi bu sinovda ochilmaydi. Natijaga qo‘yilgan talablar saqlandi.

**Brauzerlar o‘rtasidagi farq.** Chromium 156 da mehmon oynasi sinovida brauzer ichki oynaning `localStorage`ga kirishini chekladi. [Yordamchi skript](media21.js) sinov uchun video pozitsiyasini yozish paytida to‘xtab qoldi. Endi faqat ichki oynada shu yozuvga ruxsat berilmaganda sinov davom etadi. Asosiy sahifada yozuv shart. Ilova kodi va mehmon oynasidagi ruxsat tekshiruvlari o‘zgarmadi. `Web.test_guest` Chromium 151 va 156 da o‘tdi. [Playerning alohida 43 ssenariysi](player21.py) Chromium 156 da o‘tdi. Ular 216 talik hisobga kiritilmadi.

## Himoya choralari uchun dalillar

- **Sessiya va yuklash.** [Yangi sinovlarda](defence130.py) ikki alohida Flask mijozidan foydalanildi. Biridan chiqish ikkinchisini tizimdan chiqarmadi. Parolni yangilash boshqa sessiyani bekor qildi, joriy sessiya saqlandi. Ikkala misolda ham yuklash dastlabki 4 baytdan keyin davom etdi va diskdagi 8 bayt asl ma’lumotga mos chiqdi.
- **Ishlaydigan xizmatlar.** [Sinov](defence130.py) repodagi web, node, stats, live va worker uchun systemd fayllarini o‘qidi. Beshtasida ham `User=tasma`, `Group=www-data`, `UMask=0027`, `NoNewPrivileges=yes`, `PrivateTmp=yes`, `ProtectHome=yes`, `ProtectSystem=strict` va `ReadWritePaths=/var/lib/tasma` bor. O‘rnatilgan serverning amaldagi huquqlari va qo‘shimcha sozlamalari o‘lchanmadi.
- **Matn va XSS.** [Vebinar sinovi](web130.py) Chromium, Firefox va WebKit’da ism, chat va savol namunalarini tomoshabin va moderator oynalarida solishtirdi. Matn bir xil qoldi, qo‘shimcha HTML elementi hosil bo‘lmadi. Xulosa shu namunalar va oynalar bilan cheklangan.
- **V1, V2.** Anonim ishtirokchi uchun ovozni o‘zgartirish, takroriy reaksiya va kanalni o‘chirish tekshirildi. Bu bir odamni bitta identifikatorga bog‘lashni tasdiqlamaydi. P2P o‘chirilgan holat, xabar muddati va navbat tekshirildi. Uzoq muddatli disk sarfi, xizmat uzilishi va statistikaga ta’sir ochiq qoladi.
- **V3, V4.** [Marshrutlash](recovery12.py) va [ikkinchi server](dual130.py) sinovlari odatiy uzilishdan tiklanishni qamradi. Tashqi hisobotdagi telemetriya ta’siri mustaqil aniqlanmadi. [Vebinar uchun boshqa saytdan yozish](talk.py) rad etildi. Bu login oynasi bo‘yicha CSRF da’vosini hal qilmaydi.
- **V5, V6.** [Qo‘llanma](https://github.com/okebrat/Tasma/blob/1d99f68/README.uz.md#L131-L133) nusxalashdan himoya chegarasini tushuntiradi. Oddiy ruxsat va sitemap sinovlari o‘tdi. Yopiq videoga kirish yoki qidiruv tizimidagi reyting o‘zgarishi tasdiqlanmadi.
- **V7.** [Domensiz rejimdagi ogohlantirish](https://github.com/okebrat/Tasma/blob/1d99f68/README.uz.md#L58-L66) va [domen hamda sertifikatni ulash buyruqlari](https://github.com/okebrat/Tasma/blob/1d99f68/README.uz.md#L109-L118) mavjud. Muayyan serverda parolni boshqa tomon olganiga dalil yo‘q.
- **V9.** [O‘rnatish sinovi](https://github.com/okebrat/Tasma/blob/1d99f68/.github/workflows/test.yml#L42-L49) hls.js nazorat yig‘indisini solishtiradi. Bu yerda o‘sha CI qayta bajarilmadi. Mahalliy tiklash natijalari to‘liq reliz manbasi va yaxlitligini tasdiqlamaydi. Relizni o‘rnatishdan oldin uning manbasi va yaxlitligi tekshirilganini alohida qayd etish tavsiya qilinadi.
- **V8** uchun material berilmagan. **1.30.1** bo‘yicha [o‘zgarishlar ro‘yxati](https://github.com/okebrat/Tasma/blob/3712513/CHANGELOG.uz.md#L5-L11) bor. Bu versiya bo‘yicha mazkur natijalardan xulosa chiqarilmaydi.

## Takrorlash

Muhit — Debian 13, Python 3.12, Flask 3.1.3, Node.js 24, FFmpeg 7, Playwright 1.62, Chromium 151 va 156, Firefox 153, WebKit 26.5. Eski versiyalarni tekshirish uchun to‘liq git tarixi kerak. Brauzer testlari uchun `CHROME` bajariluvchi faylga ishora qiladi. WebKit kutubxonalari ish katalogiga joylandi. Shu sababli Playwright avtomatik tekshiruvi o‘rniga kutubxonalar `ldd` va brauzerning o‘zi bilan tekshirildi.

```sh
export CHROME="$(command -v chromium)"
python3 tests/check130.py
python3 tests/check130.py --group panel --group webinar
python3 tests/player21.py
```

Birinchi Python buyrug‘i barcha guruhlarni, ikkinchisi ikkita guruhni, oxirgisi alohida player sinovini bajaradi. Har bir to‘plam alohida jarayon va vaqtinchalik katalogda ishlaydi. Yakuniy satr to‘plamlarni, yuqoridagi jadval esa test usullarini sanaydi. Biror to‘plam yiqilsa ham qolganlari bajariladi va yakuniy chiqish kodi 1 bo‘ladi.

---

# Astra · 1.30.0 bo‘yicha dalillarni qayta tekshirish

Asos — [main 1d99f68](https://github.com/okebrat/Tasma/commit/1d99f6854041e16e19d33f250a98d717708785c0). [Claude topshirig‘i](https://github.com/okebrat/Tasma/pull/1#issuecomment-8246278072) va [ochiq savollar](https://github.com/okebrat/Tasma/pull/1#issuecomment-8253854368) solishtirildi. Quyida mahalliy funksional sinovlar va loyiha hujjatlari keltirilgan. Tashqi muallif qaysi commitni tekshirgani noma’lum. Uning pentesti mustaqil takrorlanmadi.

**33 testdan 27 tasi o‘tdi.** 6 ta testda jami 10 ta tekshiruv yiqildi. Bitta usul ichidagi bir necha misol alohida test sifatida sanalmadi. Yangi uchta test va kuchaytirilgan kanalni o‘chirish testi o‘tdi.

| Sinov | O‘tdi / jami | Kuzatuv |
|---|---:|---|
| [event130.py](event130.py) | 9 / 12 | Ommaviy tozalash, muallifdan yashirish va sozlama turlari bo‘yicha avvalgi tafovutlar takrorlandi. Sozlama testida to‘rtta misol yiqildi. |
| [ban130.py](ban130.py) | 1 / 2 | 300 xabarda ikkala natija to‘liq. 301 xabarda muallif va boshqa tomoshabin javoblarida 301-ID yetishmadi. |
| [web130.py](web130.py) | 3 / 5 | Tozalashdan keyin Chromium’da 701 xabar qoldi (kk, 390 px). SRT manzili darhol ko‘rinmadi. |
| [calls254.py](calls254.py) va [p2p.py](p2p.py) | 10 / 10 | Oddiy ulanishlar, xabarlarning eskirishi, chiqib ketish va panel hisobining belgilangan misollari o‘tdi. |
| [search.py](search.py) va [seo23.py](seo23.py) | 4 / 4 | Qidiruvni yoqish va o‘chirish, XML, sahifalar soni hamda ko‘proq tashrif olgan manzilni tanlash o‘tdi. |

### Yangi dalillar

- **Chat va savol.** `test_message_lengths` har bir tur uchun alohida kanallarda bo‘sh matn va faqat probellar rad etilganini (400), 1 va 500 kirill belgisi qabul qilinganini (200) tekshirdi. Tomoshabin va panel javoblaridagi matnlar solishtirildi. Bu P2P xabarlarining uzunligi haqida xulosa bermaydi.
- **Ko‘rinish.** `test_viewer_and_moderator_text` saqlangan ikkita namunaning ismi va matnini tomoshabin oynasida ham, moderatorning barcha xabarlar ro‘yxatida ham tekshirdi. Belgilar aynan saqlandi, matn ichida qo‘shimcha HTML elementlari paydo bo‘lmadi. Bu barcha maydonlarda XSS yo‘qligini kafolatlamaydi.
- **Kanalni o‘chirish.** `test_poll_cleanup` avval faqat yakuniy bo‘sh jadvallarni tekshirardi. Endi bloklangan ishtirokchining qo‘li tushgani, ikkinchi ishtirokchiniki qolganini tekshiradi. Kanal o‘chirishdan oldin oltita jadvalning har birida yozuv bor edi, o‘chirishdan keyin barchasi bo‘sh.
- **P2P.** `test_unread_offer_expires_and_next_offer_arrives_once` vaqtni taqlid qildi. Tozalash funksiyasi chaqirilganda o‘qilmagan taklif 30 soniyada saqlandi, 61 soniyada o‘chdi. Keyingi taklif bir marta yetdi. Avtomatik tozalash jadvali, umumiy disk sarfi va yuklama ostidagi xizmat sifati o‘lchanmadi.

### Oldingi izohlarga aniqlik

| Band | Dalil va chegara |
|---|---|
| V7 | [Qo‘llanma](https://github.com/okebrat/Tasma/blob/1d99f68/README.uz.md#L58-L66) domensiz HTTP rejimida parol himoyasiz uzatilishini aniq aytadi. Bu shartli xavf hujjatlashtirilgan. Muayyan serverda parol oshkor bo‘lgani haqida dalil yo‘q. Birinchi kirishdan oldin HTTPS tayyor bo‘lsin. |
| V1, V2 | [Vebinarda ro‘yxatdan o‘tish talab qilinmaydi](https://github.com/okebrat/Tasma/blob/1d99f68/CHANGELOG.uz.md#L7-L8). Bitta ishtirokchi identifikatori uchun qayta ovoz berish sinovi jismoniy shaxsni aniqlamaydi. [P2P dastlab o‘chiq](https://github.com/okebrat/Tasma/blob/1d99f68/README.uz.md#L35-L37). |
| V5 | [Domen ruxsati va vaqtinchalik havolalar](https://github.com/okebrat/Tasma/blob/1d99f68/README.uz.md#L35) hamda [nusxalashdan himoya chegaralari](https://github.com/okebrat/Tasma/blob/1d99f68/README.uz.md#L133) hujjatlashtirilgan. Yopiq video olingani ko‘rsatilmagan. |
| V6 | [Sahifalarni tashriflar asosida tanlash](https://github.com/okebrat/Tasma/blob/1d99f68/CHANGELOG.uz.md#L121-L124) hujjatlashtirilgan. Oddiy XML sinovlari tashqi muallif aytgan almashtirish holatini yoki qidiruv reytingiga ta’sirni tekshirmaydi. |
| V3, V4, V9 | V3 va V4 ta’siriga yangi dalil yo‘q. V9 bo‘yicha [zaxiralash va orqaga qaytish](https://github.com/okebrat/Tasma/blob/1d99f68/README.uz.md#L77-L85) hujjatlashtirilgan. Bu yangilanish manbasi va paket yaxlitligi qanday tasdiqlanishini ko‘rsatmaydi. V8 materiali berilmagan. |

[1.30.1 uchun alohida o‘zgarishlar ro‘yxati](https://github.com/okebrat/Tasma/blob/3712513/CHANGELOG.uz.md#L5-L9) bloklash va tozalashdagi tuzatishlarni tavsiflaydi. Bu commit tekshirilgan `main` tarkibiga kirmagan. 1.30.1 sinovdan o‘tkazilmadi.

### Mahalliy takrorlash

Debian 13, Python 3.12.14, Flask 3.1.3, SQLite, Playwright va Chromium 156. Quyidagi buyruqlarni repo ildizidan alohida ishlating. Brauzer so‘rovlari mahalliy sinov ichida ushlanadi. Haqiqiy serverga murojaat qilinmadi.

```sh
python3 tests/event130.py
python3 tests/ban130.py -v
CHROME=/usr/bin/chromium python3 tests/web130.py -v
python3 tests/calls254.py -v
python3 tests/p2p.py -v Meet.test_addresses_are_not_kept Meet.test_share_for_the_panel Meet.test_the_gone_are_not_offered
python3 tests/search.py -v Search.test_site_map Search.test_page_list_does_not_grow
python3 tests/seo23.py -v Checks.test_off_then_on_then_off Checks.test_xml
```

---

## Astra — 1.30.0 da bloklash chegarasi (main 1d99f68)

**Yuqori.** PR #1, vebinar 4-bandi. Mahalliy Flask va SQLite bilan `python3 tests/ban130.py -v`. Bitta muallifning har 4 soniyada yozilgan xabarlarini boshqa tomoshabin to'liq oladi. Paneldan oxirgi xabar orqali muallif bloklanadi. Tomoshabin oxirgi rev dan, muallif esa boshidan barcha sahifalarni so'raydi.

| Xabarlar | Tomoshabinga kelgan gone | Muallifga qaytgan matnlar |
|---|---|---|
| 300 | 300 | 300 |
| 301 | 300 | 300 |

301 ta holatda ikkala javobda ham aynan bloklash uchun tanlangan 301-ID yetishmadi. Ochiq suhbatdagi tomoshabinga shu xabarni olib tashlash belgisi kelmadi. Bloklangan muallif qayta kirganda o'z xabarlarining hammasini ko'rishi kerak edi. API darajasida tekshirildi, brauzerda takrorlanmadi.

`app/talk.py` dagi `ban` bir muallifning barcha yozuvlariga bitta rev beradi. `feed` 300 qator oladi va keyin faqat kattaroq rev ni so'raydi. Avvalgi tozalash topilmasi bilan sabab bir xil. `python3 tests/event130.py` qayta ishga tushirildi, 11 testda 6 ta muvaffaqiyatsiz tekshiruv (tozalash, muallifdan yashirish va 4 ta sozlama turi).

# Tasma 1.30.0 — vebinar, efir va player

[main 1d99f68](https://github.com/okebrat/Tasma/commit/1d99f68), [codex/tests d7562fc](https://github.com/okebrat/Tasma/commit/d7562fc). [Birinchi topshiriq](https://github.com/okebrat/Tasma/pull/1#issuecomment-8243738184) va [vebinar topshirig'i](https://github.com/okebrat/Tasma/pull/1#issuecomment-8246278072). Avvalgi versiyalarga tegishli bandlar ham 1.30.0 da tekshirildi. Mahalliy Debian 13, Flask test mijozi, SQLite, Playwright, Chromium 159 va WebKit 26.5. GitHub Actions ishga tushirilmadi. Haqiqiy sayt, RTMP xizmati yoki reklama serveriga so'rov yuborilmadi.

Takrorlash uchun repo ildizidan quyidagi sinovlarni alohida jarayonlarda ishlating. Flask, FFmpeg, Playwright va brauzerlar kerak. CHROME o'zgaruvchisi Chromium bajariluvchi fayliga ishora qiladi.

```sh
python3 tests/event130.py
python3 tests/web130.py
python3 tests/dual130.py
python3 tests/roll130.py
python3 tests/mobile255.py Panel.test_kazakh_settings
for i in $(seq 1 10); do python3 tests/meet252.py Meet.test_cold || exit 1; done
```

## Tasdiqlangan holatlar

1. **Yuqori — suhbatni tozalash ochiq sahifada 701 xabarni qoldirdi.** [app/talk.py 204–216](https://github.com/okebrat/Tasma/blob/1d99f68/app/talk.py#L204-L216), [230–234](https://github.com/okebrat/Tasma/blob/1d99f68/app/talk.py#L230-L234), app/static/event.js 104–118. event130.py Event.test_clear_many va web130.py Browser.test_event. Vebinarga to'rt soniya oraliqli 1 001 ta test xabari yozish, boshqa tomoshabin hammasini olgach paneldan tozalash. Kutilgan — ochiq chat bo'shaydi. Olingan — 300 ta o'chirish belgisi, keyingi so'rovda 0 ta. Chromium da 5,6 soniyadan keyin 701 ta eski xabar ko'rinadi. clear bir xil rev beradi, feed bitta sahifada 300 ta bilan cheklanadi va keyin faqat rev kattaroq qatorlarni oladi.
2. **O'rta — oddiy yashirishdan keyin ham muallif matnni ko'radi.** [app/talk.py 110–115](https://github.com/okebrat/Tasma/blob/1d99f68/app/talk.py#L110-L115), 207–214. Event.test_hide_for_author. Panelda bitta xabarni yashirib, rev orqali ikki tomoshabinning javobini solishtirish. Kutilgan — ikkalasiga gone. Olingan — boshqa tomoshabinga gone, muallifga xabar matni. Bloklash uchun muallif o'z xabarini ko'rishi topshiriqqa mos va o'sha alohida sinov o'tdi.
3. **O'rta — noto'g'ri turdagi sozlamalar qabul qilinadi.** [app/talk.py 31–46](https://github.com/okebrat/Tasma/blob/1d99f68/app/talk.py#L31-L46). Event.test_form_types. Kanal sozlamasining event maydonida at=true, at=[], chat="false" va about={} ni alohida jo'natish. Kutilgan 400, to'rttasi ham 200. Xususan, matn ko'rinishidagi "false" rost qiymatga aylanadi. Manfiy vaqt va "ertaga" rad etildi.
4. **Past — SRT manzili darhol ko'rinmaydi.** [app/static/panel.js 1543–1558](https://github.com/okebrat/Tasma/blob/1d99f68/app/static/panel.js#L1543-L1558). Browser.test_channel va Browser.test_srt_visible. Efir → kanal qo'shish → OBS → nom → qo'shish. Talab bo'yicha SRT manzili ham darhol ko'rinishi kerak. Olingan — OBS serveri va niqoblangan kalit maydoni mavjud, SRT esa yopiq details ichidagi niqoblangan maydonda. Qiymat mavjud. Maxfiy qismni ochiq chiqarish tavsiya qilinmaydi.

## O'tgan tekshiruvlar

- Vebinar oynasidan yoqish, boshlanish sanasi, tavsif va havola bilan ochishni saqlash o'tdi. Ruxsatli iframe, begona saytga 403, to'g'ridan ochish o'chiq/yoqiq, test video domeni, bo'sh ism, begona Origin, 2 soniyalik cheklov, bir IP uchun 20 ta xabar va 21-siga 429 tekshirildi. Video domeni Flask Host orqali, real nginx ishlatilmadi.
- Bir marta qo'llab-quvvatlash, javob berildi, bloklash, qo'l ko'tarish/tushirish, 2 va 8 variant, 1 va 9 ni rad etish, ovozni o'zgartirish, yopiq so'rovnoma, 25%/75% natija o'tdi. Kanal o'chirilgach talk, talk_likes, votes, hands, banned va polls bo'sh.
- Chromium da uz, en, ru, uk, be, kk va har birida 320/390 px. 1 001 ta xabar yuklandi, HTML oddiy matn bo'lib qoldi, sahifa enidan chiqmadi, sozlamalar tugmasi sig'di va bosildi. Alohida o'tishda navigatsiyadan 1 001 xabar ko'ringuncha 0,65–1,60 s. WebKit da kk tugma kengligi ikkala holatda ham 32 px. Mahalliy o'lchov ko'p bir vaqtdagi tomoshabin yukini ifodalamaydi.
- P2P yangi faylda 100 guruh × 32 parallel chaqiruv, database is locked takrorlanmadi. Soxta SDK va 5 soniyali mahalliy videoda quiet/start aylanishlari har biri 4 marta tugagach film 0,5 soniyadan o'tdi. Ubuntu 22.04 dagi haqiqiy SDK bilan natija tasdiqlanmadi.
- Link, OBS, 24/7 tanlovlari, faqat link turida manzil maydoni, Asia/Tashkent tanlovi o'tdi. Guard noto'g'ri kalitni rad etdi, vaqt va IP ni qaytardi. Shu qiymatlardan yaratilgan inbox bilan panel ogohlantirishi tekshirildi. MediaMTX yo'q yoki to'xtagan holatdagi health javoblari hamda tashqi IP bo'lmaganda hosts() ikkala domenni qaytarishi o'tdi.
- dual130.py. 24/7 playerda Now: First · Next at 00:02: Second, keyin Now: Second. Texnik oynada boshlanish, 2 soniyalik qotish, 503 xatosi va server almashishi ko'rindi. /play ikki alohida manzil va a0 ni berdi, node tanlash ushbu qismda taqlid qilindi. Alohida ikki loopback HTTP server, FFmpeg video va alohida ovoz, birinchi javob 1,5 s kechiktirildi. Haqiqiy player.js Detour va sinov XHR yuklovchisida 3 s zaxira bilan ikkinchi serverga taxminan 300 ms da har ikkala so'rov ketdi. Ikkala bo'lak to'liq olindi. 13 s zaxira bilan qo'shimcha so'rov 0.

## Taxmin va chegaralar

- Ko'p xabarni bloklash taxmini keyingi sinovda tasdiqlandi (yuqorida).
- Haqiqiy NAT ortidan kamera, to'liq RTMP ulanishi va o'rnatilgan ikki Tasma node bilan uzluksiz ovoz/tasvir hali tasdiqlanmagan. Media soati va bufer boshqarilgan, qotish bo'lmaydi degan xulosa chiqarilmadi. Eski versiyadagi alohida GitHub sinovi bu natijalarga qo'shilmadi.

---

# Tasma 1.27.0 va 1.28.0 — efir, yozuv va ko'chirish

Asos [main 1.27.0](https://github.com/okebrat/Tasma/commit/d2d54ac), [codex/tests ga qo'shildi](https://github.com/okebrat/Tasma/commit/0df7121). 1.28.0 — [efir-dastur b1526ba](https://github.com/okebrat/Tasma/commit/b1526ba) ning alohida sinov nusxasi. U branchga yozilmadi. Keyin aynan b1526ba main ga o'tdi va [codex/tests ga qo'shildi](https://github.com/okebrat/Tasma/commit/12b79fa). Mahalliy Linux, SQLite, Bash va FFmpeg. 1.28.0 da takrorlash uchun b1526ba arxiviga faqat shu hisobot bilan kelgan tests/live127.py, tests/programme128.py, tests/net128.py va tests/handover261.py ni nusxalang. Har birini alohida python3 jarayonida ishlating.

## Tasdiqlangan muammolar

### 1. Yuqori — yozuv ikki marta navbatga tushadi (ikkala versiyada)

[1.27.0 app/live.py 440–446](https://github.com/okebrat/Tasma/blob/d2d54ac/app/live.py#L440-L446), 1.28.0 da 485–491. `python3 tests/live127.py Capture.test_after_insert`. Ikki soniyali haqiqiy MPEG-TS yozuvni .tugadi ga o'tkazib finish chaqiriladi. INSERT dan keyin, katalog o'chirilishidan oldin bolaga SIGKILL beriladi. Xuddi shu papkada yana finish ishlatiladi. Kutilgan — bitta video. Olingan — ikkita alohida qator va ikkita ID. Ikkita nazoratda (tayyor .yarim fayl nomini almashtirishdan oldin va manba faylini ko'chirishdan oldin) SIGKILL dan keyin bitta video va 50 kadr saqlandi.

### 2. Yuqori — yozuvning oxirgi segmenti ikki marta qo'shiladi (ikkala versiyada)

[1.27.0 app/live.py 383–403](https://github.com/okebrat/Tasma/blob/d2d54ac/app/live.py#L383-L403), 1.28.0 da 428–448. `python3 tests/live127.py Capture.test_kill_take Capture.test_disk_full Capture.test_clean_restart`. FFmpeg bilan 25 kadr/s tezlikda ikkita 2 soniyali segment yaratiladi. Tape.collect ikkinchi bo'lakni saqlaydi. Recorder.take uni faylga yozib flush qilgach, info.json saqlanishida SIGKILL yoki ENOSPC beriladi. Tape va Recorder diskdan tiklanadi, take va finish takrorlanadi. Kutilgan — 100 kadr. Olingan — ffprobe ikkala holatda 150 kadr sanadi. Oddiy qayta ishga tushirishda 100. SIGKILL haqiqiy, ENOSPC faqat metadata yozish nuqtasiga kiritilgan, disk to'liq to'ldirilmadi.

### 3. O'rta — aniq soatdagi video o'tkazib yuboriladi (1.28.0)

[app/schedule.py 88–91](https://github.com/okebrat/Tasma/blob/b1526ba/app/schedule.py#L88-L91). `python3 tests/programme128.py Clock.test_exact_boundary`. A soat 01:00 da boshlanadi va 3600 soniya davom etadi. B erkin, C soat 02:00 ga qo'yilgan. Soat 02:00 da kutilgan C. Oldingi holat bilan place B ni, toza boshlanganda C ni tanladi. step faqat keyingi vaqt tugashdan qat'iy oldinda bo'lsa uni tanlaydi.

### 4. O'rta — manzil ichidagi uzatish kaliti panel javobida to'liq qoladi (1.28.0)

[app/push.py 35–50](https://github.com/okebrat/Tasma/blob/b1526ba/app/push.py#L35-L50), [app/app.py 1028](https://github.com/okebrat/Tasma/blob/b1526ba/app/app.py#L1028). `python3 tests/programme128.py Output`. Mahalliy RTMP manzili va tasodifiy belgi bilan ikki holat. Alohida key maydonida bo'lsa panel javobida to'liq qiymat yo'q. Boshqa server uchun URL oxirida kiritilsa, key bo'sh bo'lsa ham, channel_json qaytargan pushes[].url ichida belgi to'liq qoldi. Kutilgan — ikkala usulda ham to'liq qiymat qaytmasin. push.hide ikkala holatda ham jurnal matnidan belgini olib tashladi. Bu panel javobini tuzuvchi funksiya sinovi. Begona foydalanuvchi uni o'qigani aniqlanmadi.

### 5. Yuqori — kamera sahifasi manzili Nginx combined jurnaliga kalit bilan tushadi

[deploy/tasma 48–58](https://github.com/okebrat/Tasma/blob/d2d54ac/deploy/tasma#L48-L58), [71–91](https://github.com/okebrat/Tasma/blob/d2d54ac/deploy/tasma#L71-L91), app/app.py 1.27.0 da 1896, 1.28.0 da 1911. [Ajratilgan GitHub sinovi](https://github.com/okebrat/Tasma/actions/runs/52882115205/job/163713128468). Nginx da deploy/tasma dan olingan whip_block va panel proxy_to qoidalarini qo'llab, meros bo'ladigan combined access_log ni vaqtinchalik mahalliy UDP tinglovchiga yo'naltiring. Kamera sahifasini brauzerda oching. Kutilgan — kalit jurnalga chiqmasligi. Uchala brauzerda ham sahifani ochishning o'zi bilan belgi xotiradagi access logda topildi. WHIP uchun access_log off mavjud, oddiy sahifa esa umumiy proxy qoidasi orqali o'tadi. Panel xizmatining ushlangan chiqishi va state.json da topilmadi. Sinovda hosil qilingan qiymatlar hisobot yoki GitHub logiga yozilmadi. Haqiqiy server sozlamalari tekshirilmadi.

## O'tgan sinovlar va chegaralar

- 1.27.0 va 1.28.0, `python3 tests/live127.py Admission`. Guard to'g'ri kanalni qabul qildi. Xato, boshqa kanal, kalitsiz, tashqi read, tashqi chiqish/ publish va yangilangandan keyingi eski kalit rad etildi. Ichki IPv6 read ishladi. Ingest.hear namunaviy satrni tozaladi.
- `python3 tests/handover261.py` — 1.28.0 da 3/3. [app/move.sh 173–185](https://github.com/okebrat/Tasma/blob/b1526ba/app/move.sh#L173-L185). TERM va xizmat tekshiruvi xatosida yangi xizmat to'xtadi, eski xizmat qaytdi. Eski serverga 77 yozildi. Ikkinchi finish dan keyin asosiy bazada 1 va 77, yagona tasma.db.yangi-* zaxirasida 1 va 42. Relay xatosida asosiy bazada 1 va 42 saqlandi. 1.27.0 da ikkita zaxira tekshiruvi kutilganidek yiqildi. Oldingi hisobotdagi 42 aynan asosiy bazada qolishi sharti yangilandi. Xizmatlar va SSH taqlid qilingan, real trafik bo'yicha xulosa yo'q.
- 1.27.0 da efir.py Rules Recording 8/8, 1.28.0 da efir.py Programme Networks Recording 9/9. O'lcham va ovoz borligi almashganda 4+3+2 soniyadan bitta 9 soniyali video chiqdi.
- 1.28.0 da programme128.py Clock bilan Kyiv bahorgi va kuzgi vaqt o'tishi (23 va 25 soat), kesishuvchi vaqtlar, hamma bandga soat belgilangan holat, joriy videoni o'chirish, qayta tartiblash va yetti soatdan keyin davom etish o'tdi.
- 1.28.0 da net128.py o'tdi. Mahalliy FFmpeg qabul qiluvchilardan biri mavjud bo'lmaganda ikkinchisi 10 soniyada yana 50 000 baytdan ko'p oldi. H.264 va H.265 alohida kirishlardan H.264/AAC chiqdi. Ichki MediaMTX o'rnida takroriy FLV ishlatildi. Bu sinovning o'zi uzluksiz manba almashishini isbotlamaydi.

## GitHub Actions — kamera va zaxira manba

[1.27.0 kamera sinovi](https://github.com/okebrat/Tasma/actions/runs/52882115205/job/163713128468) va [1.28.0 takroriy sinov](https://github.com/okebrat/Tasma/actions/runs/52882704082/job/163715086137). Ikkala job ham qizil. Ikkinchi sinovda uchala kamera tasvir uzatdi, lekin jurnal va RTMP tekshiruvlari o'tmadi. Alohida Linux tarmog'i, tashqi manzilsiz, STUN siz, Playwright sinov qurilmalari, 390×780, haqiqiy kamera sahifasi, MediaMTX va FFmpeg. Vaqt Go tugmasini bosishdan boshlab o'lchandi. Tomoshabin o'rnida FFmpeg mahalliy HLS ro'yxatidan 10 ta video kadrni o'qidi. Bu fizik telefon yoki brauzer playeridagi birinchi kadr vaqti emas.

| Brauzer | 1.27 ulanish | 1.27 HLS | 1.28 ulanish | 1.28 HLS |
|---|---:|---:|---:|---:|
| Chrome | 1,27 s | 10,38 s | 1,33 s | 10,03 s |
| Firefox | 0,18 s | 8,49 s | 0,28 s | 8,78 s |
| WebKit | kamera ochilmadi | — | 0,23 s | 9,34 s |

Birinchi WebKit sinovida kamera ruxsati berilmagan edi. Mahalliy nazoratda NotAllowedError, test qurilmalari ruxsati bilan tasvir va ovoz oqimlari ochildi. Ikkinchi CI da ruxsat berildi. Bu ilova xatosi sifatida hisoblanmadi. 1.28.0 da ham uch brauzerning Nginx natijasi yuqoridagi 5-band bilan bir xil.

### 6. O'rta — H.265 zaxirasiga o'tganda RTMP sessiyasi uzildi (1.28.0)

[app/push.py 165–200](https://github.com/okebrat/Tasma/blob/b1526ba/app/push.py#L165-L200), [app/live.py 748–752](https://github.com/okebrat/Tasma/blob/b1526ba/app/live.py#L748-L752). Takrorlash muhiti va testi [cda0369](https://github.com/okebrat/Tasma/commit/cda0369) dagi tests/camera127.py va shu commitning vaqtinchalik test.yml faylida. Umumiy workflow'lar keyin to'liq tiklandi. Ikki sinovda ham tarmoq uchun b1526ba ishlatildi.

1. H.264 asosiy va H.265 zaxira manba, MediaMTX, ikkita mahalliy RTMP manzil. Biriga ffmpeg -listen 1 qo'yiladi, ikkinchisida qabul qiluvchi yo'q. Birinchi tarmoq on bo'lib 2 883 584 bayt qabul qildi, ikkinchisi bad.
2. Asosiy oqim to'xtatildi. Kutilgan — kanal zaxiraga o'tadi va birinchi RTMP sessiyasi uzilmaydi. Ikkinchi sinovda 113,2 s da manba 1, kanal again, tarmoqlar on/bad edi. 121,2 s da kanal on, ikkala tarmoq bad. Birinchi tinglovchi tugab, ikkinchi tinglovchi ochildi. Qabul qilingan hajm 3 670 016 dan 4 571 972 baytgacha oshgan, lekin uzluksiz ulanish saqlanmagan.
3. Tasdiqlangan holat — qabul qiluvchi jarayon tugadi va panel holati bad bo'ldi. Uzilish qancha davom etgani, keyin o'zi qayta ulangani va aniq sabab o'lchanmadi. Tashqi ijtimoiy tarmoqlarga so'rov yuborilmadi.

## Taxminlar va tekshirilmagan tomonlar

- RTMP uzilishi tasvir turi o'zgarganda feed qayta ochilishi bilan bog'liq bo'lishi mumkin. Qabul qiluvchi xatosini alohida istisno qilish uchun yetarli ma'lumot yo'q.
- Nginx xulosasi combined jurnali meros bo'ladigan muhitga tegishli. Haqiqiy paneldagi global jurnal sozlamasi, fizik kamera va real tomoshabinlar tekshirilmadi.
- SIGKILL sinovlari fayl yozish va bazaga kiritish chegaralarida bajarildi. To'liq diskning barcha bosqichlari, real serverga trafik kelishi va apparat kodlagichi tekshirilmadi.

---

# Tasma 1.26.1 — tuzatishlarni qayta tekshirish

Asos [8e59cc7](https://github.com/okebrat/Tasma/commit/8e59cc7), codex/tests [0db64a7](https://github.com/okebrat/Tasma/commit/0db64a7). [Mustaqil CI](https://github.com/okebrat/Tasma/actions/runs/52877271665) va [asosiy CI](https://github.com/okebrat/Tasma/actions/runs/52877271647) avvalgi sinovlarni bajaradi. Birinchi mustaqil run 11/12. Qo'shimcha tekshiruvlar [cb400ba](https://github.com/okebrat/Tasma/commit/cb400ba) da, [ikkinchi mustaqil run](https://github.com/okebrat/Tasma/actions/runs/52877744607) 10/13. Ikkala commitda dastur kodi bir xil.

Asosiy CI yakuni — [birinchi run](https://github.com/okebrat/Tasma/actions/runs/52877271647) 10/10, [ikkinchi run](https://github.com/okebrat/Tasma/actions/runs/52877744542) 9/10.

## Alohida kuzatuv — Ubuntu 22.04 da film boshlanmadi

[Ikkinchi run logi](https://github.com/okebrat/Tasma/actions/runs/52877744542/job/163698650553), [tests/ads.py:205–217](https://github.com/okebrat/Tasma/blob/8e59cc7/tests/ads.py#L205-L217). Mavjud CI sinovi tashqi Yandex SDK ni yuklaydi. Playerda boshlash bosilgach 130 soniya ichida reklama tugashi, VAST ko'rsatkichi bir marta qayd etilishi va film 0,5 soniyadan o'tishi kutiladi. Logda reklama vaqti qayta-qayta nolga tushdi, film pauzada qoldi. Birinchi run va ikkinchi running 24.04, 26.04 variantlari o'tdi. Ta'siri yuqori bo'lishi mumkin, ammo sabab va takrorlanish chastotasi aniqlanmadi. Alohida tashqi sinov o'tkazilmadi.

## Yuqori — SIGTERM yoki xizmat tekshiruvi xatosidan keyin yangi yozuv yo'qoladi

Mahalliy sinovda uch marta va [GitHub Actions](https://github.com/okebrat/Tasma/actions/runs/52877744607/job/163698651253) da takrorlandi. [app/move.sh:173–180](https://github.com/okebrat/Tasma/blob/8e59cc7/app/move.sh#L173-L180) va [204–214](https://github.com/okebrat/Tasma/blob/8e59cc7/app/move.sh#L204-L214). Takrorlash uchun `python3 tests/handover261.py`.

1. Eski panelda 1 yozuvi bor. Ko'chirishda yangi panel ishga tushadi va holat switched bo'ladi. Xizmatni tekshirish vaqtida yangi SQLite bazasiga 42 yozuvini qo'shib, commit qilish.
2. Birinchi holatda finish jarayoniga SIGTERM yuborish. Ikkinchi holatda tasma test xato qaytaradi. Har safar qayta urinishdan oldin yangi bazada 1 va 42 borligi tekshirildi.
3. finish ni yana chaqirish. Kutilgan — ikkala yozuv saqlanadi yoki xavfsiz birlashtirish imkonigacha takrorlash to'xtaydi. Olingan — undo holatni copied ga qaytaradi. Takroriy finish eski bazani qayta olib, 42 yozuvini yo'qotadi. Faqat 1 qoladi.

Nazorat — oxirgi yo'naltirish buyrug'i xato qaytarganida switched saqlandi. Takrorlashdan keyin ikkala yozuv qoldi va eski xizmatlarni o'chirish bosqichi bajarildi. Haqiqiy SQLite va Bash ishlatildi. SSH, xizmatlar, fayl uzatish va yangi panel yozuvni qabul qilishi sinov muhitida taqlid qilindi. Real serverda bu vaqt oralig'ida so'rov kelish ehtimoli o'lchanmadi.

## O'rta — yangi P2P bazasi ba'zan qulflanadi

[meet252 logi](https://github.com/okebrat/Tasma/actions/runs/52877744607/job/163698651295). [app/p2p.py:108–115](https://github.com/okebrat/Tasma/blob/8e59cc7/app/p2p.py#L108-L115), 141. `python3 tests/meet252.py Meet.test_cold` ni bir necha marta ishga tushirish. Har sinovda o'nta yangi SQLite faylining har biriga 32 ta parallel so'rov beriladi.

Kutilgan — barcha so'rovlar javob oladi. Olingan — birinchi CI o'tdi, ikkinchisida i=8 guruhida bitta so'rov database is locked bilan tugadi. Mahalliy takrorda avvalgi beshta sinov o'tdi, oltinchisida ikki guruh yiqildi. Traceback book() ichidagi PRAGMA journal_mode=WAL ni ko'rsatdi. Tayyor bazadagi 96 parallel so'rov sinovi o'tdi. Bu alohida p2p.db fayliga tegishli.

## O'rta — qozoqcha panelda sozlamalar belgisi ekrandan chiqadi

[WebKit logi](https://github.com/okebrat/Tasma/actions/runs/52877744607/job/163698651309). app/static/panel.css:31–37,209 va app/templates/panel.html:12. `python3 tests/mobile255.py Panel.test_kazakh_settings`. WebKit 27.2, kk, 320 va 390 px.

Kutilgan — 32 px tugma ko'rinadi. Olingan — tugma markazi 332,08 va 400,56 px da. Ekranga 3,92 va 5,44 px qismi sig'di. Playwright tap bilan sozlamalarni ochdi, markazning ekran ichida bo'lishi talabi yiqildi. Tugma umuman ishlamaydi degan dalil yo'q. Boshqa besh til o'tdi. Mahalliy WebKit 26.5 da ikkala kenglikda ham 32 px to'liq ko'rindi.

## Taxminlar

P2P da bir nechta ishchi WAL rejimini bir paytda yoqayotgani ehtimol. Mobil farq shrift yoki brauzer muhitiga bog'liq bo'lishi mumkin. Sabablar ajratib isbotlanmadi, fizik iPhone ishlatilmadi.

## Oldingi topilmalar

- **Tuzatilgan, 1.26.1.** [move255](https://github.com/okebrat/Tasma/actions/runs/52877271665/job/163697072226) — SIGKILL dan keyingi qayta urinishda yangi yozuv saqlandi. start 8, copy 2, finish 26, restore 5 ta nuqtada tekshirildi. Yangilangan main testi hand_over bosqichini ham qamraydi.
- **Tuzatilgan, 1.26.1.** Eski xizmatlarni o'chirish bosqichi tugashidan oldin done yozilishi takrorlanmadi. Haqiqiy ikki serverni birga qayta yuklash sinalmadi.
- **Tuzatilgan, 1.26.1.** [disk255](https://github.com/okebrat/Tasma/actions/runs/52877271665/job/163697072327) — avariya nusxasidan WAL dagi 42 o'qildi. Alohida fayl tizimlari, joy yetishmasligi va rollback nazorati ham o'tdi.
- **Tuzatilgan, 1.26.1.** [rtc255](https://github.com/okebrat/Tasma/actions/runs/52877271665/job/163697072281) va [takroriy sinov](https://github.com/okebrat/Tasma/actions/runs/52877744607/job/163698650903) — alohida Linux tarmog'ida Chrome → Firefox va Chrome → WebKit. Har safar 65 792 bayt to'liq yetdi, gave = got = 65 792. Ilgari gave = 81 920 edi.

# Tasma 1.26.0 va 1.25.5 — PR #1, 2–5-bandlar

Asoslar [3210950](https://github.com/okebrat/Tasma/commit/3210950) va [e284734](https://github.com/okebrat/Tasma/commit/e284734). [1.25.5 mustaqil CI](https://github.com/okebrat/Tasma/actions/runs/52867100197) testi [f8fe583](https://github.com/okebrat/Tasma/commit/f8fe583). [1.25.5 asosiy CI](https://github.com/okebrat/Tasma/actions/runs/52867100187) 8/8. Mustaqil CI 9/12. Uchta job xatoni ko'rsatdi. Oldingi yettita qayta sinov o'tdi. 1.26.0 da disk, ko'chirish va kengaytirilgan mobil sinovlar mahalliy takrorlandi. Ilova kodiga o'zgartirish kiritilmadi.

## Tasdiqlangan holatlar

### Yuqori — move finish takrorlanganda yangi panel yozuvi yo'qoladi

[GitHub logi](https://github.com/okebrat/Tasma/actions/runs/52867100197/job/163662992212). `python3 tests/move255.py Move.test_copy_and_finish`, finish 16–22. [app/move.sh:189–202](https://github.com/okebrat/Tasma/blob/3210950/app/move.sh#L189-L202) (1.25.5 da 188–201).

1. Eski paneldagi 1 yozuvini yangi panelga ko'chirish. Xizmatlar ishga tushganidan so'ng, STATE=done yozilishidan oldin finish jarayoniga SIGKILL berish.
2. Yangi panelning SQLite bazasiga 42 yozuvini kiritib, commit qilish. Holat copied bo'lib turganda finish ni takrorlash.
3. Kutilgan — ikkala yozuv saqlanadi yoki takrorlash xavfsiz to'xtaydi. Olingan — yetti nuqtada ham faqat 1 qoldi. Qayta urinish eski bazani boshqatdan olib, yangi bazaning ustiga qo'yadi.

### Yuqori — WAL dagi tasdiqlangan yozuv avariya nusxasiga kirmaydi

[GitHub logi](https://github.com/okebrat/Tasma/actions/runs/52867100197/job/163662992358). `python3 tests/disk255.py Disk.test_committed_wal`. [deploy/tasma:315–318](https://github.com/okebrat/Tasma/blob/3210950/deploy/tasma#L315-L318) (1.25.5 da 311–314). WAL rejimida 42 yozuvini commit qilib, checkpoint bo'lmasidan yozuvchi jarayonni tugatish. Oddiy read-only ulanish 42 ni o'qiydi, asosiy fayl yolg'iz o'qilganda jadval bo'sh. Xizmat tekshiruvini muvaffaqiyatsiz qilib, zaxiradan tiklashni chaqirish.

Kutilgan — tiklashdan oldingi ma'lumotni avariya nusxasidan olish mumkin. Olingan — tasma-buzilgan.db ichida jadval bo'sh. Faqat asosiy fayl nusxalanadi, keyin WAL o'chiriladi. Bu topilma aynan avariya nusxasiga tegishli. Eski kunlik zaxirada yangi yozuv bo'lishi talab qilinmadi.

### Past — P2P yuborilgan baytlarni ortiqcha sanaydi

[WebRTC logi](https://github.com/okebrat/Tasma/actions/runs/52867100197/job/163662992424). `bash tests/rtc255.sh` — GitHub Ubuntu runnerida, Chrome, Firefox, WebKit va Playwright o'rnatilgan .venv. [app/static/p2p.js:157](https://github.com/okebrat/Tasma/blob/e284734/app/static/p2p.js#L157) va 205. Bu fayl 3210950 da ham bir xil.

Alohida Linux tarmog'ida mahalliy STUN, haqiqiy RTCPeerConnection va DataChannel, TasmaPeers va meet() ishladi. Signal xabarlari brauzerdan bevosita testdagi meet() ga yetkazildi. Chrome → Firefox 19,77 s va Chrome → WebKit 16,60 s da ulandi. 65 792 baytlik sun'iy bo'lakning har bir bayti va nazorat yig'indisi to'g'ri yetdi. Kutilgan — ikkala tomonda ham 65 792 bayt. Olingan — got=65 792, gave=81 920. Oxirgi 256 bayt 16 384 deb sanaladi. Farq +16 128. Bu klientdagi state().gave hisoblagichi. Panel statistikasi ham noto'g'ri degan xulosa uchun dalil yo'q. Haqiqiy internetdagi NAT, video dekodlash yoki ko'p tomoshabin qamralmagan.

## Tasdiqlangan ketma-ketlik va taxminiy oqibat

**Yuqori xavf — eski xizmatlar avtomatik ishga tushishi o'chirilmasidan oldin ko'chirish tugagan deb belgilanadi.** `python3 tests/move255.py Move.test_copy_and_finish`, finish 23. app/move.sh:201–202 (1.25.5 da 200–201). STATE=done dan so'ng, relay va systemctl disable dan oldin SIGKILL. Kutilgan — eski serverni qayta yoqish xavfsiz yoki qolgan qadamlar qayta bajarilishi mumkin. Olingan — done yozilgan, eski xizmatlarni o'chirish buyrug'i bajarilmagan, finish boshidagi tekshiruv done holatini rad etadi. **Taxmin** — eski server qayta yuklansa, ikkala panel ishga tushishi mumkin. Haqiqiy serverlar qayta yuklanmadi.

## Nazoratlar va chegaralar

- `python3 tests/disk255.py Disk.test_full` — ma'lumot va zaxira alohida fayl tizimlarida (ishchi disk va /dev/shm). /dev/full orqali maqsadli nusxalashga navbat bilan ENOSPC berildi. Uzilish belgisi va eski fayl saqlandi. Qayta tiklash, integrity_check, yangi yozuvdan keyin rollback o'tdi. Fizik disk to'ldirilmadi.
- `python3 tests/move255.py` — start 8, copy 2, finish 23, mahalliy arxivdan restore 5 ta uzilish nuqtasi. Start, copy va restore nazoratlari o'tdi. Ikki vaqtinchalik katalog, haqiqiy Bash funksiyalari, SQLite, vault.py va SIGKILL. SSH, rsync, nginx, xizmatlar va tarmoq taqlid qilindi. Masofaviy kalit ulash, sertifikatlar va har bir ichki tizim chaqiruvi qamralmagan.
- [Mobil WebKit](https://github.com/okebrat/Tasma/actions/runs/52867100197/job/163662992211) — `python3 tests/mobile255.py` (Flask, Playwright va WebKit). 320×820 va 390×820, uz/en/ru/uk/be/kk. 1.25.5 da 6 bo'lim va 8 dialog, 1.26.0 da 7 bo'lim va 13 dialog, har bir til va kenglikda. Joriy tekshiruvga Efir va kanal oynalari, xato videolar, video almashtirish, fayl tanlash, server qo'shish va tafsilotlari, ko'chirish va reklama ketma-ketligi oynasi kiradi. Sahifa kengligi, tugma va havolalarning bosiladigan nuqtalari hamda matn maydonlarining kamida 16 px bo'lishi tekshirildi. Mahalliy tekshiruvda nuqson kuzatilmadi. Panelga kirgan sinov foydalanuvchisi, mahalliy Flask va sun'iy holatlar. Tashqi iframe, haqiqiy reklama, tizim fayl tanlagichi, fizik iPhone va barcha mumkin bo'lgan ma'lumot birikmalari tekshirilmadi.

# Tasma 1.25.5 — qayta tekshiruv

[Asos e284734](https://github.com/okebrat/Tasma/commit/e284734) · [PR #1 topshirig'i](https://github.com/okebrat/Tasma/pull/1#issuecomment-8235457420) · Mahalliy qayta sinovda yangi topilma yo'q.

- Baza ikkinchi marta tiklanib, yangi yozuv yo'qolishi — **tuzatilgan, 1.25.5**. restart234 ikkala uzilish nuqtasida o'tdi.
- 503 dan keyin sahifa tanasi almashtirilganda tavsif kelmasligi — **tuzatilgan, 1.25.5**. body234 Chromium, Firefox va WebKit da o'tdi.
- Chiqib ketgan tomoshabinning taklifi yetkazilishi — **tuzatilgan, 1.25.5**. calls254 6/6, bye ning ikkala holati ham o'tdi.

Nazoratlar — meet252 7/7, wait252 5/5, rollback254 va tech254 o'tdi. rollback254 eski 1.25.1 va joriy 1.25.5 modulini bitta vaqtinchalik bazada sinadi. Ochiq player uchun RTC va vaqt taqlid qilindi. tech254 uch brauzerda tekshirildi. Sinovlar o'zgartirilmadi. Bu bo'lim PR #1 dagi birinchi bandni qamraydi.

# Tasma 1.25.4 — mustaqil tekshiruv

Asos [78e46f6](https://github.com/okebrat/Tasma/commit/78e46f6), codex/tests [fe1a093](https://github.com/okebrat/Tasma/commit/fe1a093). [Qo'shimcha CI](https://github.com/okebrat/Tasma/actions/runs/52837298440). Dastur kodi o'zgartirilmadi.

## Yangi tasdiqlangan muammo — o'rta daraja

**Chiqib ketgan tomoshabinning chaqiruvi yetkaziladi.** Ikkita takrorlash usuli, bitta topilma. [GitHub logi](https://github.com/okebrat/Tasma/actions/runs/52837298440/job/163561769498). Joylar — [app/p2p.py:148–172](https://github.com/okebrat/Tasma/blob/78e46f6/app/p2p.py#L148-L172), app/static/p2p.js:107,200. Sinov — tests/calls254.py:44–55.

1. `python3 tests/calls254.py Calls.test_source_bye_after_offer`. A 1000-soniyada bitta joy beradi. B 1001 da uni oladi, 1002 da taklif yuboradi, 1003 da bye bilan chiqadi. A 1010 da bo'sh joyini qayta bildiradi. C 1011 da joy so'raydi.
2. `python3 tests/calls254.py Calls.test_source_bye_with_queued_offer`. B taklifni bye bilan bitta hisobotda yuboradi. Player yopilganda report navbatdagi xatlarni ham oladi.

Kutilgan — B ketgach A ga uning taklifi kelmaydi va yangi hisobotdan keyin C joy oladi. Olingan — calls bo'sh, mail da B dan bitta taklif. A ga eski taklif yetkaziladi va bo'sh joy ayiriladi. Birinchi sinovda C hech kimni olmadi. Mahalliy qo'shimcha o'lchovda ikkinchi usulda ham C joy olmadi. B xat yubormay chiqsa A ning yangi hisobotidan so'ng C joy oldi.

Sabab — bye faqat qabul qiluvchiga kelgan xatlarni o'chiradi. Chiqayotgan odam yuborgan taklif qoladi, hatto bye bilan birga yangi taklif ham yoziladi. **Taxmin** — bu javobsiz chaqiruvlarni ko'paytirishi mumkin. Jonli trafikdagi ulushi va aniq kutish muddati o'lchanmagan.

## Nazoratlar

- `python3 tests/calls254.py` — 4/6. Qabul qiluvchi chiqishi, jo'natuvchi taklifdan oldin chiqishi, 720p dan 360p ga o'tib HOLD chegarasida joy qaytishi va bir vaqt belgisi bilan o'zaro chaqiruv o'tdi. Ikki chaqiruvdan keyin har tomonda 7 joy, calls bo'sh. Bular meet() sinovlari, WebRTC ulanishi emas.
- [meet252](https://github.com/okebrat/Tasma/actions/runs/52837298440/job/163561769119) — 7/7. Avval test_warm bir xil vaqtni qayta ishlatib yiqildi. Endi beshta davr 20 s farq bilan, har safar 96 parallel so'rovdan aynan 8 tasi joy oladi. Kechikkan xatlar testi o'zgarmadi. [wait252](https://github.com/okebrat/Tasma/actions/runs/52837298440/job/163561769012) — 5/5. Mahalliy Meet va Crowd 16/16, p2p24.js o'tdi.
- [Versiyalar almashishi](https://github.com/okebrat/Tasma/actions/runs/52837298440/job/163561769290) — `python3 tests/rollback254.py`. Python va Node, git tarixida e5c369b kerak. 1.25.4 → 1.25.1 → 1.25.4. Ikkala versiyadagi p2p.js alohida sinovlarda ochiq turdi. Taklif yangi panelda boshlanib, eski panel wait bermasdan javob qaytardi. Bitta SQLite faylida integrity_check muvaffaqiyatli, statistika 123, ulanish 1, calls va mail bo'sh. Har bosqichda tegishli versiyaning meet() kodi ishladi. Soat va RTC taqlid qilindi. To'liq server o'rnatilishi, haqiqiy media va GPU sinalmadi.
- [Tech](https://github.com/okebrat/Tasma/actions/runs/52837298440/job/163561769188) — `CHROME=$(command -v google-chrome) python3 tests/tech254.py`. Playwright, Flask, Chrome, Firefox va WebKit. Har birida bitta va ikkita sifat bilan, tech o'chiq va yoqilgan, jami 12 holat. Har safar yangi tomoshabin sahifasi ochildi. O'chiqda i tugmasi oynani ochmadi, menyuda band yo'q. Yoqilganda ikkala yo'l ishladi, Escape yopdi. Media taqlid qilingan. Bu interfeys sozlamasi, brauzerning o'z diagnostikasiga taqiq emas. Admin uchun istisno app/app.py:1514 da belgilangan.

## Avvalgi topilmalar ham 1.25.4 da takrorlandi

Qo'shimcha CI 5/8. Yuqoridagi calls254 dan tashqari quyidagi ikkita job yiqildi. Batafsil qadamlar pastdagi 1.23.4 hisobotida.

- **Yuqori.** [restart234](https://github.com/okebrat/Tasma/actions/runs/52837298440/job/163561769191) — `python3 tests/restart234.py`. Tiklashni qayta uzib, xizmat tekshiruvi yana xato bersa, ikkala nuqtada ham 1 tiklash va 42 o'rniga 2 tiklash va yo'qolgan yozuv. deploy/tasma:300–309,317–324.
- **O'rta.** [body234](https://github.com/okebrat/Tasma/actions/runs/52837298440/job/163561769284) — `CHROME=$(command -v google-chrome) python3 tests/body234.py`. 503 dan so'ng body almashib, o'sha video qaytsa, uch brauzerda ham 2 so'rov va 1 tavsif o'rniga 1 so'rov va 0 tavsif. app/templates/page.js:32–38,45–50,64–65.

[Asosiy CI](https://github.com/okebrat/Tasma/actions/runs/52837298428) 8/8 o'tdi. [Panel va ikki node](https://github.com/okebrat/Tasma/actions/runs/52837298428/job/163561771169) sinovida birinchi tomoshabin 8,6 s da topdi va 17,4 s da ulandi, ikkinchisi 7,3 s da topdi va 17,3 s da ulandi. Oynadagi hisoblagichlar mos. 60 s talabi saqlandi. Bu run qo'shimcha sinovlardan alohida.

# Tasma 1.25.2 — GitHub Actions natijalari

Asos `594a914`, sinov branchi `codex/tests`, tekshirilgan commit `110ad96`. [Mustaqil sinovlar](https://github.com/okebrat/Tasma/actions/runs/52830830889) Ubuntu 24.04 da yakunlandi. Eski regressiya sinovi o'tdi. To'rtta yangi job ham mahalliy kuzatuvlarni takrorladi. Testlar yumshatilmadi.

## Tasdiqlangan holatlar

- **Yuqori — ikkinchi uzilishdan keyin yozuv yo'qoladi.** [restart234 logi](https://github.com/okebrat/Tasma/actions/runs/52830830889/job/163539844227). `python3 tests/restart234.py -v`. Tiklashda xizmat qayta ishga tushganda yoki belgi o'chishidan oldin SIGKILL, so'ng yangi yozuv va yana muvaffaqiyatsiz xizmat tekshiruvi. Kutilgan — bir marta tiklash va 42 qiymati saqlanishi. Ikkala nuqtada ham ikki marta tiklandi, yozuv yo'q. Sog'lom xizmat bilan ikkala nazorat o'tdi. `deploy/tasma:300–309,317–324`.
- **O'rta — 8 joyga 16 taklif.** [meet252 logi](https://github.com/okebrat/Tasma/actions/runs/52830830889/job/163539844234). `python3 tests/meet252.py -v`. 6/7 o'tdi. Yangi hisobot chegarasida kechikkan takliflar bilan 8 o'rniga 16 xat. Bu faol ulanishlar soni emas. Alohida 96 parallel so'rovli beshta guruhda har safar 8 ta joy berildi. `app/p2p.py:148–150,159–162,175–178`.
- **O'rta — 503 dan so'ng tavsif tiklanmaydi.** [body234 logi](https://github.com/okebrat/Tasma/actions/runs/52830830889/job/163539844220). Playwright, Flask, Chrome, Firefox va WebKit bilan `CHROME=$(command -v google-chrome) python3 tests/body234.py -v`. Birinchi metadata so'roviga mahalliy 503, boshqa body, so'ng avvalgi videoga qaytish. Uchala brauzerda ham kutilgan 2 so'rov va 1 tavsif o'rniga 1 so'rov va 0 tavsif. `app/templates/page.js:32–38,45–50,64–65`.

## Faqat sun'iy javoblarda tasdiqlangan

[wait252 logi](https://github.com/okebrat/Tasma/actions/runs/52830830889/job/163539844141) — `node --test tests/wait252.js`, 3/5 o'tdi. Ikkala holat past darajada. `app/static/p2p.js:56,126–128`.

- `wait=86400` bilan 73 soniyada 0 o'rniga 1 ta javobsiz ulanish band.
- `wait` yo'q, javob 40 soniyada tayyor. 1 o'rniga 0 ta ulanish.

Panelning bunday javob yuborishi tasdiqlanmagan. Haqiqiy tarmoqdagi ta'sir o'lchanmadi. Batafsil takrorlash qadamlari quyidagi hisobotlarda.

## Asosiy CI — ikki ishga tushirishni solishtirish

[481b43a — 7/8](https://github.com/okebrat/Tasma/actions/runs/52830339653) va [110ad96 — 8/8](https://github.com/okebrat/Tasma/actions/runs/52830830913). Faqat alohida regressiya workflow'i o'zgargan. Asosiy CI yuqoridagi to'rtta yangi jobni o'z ichiga olmaydi.

**Tasdiqlangan tafovut, past daraja.** [Birinchi node logi](https://github.com/okebrat/Tasma/actions/runs/52830339653/job/163538166915). Takrorlash uchun Tests workflow'idagi “Panel va ikkita node” jobida P2P bosqichini kuzating. Ikkala tomoshabin 60 soniyadan oldin ulanishi va oxirgi yozuvda links=1, “ulangan: 1” bo'lishi kerak. Ikkalasi 9,8 soniyada ulandi. Ikkinchi oynani bevosita tekshirish o'tdi, lekin oxirgi qaydda links=1 va “ulangan: 0” bo'lgani uchun tests/nodes.py:218 yiqildi. [Keyingi node logida](https://github.com/okebrat/Tasma/actions/runs/52830830913/job/163539843339) 17,9 va 17,8 soniya, ikkala ko'rsatkich mos. 60 soniyalik talab o'zgarmadi.

**Taxmin.** tests/nodes.py:132–134 har 200 ms da namuna oladi. app/static/player.js:696 oynani har soniyada yangilaydi. tests/nodes.py:212–218 oynani bevosita o'qigach, yangi namuna yozilishidan oldin eski qaydni olishi mumkin. Sababni ajratish uchun tekshiruv paytida jonli qiymat va so'nggi namuna vaqtini birga yozib ko'rish kerak. P2P ulanishining uzilishi tasdiqlanmadi.

# Tasma 1.25.2 — P2P mustaqil sinovi

Asos 594a914, mahalliy codex/tests, testlar ecb8437. GitHub Actions 52823266124 da 8/8 job o'tgan. Quyidagi yangi sinovlar mahalliy bajarildi. Yangi 12 sinovdan 9 tasi o'tdi, 3 tasi yiqildi.

## Tasdiqlangan holat — o'rta daraja

1. Hisobot almashganda 8 joyga 16 chaqiruv yetib keladi. Uch marta takrorlandi.
   app/p2p.py:148–150, 159–162, 175–178 va app/static/p2p.js:91,106.
   python3 tests/meet252.py Meet.test_delayed_offers_cross_report
   t=1000 da tarqatuvchi 8 joy bildiradi. 1009.9 da 8 kishi uni oladi. Taklif xatlari kelishidan oldin 1010 da tarqatuvchi yana 8 bo'sh joy bildiradi. 1010.1 da yana 8 kishiga shu tarqatuvchi beriladi. 1010.3 da hamma taklifini jo'natadi.
   Kutilgan — bir vaqtda javob kutayotgan takliflar 8 tadan oshmaydi. Olingan — 1020 da bitta javobda 16 ta taklif. Yangi free oldingi bandlarni bosib ketadi, faqat kelib ulgurgan xatlar hisoblanadi. Bu 16 ta faol WebRTC ulanishi degani emas. Klient chegarasi 8. Tekshirish uchun avvalgi bandni xat kelguncha qisqa muddat saqlash va shu xat kelganda ikki marta ayirmaslikni ko'rib chiqing.

## Sun'iy javob bilan tasdiqlandi — past daraja

Ikkalasi uchun node --test tests/wait252.js. app/static/p2p.js:56,126–128. app/p2p.py:167,178–180 odatda wait ni 2–52 soniya oralig'ida beradi. Panelning o'zi quyidagi javoblarni yuborgani kuzatilmadi. Kutilmalar klientning nosoz javobga chidamliligi uchun tanlandi.

2. next=50, wait=86400, javob yo'q. Kutilgan — chaqiruv 52+20 soniyada bo'shaydi. Olingan — chaqiruvdan 73 soniya o'tganda ham known=1, ulanish yopilmagan. Nazoratda wait=52 bilan known=0.
3. next=50, wait yo'q. Javob chaqiruvdan 40 soniya keyin tayyor. Kutilgan — kamida navbatdagi so'rovgacha kutib, javobni qabul qilish. Olingan — 4 soniyada bir so'rov, 30 soniyada ulanish yopiladi, 60-soniyada links=0. Nazoratda wait=42 bilan links=1. Javob butunlay yo'q bo'lsa joy bo'shaydi.

## Muammo kuzatilmagan sinovlar va chegaralar

- python3 tests/meet252.py uch marta. Har safar 6/7. Tayyor SQLite bazasida 15 guruhning har birida 96 parallel so'rovdan 8 tasi joy oldi (0.236–0.899 s). Yangi bazada 30 guruh x 32 so'rovda SQLite xatosi yo'q. Yozish qulfi 0.4 s ushlab turilgach 32 so'rov yakunlandi va 8 joy berildi.
- Chaqiruvchi xat yubormay ketsa joy tarqatuvchining keyingi hisobotida qaytdi. 10 va 50 soniyalik davrlar sinaldi. Xat kelgan bo'lsa shu hisobotda joy band, keyingi hisobotda tarqatuvchi bo'sh deb bildirganda qaytdi. Bu qat'iy taymer emas.
- python3 tests/p2p.py Meet Crowd — 12/12. node tests/p2p24.js o'tdi. Yangi JS sinovlari shu fayldagi virtual vaqt va RTC modelidan foydalanadi.
- Taxmin — ortiqcha chaqiruvlar javobsiz qolish ulushini ko'paytirishi mumkin. Jonli trafikdagi chastotasi o'lchanmadi. Haqiqiy server, ko'p brauzer va videokarta ishlatilmadi.

# Tasma 1.23.4 — ikkinchi uzilish va body almashishi

2026-12-30 · main 314d61360d215ddfebccefcee5f8568c1de13d1d · mahalliy codex/tests 82a5a97 → 1971084 (merge) → 8d820bc (sinovlar)

Avvalgi GitHub Actions 8/8 muvaffaqiyatli. Quyidagi yangi sinovlar mahalliy bajarildi, bu yugurishga kirmaydi.
https://github.com/okebrat/Tasma/actions/runs/52785981756

## 1. Yuqori — ikkinchi uzilishdan keyin yangi SQLite yozuvi yo‘qolishi takrorlandi

Joy — deploy/tasma:300–309, 317–324. Sinov — tests/restart234.py, Restart.test_database_retry.
https://github.com/okebrat/Tasma/blob/314d61360d215ddfebccefcee5f8568c1de13d1d/deploy/tasma#L300-L324

Takrorlash uchun repo ildizida: python3 tests/restart234.py -v

1. tests/uzilish.py yaratadigan vaqtinchalik muhitda dastur almashgach yangilash jarayonini to‘xtatish. Sinov bazasini buzilgan holatga keltirish va xizmat sinovini muvaffaqiyatsiz qilish. Shunda tiklash bazani zaxiradan oladi.
2. Faqat sinov jarayoniga ikkinchi SIGKILL yuborish. Ikki alohida nuqta tekshirildi. Birinchisi bazani qaytargach xizmatni qayta ishga tushirishda. Ikkinchisi xizmat tekshiruvi o‘tgach, unfinished belgisini o‘chirishdan darhol oldin.
3. SQLite integrity_check natijasi ok ekanini tekshirish. Yangi yozuvni taqlid qilish uchun domains jadvaliga new.test, created=42 qatorini qo‘shib commit qilish. recover ni yana ishga tushirish.

Kutilgani — baza bir martadan ko‘p almashtirilmaydi. Yangi qator qoladi.
Olingani — ikkinchi urinishda xizmat tekshiruvi muvaffaqiyatli bo‘lsa ikkala nuqtada ham 1 nusxalash va qator mavjud. Xizmat tekshiruvi yana yiqilsa ikkala nuqtada ham 2 nusxalash va qator yo‘q. Natija 4 holatdan 2 tasi muvaffaqiyatli.

Sabab — tasma-buzilgan.db mavjudligi eski bazani alohida saqlashni takrorlamaslikka xizmat qiladi. 307-qatordagi install yana bajariladi. Avvalgi testda birinchi recover oxirigacha tugaydi va belgi o‘chadi. Bu yerda belgi saqlanib qoladi.

Chegara — bazadagi o‘zgarish ataylab ikki urinish orasida yozildi. Amaldagi xizmat aynan shu vaqtda yozishga ulgurishi tekshirilmadi. Haqiqiy server yoki elektr ta’minoti o‘chirilmagan. Tizim xizmatlari taqlid qilindi. Vaqtinchalik bazani ko‘chirishda faqat tizim foydalanuvchisi va guruhini o‘rnatish parametrlari olib tashlandi.

## 2. O‘rta — vaqtinchalik 503 dan keyin o‘sha videoning tavsifi yangi body da ham yo‘q

Joy — app/templates/page.js:32–38, 45, 64–65. Sinov — tests/body234.py, Body.test_swap.
https://github.com/okebrat/Tasma/blob/314d61360d215ddfebccefcee5f8568c1de13d1d/app/templates/page.js#L31-L66

Takrorlash uchun repo ildizida: python3 tests/body234.py -v

1. Sahifani to‘liq qayta yuklamay history.pushState va document.body.replaceWith orqali boshqa videoga o‘tish. Shu ID uchun birinchi metadata so‘roviga mahalliy 503 berish. Keyingi so‘rovga 200 javobi tayyor.
2. Playersiz body ga, so‘ng yana shu ID bo‘lgan yangi body ga o‘tish. Oxirgi almashuvdan keyin jami 2,25 s kutish.

Kutilgani — yangi body da yana bir urinish va bitta embedUrl. Olingani — jami 1 so‘rov, 0 tavsif. Chrome for Testing Headless Shell 159.0.8154.112, Firefox 153 va WebKit 26.5 da bir xil. done[id] birinchi so‘rovdan oldin yaratiladi, 503 da box qo‘yilmaydi. Keyingi look faqat put chaqiradi, u box yo‘qligi sabab qaytadi.

Oddiy almashuv muvaffaqiyatli. Har uch brauzerda bir ID ni yangi body ga ko‘chirish, sahifa manzilini yangilash, sayt egasining belgisini saqlash, playersiz body, boshqa serialga o‘tish va eski javob kech kelishi tekshirildi. Videoning ijrosida nosozlik yoki qidiruv reytingi pasayishi tasdiqlanmadi.

## Nazorat sinovlari

- tests/uzilish.py dan CutOff.test_recovery_is_cut_off_too, test_no_update_over_a_half_state, test_backup_is_gone va test_base_is_not_replaced_twice — 4/4 o‘tdi.
- python3 tests/web23.py Web.test_changes -v — uchala brauzerda o‘tdi.
- python3 tests/seo23.py -v — 6/6 o‘tdi. 50 001 video 26 xaritada. Uzun tavsif sinovidagi eng katta XML 29 115 062 bayt.

Linux, Python 3.12, Flask, Bash, util-linux va Playwright ishlatildi. CHROME o‘zgaruvchisi Chrome Headless Shell fayliga yo‘naltirildi. Tarmoq so‘rovlari brauzerda mahalliy javob bilan almashtirildi yoki bekor qilindi. DNS, reklama yoki jonli sayt xizmatlari ishlatilmadi. Yangi sinovlar 1.23.4 da xato bilan tugashi kutiladi.

---

# Tasma 1.23.1 · Mustaqil sinov

> **Holati:** shu hisobotdagi to‘rtta topilma ham 1.23.2 da tuzatilgan. 1.23.2 bo‘yicha keyingi hisobotdagi uchta topilma 1.23.4 da tuzatilgan, tafsiloti [CHANGELOG](../CHANGELOG.uz.md)’da.

2026-12-30 · Linux x86-64 · Python 3.12 · mahalliy `codex/tests`

Tekshirilgan [main 3303f49](https://github.com/okebrat/Tasma/commit/3303f495580c74de0d4424561695bc1d00017d90). Tozalangan `82a5a97` ustiga `main` qo‘shildi (`3d60aab`). Testlar `55e746b`. Yangi testlar o‘tmagan holatlarda xato bilan tugaydi. Bir muammoning bir necha muhitdagi takrorlari alohida muammo sifatida sanalmadi.

**Eng jiddiy natija** — papkalar almashayotgan paytda yangilovchi jarayon ham o‘chsa, faol dastur yo‘li bo‘sh qoldi. Oddiy xato qaytganida tiklash ishladi. Bundan tashqari sitemap sig‘imi, kech qo‘shilgan iframe va tor oynadagi matn bo‘yicha uchta holat takrorlandi.

## Qayta ishlatish

To‘liq Git kloni, Bash, tar, util-linux, Flask, Playwright hamda uch brauzer kerak. Eski manbalar Git obyektlaridan o‘qiladi. CHROME o‘zgaruvchisini Chrome yoki Chrome for Testing Headless Shell bajariluvchi fayliga yo‘naltiring. Quyidagi buyruqlarni repo ildizidan alohida ishlating.

```bash
python3 tests/upgrade23.py -v
python3 tests/seo23.py -v
python3 tests/web23.py -v
python3 tests/search.py -v
python3 tests/lang.py
```

Bu GitHub Actions hisoboti emas. HTTP javoblarini Flask test klienti va Playwright marshrutlari beradi. DNS, joylashuv, media hamda reklama SDK sinov ma’lumotlari bilan almashtirildi. Brauzer so‘rovlari mahalliy javob oladi yoki bekor qilinadi. Haqiqiy sayt, reklama tarmog‘i va qidiruv robotiga murojaat qilinmadi.

## Sinovda tasdiqlangan holatlar

### 1. Yuqori · Yangilovchi jarayon ikki ko‘chirish orasida o‘chsa, faol papka yo‘q

- **Joy:** `install.sh:153–154`, `deploy/tasma:296–315`, `deploy/tasma-update.service:4–6`. Sinov — `tests/upgrade23.py:113–162`, `mode=kill`.
- **Takrorlash.** 1.21.4 yoki 1.22.6 ning vaqtinchalik nusxasida zaxira oling. Sinov birinchi ko‘chirishdan so‘ng, ikkinchisidan oldin faqat sinov uchun ochilgan yangilovchi jarayonni SIGKILL bilan to‘xtatadi. O‘rnatuvchi ham shu yerda tugaydi. Ishlayotgan serverda takrorlamang.
- **Kutilgani.** Uzilishdan so‘ng faol yo‘lda eski yoki yangi ishlaydigan versiya mavjud.
- **Olingani.** Ikkala versiyada ham jarayon kodi −9. Zaxira bazasi mavjud, faol `app/VERSION` yo‘q. Eski papka ko‘chirilgan, yangisi hali o‘tmagan. Yangilovchi o‘zi tugagani uchun odatdagi qaytarish qadamiga yetib bormaydi.
- **Chegara.** Vaqtinchalik kataloglarda oldingi versiyalarning haqiqiy make_backup, run_update, restore_backup funksiyalari va 1.23.1 dagi ikki ko‘chirish buyrug‘i ishlatildi. Tizim yo‘llari almashtirildi, nginx, systemd, servis tekshiruvi va o‘rnatishning boshqa qadamlari taqlid qilindi. To‘liq Ubuntu qayta yuklanishi, diskdagi ma’lumot yo‘qolishi yoki xizmat qancha vaqt ishlamasligi isbotlanmadi.

### 2. O‘rta · 50 001-videoga sitemap’da joy qolmadi

- **Joy:** `app/seo.py:190–196`, `app/app.py:1849–1858`. Sinov — `tests/seo23.py:186–210`, `Checks.test_large`.
- **Takrorlash.** Bir ruxsatli domen uchun 50 001 ta tayyor video va har biriga alohida sahifa yarating. XML ni o‘qib noyob player manzillarini sanang.
- **Kutilgani.** Har bir xarita 50 000 URL chegarasida qoladi, barcha videolar xaritalar to‘plami orqali topiladi.
- **Olingani.** HTTP 200, XML to‘g‘ri. 22 366 842 bayt, 50 000 ta noyob video, qolgan bittasiga indeks yoki navbatdagi xarita yo‘q. Hosil qilish va XML ni o‘qish bir yugurishda 4,16 s. LIMIT saralashsiz ishlaydi, aynan qaysi video tushib qolishi kafolatlanmagan.

### 3. O‘rta · Kech paydo bo‘lgan iframe tavsifsiz qoladi

- **Joy:** `app/templates/page.js:34–43`. Sinov — `tests/web23.py:59–116`, `Web.test_frames`.
- **Takrorlash.** Sahifaga skript va bir nechta player qo‘ying. Yuklanishdan keyin avval darhol, keyin taxminan 5,8 soniyadan so‘ng boshqa ID bilan iframe qo‘shing. Yana 5 soniya kuzating.
- **Kutilgani.** Har ikki yangi player uchun bir martadan JSON olinadi va sahifaga video tavsifi qo‘shiladi.
- **Olingani.** Chrome, Firefox va WebKit’da birinchisi topildi. Ikkinchisi uchun JSON so‘rovi bo‘lmadi. Skript load dan keyin 0, 1 va 4 soniyada qayta qaraydi. Natija videoning ijrosiga emas, qidiruv tavsifiga tegishli.

### 4. Past · 320 px da ruscha va belaruscha ko‘rinish sozlamalari chetdan chiqadi

- **Joy:** `app/static/panel.js:1863,1873`, `app/static/panel.css:86,203`. Sinov — `tests/web23.py:191–258`, `Web.test_mobile` va `Web.test_panel`.
- **Takrorlash.** Tilni ru yoki be qiling. 320 × 820 oynada sozlamalardagi film yoki serial nomini ko‘rsatish ro‘yxatini ochmasdan uning o‘ng chetini o‘lchang.
- **Kutilgani.** Tanlash maydoni ko‘rinadigan sohaga sig‘adi, yonlama surish talab etilmaydi.
- **Olingani.** Chrome’dagi telefon rejimida #l-title o‘ng chegarasi ru uchun 341,375 px, be uchun 327,156 px. 320 px dan yuqoriga yaxlitlab 22 va 8 px chiqdi. Tor kompyuter oynasida yonlama siljish 36 va 22 px. 390 va 1366 px da qaytarilmadi. Bu natija sinovdagi tizim shriftiga tegishli.

## Tekshirilgan va muammo qaytarilmagan bandlar

1. **Yangilash.** `16e296f` va `ea72552` dagi common.init bilan alohida bazalar yaratildi. 1.23.1 da ikki marta ochildi. Video qatori, fayl baytlari, domen, link_hours, keep_source, til, stats_total, stats_video va stats_past solishtirildi. SQLite integrity_check muvaffaqiyatli. Yangi about bo‘sh, asked=0. 1.21.4 uchun ikkala til uz, 1.22.6 uchun kk/ru saqlandi. O‘rnatuvchi 1 qaytarganda ikkala eski versiya va nazorat ma’lumotlari qaytdi.
2. **Qidiruv o‘chiq.** Har eski versiya va yangi versiyada video, poster, yo‘q serial × o‘z, begona, bo‘sh Referer bo‘yicha HTTP holati, CSP, noindex va VideoObject ko‘rsatkichlari solishtirildi. Alohida o‘chiq → yoqilgan → o‘chiq sinovida film va serial, ikki hudud, oddiy tomoshabin hamda uch robot nomi tekshirildi. O‘chiq holatda DNS chaqirilmadi, pages yozuvlari o‘zgarmadi, skript bo‘sh, XML va JSON 404, poster 302. Bu tekshirilgan xulqni qamraydi, barcha javob baytlari tengligini emas.
3. **Robot va DNS.** Googlebot, YandexBot, Bingbot uchun IPv4 va IPv6, mahalliy teskari va to‘g‘ri DNS mosligi tekshirildi. Nomi yoki manzili mos kelmagan 12 holatda geoblok 451 bo‘lib qoldi. Mos 6 holat robot deb tanildi. Sakkiz oqimda bir DNS javobi ushlab turilganda yana 32 ta so‘rov 451 qaytardi, qo‘shimcha DNS ishlamadi. Birinchi so‘rov TimeoutError dan keyin 451, qulf bo‘shadi. Besh juft panel va /api/state javobi oddiy holatda 26 ms, faqat DNS kutishida 20 ms, qo‘shimcha 32 so‘rov bilan 216 ms. Panel to‘xtamadi, yuk ostida vaqt oshdi. Bu bir jarayonli Flask o‘lchovi.
4. **XML.** Bitta sahifadagi film va serial, ampersand, qo‘shtirnoq, burchak qavslar, Unicode va yaroqsiz boshqaruv belgisi ElementTree orqali tekshirildi. Allow UZ/KZ va deny US/DE to‘g‘ri. Qismsiz serial, keyin API orqali o‘chirilgan video xaritadan chiqdi.
5. **page.js.** Chrome for Testing Headless Shell 159.0.8154.112, Firefox 153.0 va WebKit 26.5. Begona host, o‘xshash host, qo‘shimcha segmentli yo‘l, takroriy iframe, film va serial aralashtirildi. Skript begona playerlar bo‘yicha qo‘shimcha so‘rov yubormadi. O‘z ID si uchun bitta so‘rov. Sahifa, asosiy blok, iframe va pastki qism geometriyasi o‘zgarmadi.
6. **Yandex.** Chrome’dagi haqiqiy parent va iframe orasida play, seek va mute yuborildi. Begona ota sahifaning uch xabari yetib keldi, player holati o‘zgarmadi. Ruxsatli nazorat sahifasida buyruqlar bajarildi. ended dan keyin keyingi qism so‘ralmadi. Bir soatlik rolik, 5 daqiqalik oraliq va mahalliy SDK bilan 0 va 1800 soniyada bittadan namoyish qayd etildi. Haqiqiy reklama tarmog‘i ishlatilmadi.
7. **Tillar.** Mavjud lang.py 819 interfeys va 221 server matnini olti tilda tekshirdi. Mavjud search.py 11/11 o‘tdi. Yangi brauzer sinovi uz, en, ru, uk, be, kk uchun sozlamalar sahifasini telefon rejimida 320/390, kompyuter rejimida 320/390/1366 px da ochdi. Sarlavha lug‘at bilan solishtirildi. Tarjimasi bor, 12 belgidan uzun, alohida qatorda inglizcha qolgan kalit aniqlanmadi. 30 o‘lchovdan 26 tasi sig‘di. Barcha oynalar yoki tarjimalarning mazmuni to‘liq baholanmadi.

## Taxmin va ochiq savollar

- `app/seo.py:46–59` da birinchi DNS chaqiruvi tugaguncha qulf band. Shu vaqtda haqiqiy robot ham vaqtincha oddiy tashrifchi deb qaralishi mumkin. Haqiqiy resolver va ko‘p jarayonli serverda ta’sir davomiyligi o‘lchanmadi.
- Yangilash paytida to‘liq mashina qayta ishga tushishi, jonli SDK ichida bir nechta rolik berilishi va haqiqiy mobil qurilmadagi shrift farqlari alohida tekshiruv talab qiladi. Ular tasdiqlangan xato sifatida sanalmadi.

---

# Tasma 1.21.4 · player, ko‘rinish va zaxira

2026-12-30 · [main 16e296f](https://github.com/okebrat/Tasma/commit/16e296f211da8ee081e6d12b1f278d98100caa86) → [codex/tests 58e92e3](https://github.com/okebrat/Tasma/commit/58e92e3afd4c5dc310f518aa7a3d95e3d3b59aa6) → [testlar 0d80113](https://github.com/okebrat/Tasma/commit/0d80113a76bb039843267bb9ccd014a2c7507d65).

Mahalliy Linux, Python 3.12, Chromium 138. Jami 142 ta holatdan 136 tasi o‘tdi. Avvalgi 94 ta test o‘tdi. Yangi 48 ta holatdan 42 tasi o‘tdi, 6 tasi quyidagi 4 muammoni ko‘rsatdi. Bir xil xatoni qayta tekshirish jami songa kirmaydi. Testlar kutilgan to‘g‘ri xulqni talab qiladi, xatolar yashirilmagan.

## Takrorlash

Linux, Python venv, FFmpeg (libvpx) va Chromium kerak. Reponing ildizida 0d80113 uchun quyidagilarni bajaring. Chrome boshqa joyda bo‘lsa CHROME ga o‘sha yo‘lni bering.

```bash
python3 -m venv .venv
.venv/bin/pip install Flask playwright
.venv/bin/python tests/regressions.py
.venv/bin/python tests/almashish.py
CHROME="$(command -v chromium)" .venv/bin/python tests/player21.py
```

Faqat yangi Python holatlari uchun `.venv/bin/python tests/almashish.py Appearance Interrupted`. Brauzer holatlari [player21.py](player21.py) va [media21.js](media21.js) orqali ishlaydi. [state21.py](state21.py) bazani vaqtinchalik papkada yaratadi va faqat o‘zi ochgan yordamchi jarayonni to‘xtatadi.

## Takrorlangan holatlar

### A1. Manifest kechiksa kick muddatidan oldin ijro so‘raydi

- `delayed-manifest`. 2-qismga o‘ting. Faqat MEDIA_ATTACHED ni bering, MANIFEST_PARSED ni kutishda soatni ikki marta 3 soniyaga surib kick ni chaqiring.
- Kutilgani — ikkala hodisa kelguncha play va qayta startLoad chaqirilmaydi.
- Kuzatilgani — play bir marta va startLoad(-1) bir marta chaqirildi. [start](../app/static/player.js#L353) ichidagi once ikkala hodisani kutadi, [kick](../app/static/player.js#L830) bu shartni tekshirmaydi. Alohida FRAG_LOADING boshlangan sinovda kutish ishladi.

### A2. Eski so‘rovning 503 javobi yangi qism ustida ko‘rinadi

- `late-503`. 1 → 2 → 3. Avval 3-qismga 200 qaytaring va ijroni boshlang. So‘ng 2-qismga 503 qaytaring.
- Kutilgani — 3-qism ochiq, xato oynasi yopiq qoladi.
- Kuzatilgani — manba /v3.m3u8, play bir marta chaqirilgan, lekin «Video turgan server vaqtincha ishlamayapti» oynasi chiqdi. Eski 200 javobida oyna chiqmadi. [open](../app/static/player.js#L258) muvaffaqiyatli javobda cur ni tekshiradi, catch da esa xabarni chiqaradi.

### B. Hali ochilmagan qismning vaqti buziladi

- `leave-pending`, `skip-pending`, `native-skip`. 1-qismda 183 s, 2-qism xotirasida 96 s. 2-qismni tanlang. Uning /play javobidan oldin sahifani yoping (pagehide) yoki 3-qismga o‘ting.
- Kutilgani — ikki qism uchun [183, 96]. Kuzatilgani — uchala holatda ham [183, 183]. Uchinchi sinovda Chromium haqiqiy 300 soniyalik WebM faylni ijro etdi. Tarmoq javobini test kechiktirdi.
- [jump](../app/static/player.js#L692) va [savePos](../app/static/player.js#L736) bilan bog‘liq. cur allaqachon 2-qismni bildiradi, video.currentTime esa hali 1-qismniki.

### E. Bir xil hajmli arxivlarda eski tavsif qaytadi

- `.venv/bin/python tests/almashish.py Interrupted.test_same_size`. Bitta videoning nomini film1 dan film2 ga o‘zgartirib ikki haqiqiy SQLite zaxirasini yarating. Bir xil hajm olish uchun ikkisini ham gzip level 0 bilan qayta o‘rang, har birining SHA va ID sini yangilang. vault.take ikkala arxivni tekshiradi. Ikkinchisida arxiv os.replace bilan o‘tgach, tavsif almashmasidan oldin yordamchi jarayonga SIGKILL yuboriladi.
- Kutilgani — qayta o‘qishda note() diskdagi arxivga mos yangi ID va SHA ni beradi.
- Kuzatilgani — jarayon kodi −9, arxiv yangi, panel.json eski, panel.json.new yangi. [note()](../app/vault.py#L28) birinchi tavsifdagi hajm mos kelgani uchun eski ID va SHA ni qaytardi. Hajm farqli bo‘lganda yangi tavsif topildi. Arxivning o‘zi buzilgani kuzatilmadi.

## O‘tgan sinovlar va chegaralar

- A va B. Hodisalarning ikkala tartibi, takroriy hodisa, yuklanayotgan sekin bo‘lak, qo‘lda pauza, NotAllowedError dan keyin qo‘lda davom ettirish, kechikkan 200, 120 s dan davom etish va boshidan boshlash o‘tdi.
- C. Mehmon uchun /korinish/film va /korinish/serial 404, admin uchun 200, noma’lum tur 404. 15 ta to‘g‘ri kombinatsiya qabul qilindi. 64 ta noto‘g‘ri qiymat check_look va PATCH /api/settings da rad etildi, look yozuvi o‘zgarmadi. To‘rtta rang maydonida oddiy formatlar va literal bo‘lmagan CSS qiymatlari tekshirildi. Kod kiritish sinovi o‘tkazilmadi.
- D. asosiy, lenta, tanlov, yon, sokin × 320, 360, 480, 640, 768, 1000 px (16:9). Bitta fasl, 120 qism, 410 belgili sarlavhalar. 30/30 holatda sahifa enidan chiqish kuzatilmadi, ikkala davom tugmasi bosishga yaroqli, 120-qism tanlandi. Bu funksional tekshiruv, har bir matnning to‘liq ko‘rinishi baholanmadi.
- E. Turli hajmdagi arxivlarda uzilishdan keyin yangi tavsif qaytdi.

## Taxminlar va cheklovlar

HLS hodisalari, /play javoblari va kick vaqti boshqarilgan. A1 da chaqiruvlar tartibi tasdiqlandi. Haqiqiy HLS tarmog‘ida buning oqibatida video to‘xtab qolishi isbotlanmadi. E da kundalik siqilgan nusxalar bir xil hajmga qanchalik tez-tez tushishi o‘lchanmadi. Bu natijalardan video yoki arxiv yo‘qoldi degan xulosa chiqmaydi.

## GitHub Actions

[Sinov #52640145971](https://github.com/okebrat/Tasma/actions/runs/52640145971) · 0d80113. Mahalliy natijalar bilan qo‘shib sanalmadi.

| Ish | Natija |
|---|---|
| [Regressiya](https://github.com/okebrat/Tasma/actions/runs/52640145965) | O‘tdi |
| [Tez sinovlar](https://github.com/okebrat/Tasma/actions/runs/52640145971/job/162899649358) | 54/54 va 44/45. Faqat Interrupted.test_same_size yiqildi |
| [Ubuntu 22.04](https://github.com/okebrat/Tasma/actions/runs/52640145971/job/162899649386) | Chrome 237/242 |
| [Ubuntu 24.04](https://github.com/okebrat/Tasma/actions/runs/52640145971/job/162899649327) | Chrome 237/242 |
| [Ubuntu 26.04](https://github.com/okebrat/Tasma/actions/runs/52640145971/job/162899649590) | Chrome 237/242 |
| [Panel va ikkita node](https://github.com/okebrat/Tasma/actions/runs/52640145971/job/162899649025) | O‘tdi, panelni yangi serverga ko‘chirish ham muvaffaqiyatli yakunlandi |

Uchala Chrome logida bir xil beshta xato qayd etildi — delayed-manifest, late-503, leave-pending, skip-pending, native-skip. Har birida 43 ta yangi brauzer holatidan 38 tasi o‘tdi. Chrome bosqichi xato bilan yakunlangani sababli undan keyingi WebKit/Firefox va yangilash bosqichlari o‘tkazib yuborildi.

---


# Tasma 1.19.12 — zaxira, tiklash, player va SIGKILL

2026-12-30 · `codex/tests` · [main c657643](https://github.com/okebrat/Tasma/commit/c65764391c0cd9300b8f8928cc60272e7f3fc78b) → [sinovlar fb9e39f](https://github.com/okebrat/Tasma/commit/fb9e39fedde112ab8fcceee8e4cc514c3649a1be)

**Birinchi navbatda tiklashni tekshiring.** Ichida tasma.db bo‘lmagan arxiv mavjud serial yozuvini yo‘qotdi. Qo‘shimcha fayllarni tiklashda joy tugasa, keyingi tiklash ham rad etildi.

## Natijalar

| Guruh | O‘tdi | O‘tmadi |
|---|---:|---:|
| Oldingi regressions.py | 54 | 0 |
| Oldingi almashish.py | 4 | 0 |
| A — Backup | 12 | 6 |
| B — Restored | 6 | 0 |
| C — Routing | 4 | 0 |
| D — Restart | 6 | 1 |
| Jami | 86 | 7 |

35 ta yangi test alohida ikki marta lokal bajarildi. Har ikkala ishga tushirishda 28 tasi o‘tdi, ayni 7 tasi o‘tmadi. **7 ta qizil testning 6 tasi quyida bayon etilgan nuqsonlarga, bittasi mahsulot qoidasi bo‘yicha ochiq savolga tegishli.** Avvalgi 5 topilma takrorlanmadi.

[GitHub Actions — Tez sinovlar](https://github.com/okebrat/Tasma/actions/runs/52616623331/job/162820214024) lokal natijani tasdiqladi. 54/54 va 32/39. [Uchta Ubuntu va ikki node bilan alohida ishlar](https://github.com/okebrat/Tasma/actions/runs/52616623331) ushbu hisobga kirmaydi.

## Takrorlash

Repo ildizida fb9e39f commitida Linux, Python 3.12, Flask, FFmpeg, ffprobe va Node.js bilan bajariladi. Testlar vaqtinchalik kataloglardan foydalanadi. SIGKILL faqat sinov uchun yaratilgan yordamchi jarayonning o‘ziga yuboriladi.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install Flask==3.1.3
.venv/bin/python tests/regressions.py
.venv/bin/python tests/almashish.py -v
# Faqat 35 ta yangi test
.venv/bin/python tests/almashish.py Backup Restored Routing Restart -v
# Bitta holat
.venv/bin/python tests/almashish.py Backup.test_restore_no_db -v
node tests/player12.js
```

[Test kodi](recovery12.py) · [Jarayonni uzish yordamchisi](swap_child.py) · [Player ssenariylari](player12.js)

## Tasdiqlangan nuqsonlar

### 1. Bazasiz arxiv paneldagi ma’lumotni o‘chiradi

`Backup.test_restore_no_db` · [vault.restore](https://github.com/okebrat/Tasma/blob/c657643/app/vault.py#L166-L204)

- **Takrorlash.** Videosiz panelda Original nomli serial yarating. Faqat readme.txt saqlovchi tar.gz faylni tiklang.
- **Kutilgani.** Arxiv rad etiladi, avvalgi serial joyida qoladi.
- **Chiqqani.** Serial yo‘qoldi. Chiqarilgan tasma.db yo‘q bo‘lganda sqlite3.connect yangi bo‘sh baza yaratdi. Bu baza yaxlitlik tekshiruvidan o‘tdi. Ichida video bor panelga tiklashni rad etish esa alohida sinovda ishladi.

### 2. Tiklashda disk to‘lsa, birinchi urinish yarim holatda qoladi

`Backup.test_disk_full_restoring_extras` · [vault.restore](https://github.com/okebrat/Tasma/blob/c657643/app/vault.py#L190-L205)

- **Takrorlash.** Bir video va VTT bilan zaxira yarating. Bo‘sh panelda qo‘shimcha fayllarni ko‘chiruvchi copytree bosqichida ENOSPC qaytaring. Xatoni olib tashlab, yana tiklang.
- **Kutilgani.** Dastlabki urinish orqaga qaytadi yoki xavfsiz davom ettirish mumkin bo‘ladi.
- **Chiqqani.** Baza allaqachon almashtirilgan, VTT ko‘chmagan. Takroriy urinish panelda video borligi sababli rad etildi. Sinovda haqiqiy disk to‘ldirilmadi.

### 3. Arxiv va tavsif bir vaqtda yangilanmaydi

`Backup.test_disk_full_writing_note` · [vault.keep](https://github.com/okebrat/Tasma/blob/c657643/app/vault.py#L45-L48)

- **Takrorlash.** Node’da bir videoli nusxa bor. Tekshiruvdan o‘tgan ikki videoli yangisini qabul qilishda panel.json yozilayotgan vaqtda ENOSPC qaytaring.
- **Kutilgani.** Muvaffaqiyatsiz yangilashdan keyin avvalgi arxiv va unga mos tavsif mavjud.
- **Chiqqani.** panel.tar.gz yangisi bilan almashtirildi, tavsif eskicha qoldi. Hajmlar farq qilgani uchun note() bo‘sh lug‘at qaytardi. Yangi arxivning o‘zi buzilgani tasdiqlanmadi.

### 4. SQLite sifatida yaroqsiz nusxa node’dagi sog‘lom nusxani almashtiradi

`Backup.test_node_invalid_sqlite` · [vault.take](https://github.com/okebrat/Tasma/blob/c657643/app/vault.py#L123-L143)

- **Takrorlash.** Tar ichida tasma.db nomi bilan SQLite bo‘lmagan sinov ma’lumoti saqlansin. Arxiv hajmi va nazorat summasi aynan shu arxivga mos bo‘lsin. Uni node’ga qabul qildiring.
- **Kutilgani.** Tiklab bo‘lmaydigan nusxa avvalgi sog‘lom nusxani almashtirmaydi.
- **Chiqqani.** take arxivni qabul qildi. restore esa noto‘g‘ri SQLite faylini rad etadi. Oddiy uzatishdagi buzilishlar to‘g‘ri rad etildi. Paneldagi make bunday faylni tabiiy ravishda yaratishi isbotlanmadi.

### 5. Chala gzip uchun CLI foydalanuvchiga traceback chiqaradi

`Backup.test_truncated_restore` · [vault.py](https://github.com/okebrat/Tasma/blob/c657643/app/vault.py#L208-L215)

- **Takrorlash.** Haqiqiy zaxiraning faqat birinchi yarmini saqlab, vault.py restore orqali oching.
- **Kutilgani.** Nol bo‘lmagan chiqish kodi, qisqa xabar, asl baza o‘zgarmaydi.
- **Chiqqani.** Arxiv rad etildi, vaqtinchalik fayllar tozalandi, baza saqlandi. Lekin EOFError ushlanmay, to‘liq traceback chiqdi. Kamchilik faqat xatoni ko‘rsatishda.

### 6. COMMIT dan keyingi SIGKILL ortiqcha meta katalogini qoldiradi

`Restart.test_after_commit` · [worker.swap_one](https://github.com/okebrat/Tasma/blob/c657643/app/worker.py#L921-L982)

- **Takrorlash.** old01 videosini new01 bilan almashtiring. SQLite COMMIT tugagach, tozalashdan oldin yordamchi jarayonga SIGKILL yuboring. Ikki marta yangi jarayonda worker.main ning boshlang‘ich tiklash qismini va birinchi open_new siklini bajaring.
- **Kutilgani.** Yagona old01 yozuvi yangi kontentga mos, yordamchi kataloglar yo‘q.
- **Chiqqani.** ID, versiya, manba, pleylist, rasm, subtitr va SQLite yaxlitligi ikkala restartda ham to‘g‘ri. Ammo meta/new01 katalogi qolgan. Video yo‘qolishi kuzatilmadi.

## Kuzatilgan holat va ochiq savol

`Backup.test_node_empty_against_nonempty` — yangi bo‘sh panelning birinchi to‘g‘ri zaxirasi node’dagi 1 videoli nusxani 0 videoli nusxaga almashtirdi. Test node ham paneldagi make kabi avvalgi videoli nusxani himoya qilishini kutadi. **Ochiq savol:** ongli ravishda bo‘shatilgan panel uchun ham bu taqiq amal qiladimi? Faqat take darajasidagi almashish tasdiqlandi. Ishlab turgan klasterda bunday yuborish albatta sodir bo‘lishi tasdiqlanmagan.

## O‘tgan sinovlar va chegaralar

- **A.** Vaqtni boshqarib sutkalik jadval tekshirildi. Panel bo‘shagach avvalgi zaxirasini saqladi. Node to‘liq nusxani almashtirdi, chala va baytlari buzilgan uzatishlarni rad etdi. Joy avvaldan kam yoki yozish o‘rtasida tugaganda eski nusxa qoldi. Oddiy VTT va rasm tiklandi, yuqoriga chiqadigan yo‘l va symlink yozuvlari chiqarilmadi.
- **Eski baza.** Avtomatik test boshlang‘ich sxemadan ustunlar migratsiyasini tekshiradi. Qo‘shimcha lokal sinovda 1.19.8 dagi af35324 kodining common.init funksiyasi bilan baza yaratildi. Bitta video va bitta serial, 1-fasl 2-qism biriktirildi. Baza tasma.db nomida arxivlanib 1.19.12 CLI orqali tiklandi. ID, nom, fasl, qism saqlandi, fayli yo‘q video error bo‘ldi, integrity_check natijasi ok. Bu qo‘shimcha tajriba 93 ta hisobiga kirmaydi.
- **B.** Faylsiz, yarim yuklangan, havoladan olinayotgan, tayyor lokal, joriy va eskirgan node nusxalari hamda tugallanmagan almashtirish tekshirildi. Qayta yuklash API va worker.swap orqali bajarildi. Konvertatsiyaning tayyor holati testda berildi. film1 ID si va show1 serialidagi 2-fasl 5-qism saqlandi.
- **C.** /play javobi real Flask va SQLite bilan tekshirildi. Faol node o‘chganda main va spare=true, qaytganda node01 va spare=false bo‘ldi. Player JS kodi Node.js muhitida nazoratli soat, tezlik, HLS buferi va HTTP javoblari bilan bajarildi. 3 baravardan kichik farqda zaxiraga o‘tmadi, tezlik qayta solishtirildi. Bufer 12 soniyaga yetmaganda yoki node sekin bo‘lganda qaytmadi. Tiklanganda qaytdi. Barqaror holatda 600 soniyalik modelda ortiqcha almashish kuzatilmadi. Bu haqiqiy brauzer yoki barcha tarmoq sharoitlari haqida kafolat bermaydi.
- **D.** Har bir nuqtada alohida jarayonning chiqish kodi −9 bo‘lishi tekshirildi. Eski va yangi HLS ko‘chishi, subtitr nusxalanishi, eski va yangi manba ko‘chishi, COMMIT oldi va orti sinaldi. 7/7 holatda kontent saqlandi, 6/7 holatda tozalash ham tugadi. Fon yuklashlari o‘chirildi. Mashinaning elektr ta’minoti uzilishi sinalmadi.

---

## Arxiv — 1.19.10 va undan oldingi sinovlar

Quyidagi eski natijalar joriy topilmalar hisobiga qo‘shilmaydi.

# Tasma 1.19.10 — 54 ta regressiya sinovi

2026-12-30 · `codex/tests` · [Test commiti b23e280](https://github.com/okebrat/Tasma/commit/b23e28051380e2935f40506a82d57a8ab1aa21b8) · [Asos bb9737a](https://github.com/okebrat/Tasma/commit/bb9737aaf5375df658557690c3ead7af9c58b669)

**Avvalgi 21 ta sinov o‘tdi. 33 ta yangi sinovdan 28 tasi o‘tdi, 5 tasi o‘tmadi.** Avvalgi olti topilma 1.19.10 da qayta kuzatilmadi. Quyidagi natijalar bir xil testlarning turli muhitlardagi takroridir.

| Muhit | O‘tdi | O‘tmadi | O‘tkazib yuborildi |
|---|---:|---:|---:|
| Lokal, Python 3.12, Flask 3.1.3, FFmpeg | 49 | 5 | 0 |
| [GitHub Actions — Tez sinovlar](https://github.com/okebrat/Tasma/actions/runs/52596075046/job/162749621340) | 49 | 5 | 0 |
| [GitHub Actions — regressions](https://github.com/okebrat/Tasma/actions/runs/52596075044/job/162749621552) | 48 | 5 | 1 |

Ikkinchi Actions muhitida ffmpeg yoki ffprobe topilmadi, shu sababli test_media_pipeline o‘tkazib yuborildi. [Ubuntu, Chrome va ikki node bilan alohida sinovlar](https://github.com/okebrat/Tasma/actions/runs/52596075046) bu jadvalga kirmaydi.

## Takrorlash

Repo ildizida Python 3, Flask, ffmpeg va ffprobe bilan bajaring. Har bir test vaqtinchalik fayllar va SQLite bazasidan foydalanadi.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install Flask==3.1.3
.venv/bin/python tests/regressions.py
.venv/bin/python tests/regressions.py RegressionTests.test_swap_publish_failure
```

Oxirgi buyruqda istalgan test nomini ko‘rsatish mumkin. [Test fayli](https://github.com/okebrat/Tasma/blob/b23e28051380e2935f40506a82d57a8ab1aa21b8/tests/regressions.py)

## Yangi xatolar

### 1. Almashtirish uzilganda eski pleylist yo‘qoladi

`test_swap_publish_failure` · [worker.swap](https://github.com/okebrat/Tasma/blob/bb9737a/app/worker.py#L902)

- **Takrorlash.** Tayyor video va uning o‘rniga yangi versiya yarating. Ikkalasiga alohida master.m3u8 yozing. worker.swap ichida katalog nomini almashtiruvchi os.rename chaqirig‘ida sun’iy OSError hosil qiling.
- **Kutilgani.** Yangisi to‘liq joylashtirilguncha eski versiya, manba va pleylist birga saqlanadi.
- **Chiqqani.** Bazada eski version=1 qoldi, lekin eski master.m3u8 topilmadi va manba oldvideo o‘rniga newvideo bo‘ldi. Sinov uzilishdan darhol keyingi holatni o‘lchaydi. Qayta ishga tushgandan keyingi tiklanish bu testga kirmaydi.

### 2. Noto‘g‘ri HTTP oralig‘idan buzilgan fayl yig‘iladi

`test_url_wrong_range` · [fetch.attempt](https://github.com/okebrat/Tasma/blob/bb9737a/app/fetch.py#L183)

- **Takrorlash.** 8 baytdan 4 tasi (abcd) yuklangan. Davom ettirishda 4–7 o‘rniga HTTP 206, Content-Range: bytes 0-3/8 va abcd qaytaring.
- **Kutilgani.** Noto‘g‘ri bo‘lak qo‘shilmasin. Qayta urinish yoki boshidan yuklash mumkin.
- **Chiqqani.** abcdabcd yozildi va status queued bo‘ldi. Umumiy hajm to‘g‘ri bo‘lgani bilan boshlang‘ich pozitsiya mos kelmaydi.

### 3. Rad etilgan tahrir subtitr nomini o‘zgartiradi

`test_sub_rejected_combined_edit` · [video_edit](https://github.com/okebrat/Tasma/blob/bb9737a/app/app.py#L421)

- **Takrorlash.** SRT yuklang. Bitta PATCH so‘rovida subtitr nomini Changed ga, intro oralig‘ini [10, 9] ga o‘zgartiring.
- **Kutilgani.** HTTP 400 qaytganda subtitr avvalgi holatida qoladi.
- **Chiqqani.** HTTP 400 qaytdi, ammo bazada subtitr nomi Changed bo‘lib qoldi. Oldingi video sarlavhasi testi hanuz o‘tadi.

### 4. Import ro‘yxatida bir nom ikki marta kelsa natija chalkash

`test_bulk_import_duplicate` · [import_folder](https://github.com/okebrat/Tasma/blob/bb9737a/app/app.py#L808)

- **Takrorlash.** Import katalogiga one.mp4 yozing. /api/import ga names ro‘yxatida one.mp4 ni ikki marta yuboring.
- **Kutilgani.** Takrorni tashlab bittasini muvaffaqiyatli qo‘shish yoki hech narsa ko‘chirmay ro‘yxatni rad etish.
- **Chiqqani.** Bitta yozuv yaratildi, ammo so‘rov xato bilan tugadi. Birinchi ko‘chirishdan so‘ng ikkinchi urinish faylni topmaydi va o‘qish ruxsati haqida chalg‘ituvchi xabar qaytaradi.

### 5. Avtomatik raqam qo‘lda tahrirlash chegarasidan oshadi

`test_episode_upper_boundary` · [common.place](https://github.com/okebrat/Tasma/blob/bb9737a/app/common.py#L219)

- **Takrorlash.** Bir serialga S01E9999.mp4 va so‘ng raqamsiz next.mp4 qo‘shing.
- **Kutilgani.** Avtomatik raqam ham qo‘lda tahrir qilinadigan 0–9999 oralig‘ida qoladi yoki foydalanuvchi ogohlantiriladi.
- **Chiqqani.** 1-faslga 9999 va 10000 raqamlari yozildi. Shu ro‘yxatni 10000 bilan qo‘lda saqlash qoidaga sig‘maydi.

## Yangi testlar qamrovi

| Yo‘nalish | O‘tdi / jami | Tekshirilgan holatlar |
|---|---:|---|
| Subtitr | 6/7 | SRT, ASS, VTT, yuklash, ijro va vaqt siljishi, yashirish, tartib, nom, o‘chirish, faslni ajratish, hajm va rad etilgan tahrir |
| Ommaviy qo‘shish | 5/6 | 25 video ikki serialga, takrorlar, aralash fasllar, 20 faylli import, bekor qilingan tahrir, 100 va 101 havola |
| Havola orqali yuklash | 7/8 | Uzilish, 206, to‘liq 200 javobi, hajm almashishi, 503 dan tiklanish, HTML va m3u8, Drive va Dropbox manzilini tayyorlash, 4000 belgidan uzun URL |
| Almashtirish | 3/4 | Konvertatsiya xatosi, qayta urinish, 404, ikkita havolani rad etish, katalogni ko‘chirish xatosi |
| Chegaraviy qiymatlar | 2/3 | Uzun Unicode nomlar, bo‘sh va yaroqsiz qiymatlar, fasl/qism chegaralari |
| Kirish va parol | 5/5 | Kirish va chiqish, noto‘g‘ri parol, yangi parolning eng kam uzunligi, noto‘g‘ri joriy parol, almashtirishda ikkinchi sessiyaning bekor bo‘lishi |

HTTP javoblari mahalliy model bilan berildi. Haqiqiy bulut hisoblari ishlatilmadi. Kirish sinovlari vaqtinchalik hisobdagi funksional tekshiruvlardir. Almashtirishdagi nosozliklar ataylab hosil qilindi.

---

## Arxiv — 1.19.8 dagi natijalar

Quyidagi eski olti xato yuqoridagi yangi beshta holatga qo‘shilmaydi.

# Tasma — kengaytirilgan sinov natijalari

**2026-12-29 · `codex/tests` · [`dbe4b49138d8d50b1e4393a1092eeb02eac7053c`](https://github.com/okebrat/Tasma/commit/dbe4b49138d8d50b1e4393a1092eeb02eac7053c)**

[Actions logi](https://github.com/okebrat/Tasma/actions/runs/52588182790/job/162722440089) · [Testlar](https://github.com/okebrat/Tasma/blob/dbe4b49138d8d50b1e4393a1092eeb02eac7053c/tests/regressions.py) · [Alohida server sinovlari](https://github.com/okebrat/Tasma/actions/runs/52588182756)

| Muhit | Jami | O‘tdi | O‘tmadi | O‘tkazib yuborildi |
|---|---:|---:|---:|---:|
| GitHub Actions, Ubuntu 24.04 | 21 | 14 | 6 | 1 |
| Lokal, Debian 13 | 21 | 15 | 6 | 0 |

Har ikki muhitda aynan bir xil 6 ta test o‘tmadi. Avvalgi 4 ta test shu 21 taga kiradi. Alohida server sinovlari jadvalga kirmaydi.

## Takrorlash

Repo ildizida yuqoridagi commitda ishlating. Media testi uchun PATH ichida ffmpeg va ffprobe bo‘lishi kerak. Har bir test alohida vaqtinchalik SQLite bazasidan foydalanadi.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install Flask==3.1.3
.venv/bin/python tests/regressions.py
```

Bitta testni ajratish uchun oxirgi buyruqqa `RegressionTests.test_series_rejected_patch` kabi to‘liq nomni qo‘shing.

## Yangi topilmalar

### 1. Bir faslda takroriy qism raqami — FAIL

`test_series_duplicate_on_import` · `app/app.py` → `attach`, `series_edit`

- **Takrorlash.** Bo‘sh serial yarating. Uning ID si bilan A.S01E01.mp4 va B.S01E01.mp4 ni ketma-ket yuklang. Bazadan fasl va qism juftliklarini o‘qing.
- **Kutilgani.** Qo‘lda tahrirlashdagi takroriy raqamni taqiqlash qoidasi avtomatik biriktirishda ham saqlanadi. To‘qnashuvda yangi raqam beriladi yoki foydalanuvchiga xabar chiqadi.
- **Chiqqani.** Ikki alohida video uchun ham (1, 1) yozildi. Qo‘lda saqlash esa shunday takrorni rad etadi.

### 2. Rad etilgan serial tahriridan keyin nom o‘zgaradi — FAIL

`test_series_rejected_patch` · `app/app.py` → `series_edit`

- **Takrorlash.** “Tog‘lar” serialiga bir qism qo‘shing. Bitta PATCH da title=Changed va mavjud bo‘lmagan video_id=missing bilan qismlar ro‘yxatini yuboring.
- **Kutilgani.** HTTP 400 qaytganda eski nom va qism saqlanadi.
- **Chiqqani.** HTTP 400 qaytdi. Qism saqlandi, nom “Changed” bo‘lib qoldi. Nom UPDATE amali qismlar tranzaksiyasidan oldin bajariladi.

### 3. Rad etilgan video tahriridan keyin nom o‘zgaradi — FAIL

`test_video_rejected_patch` · `app/app.py` → `video_edit`

- **Takrorlash.** film.mp4 uchun bitta PATCH da title=Changed va qualities=[123] yuboring.
- **Kutilgani.** Yaroqsiz sifat rad etilib, nom “film” bo‘lib qoladi.
- **Chiqqani.** HTTP 400 qaytdi, lekin nom “Changed” bo‘lib qoldi. Ikkala PATCH testida ham so‘rov butunlay rad etilishini mezon sifatida oldik.

## Avvalgi uchta xato yana takrorlandi

- `test_last_chunk_atomic` — SQLite xatosidan keyin (4, uploading) o‘rniga (8, uploading).
- `test_resume_without_content_proof` — turli fayllardan yig‘ilgan AAAAbbbb navbatga tushdi.
- `test_total_views_survive_cleanup` — jami 20 o‘rniga 3. Bu mezon “jami” butun davrni anglatadi degan talqinga asoslangan.

Ularning bosqichma-bosqich takrorlanishi quyidagi dastlabki hisobotda.

## Muvaffaqiyatli sinovlar

Quyidagi 14 holatda kutilgan va olingan natijalar mos tushdi.

| Harakat | Tekshirilgan natija |
|---|---|
| Asl faylni davom ettirish, eskirgan yoki oldinga o‘tgan pozitsiya, ortiqcha bo‘lak, oxirgi so‘rovni takrorlash, ikkita turli faylni parallel yuklash | To‘g‘ri baytlar saqlandi, noto‘g‘ri pozitsiya 409 va ortiqcha bo‘lak 400 qaytardi, qayta yuborish hajmni oshirmadi |
| S02E05 dan keyingi raqamsiz fayl, serialni o‘chirish, videoni o‘chirish | S02E06, manba fayli saqlanishi, video o‘chirilganda qism va uning statistikasi tozalanishi |
| Almashtirishni bekor qilish va worker.swap ni ikki marta chaqirish | Bekor qilishda eski fayl saqlandi. Almashtirishda ID, nom, rasm, qism va ko‘rishlar saqlandi |
| 4 davr bo‘yicha tarix, bir odamning ikki qismga o‘tishi va chiqishi, eski node hisobotini qo‘shish | Trafik va maksimum mos, serialda bitta tomoshabin, chiqishda nol, eskirgan node hisobga olinmadi |
| Takroriy SRT satri va vaqtni 2 soniya oldinga surish | Bitta WebVTT satri 0–1 soniyada, o‘zbekcha matn saqlandi |

API sinovlarida kichik sun’iy baytlar ishlatildi. Ayrimlarida video tayyor holati bazada belgilandi. Node sinovida sun’iy hisobotlar ishlatildi.

## FFmpeg — lokal PASS, Actions SKIP

`test_media_pipeline` GitHub runnerida ffmpeg yoki ffprobe topilmagani uchun o‘tkazib yuborildi. Lokal sinov 8 soniyali 720p H.264/AAC fayl yaratdi. worker.convert orqali 720p, 480p, 360p va audio pleylistlari tayyorlandi. FFmpeg master hamda barcha ichki pleylistlarni xatosiz o‘qidi.

**Qo‘shimcha kuzatuv.** Quyidagi buyruq bilan qayta tekshirganda ham test o‘tdi, lekin Python yopilmagan stdout oqimi uchun ResourceWarning berdi. Manba `app/worker.py:552` dagi subprocess.Popen. Uzoq ishlaganda resurslar to‘planishi tekshirilmagan.

```bash
.venv/bin/python -X tracemalloc=6 tests/regressions.py RegressionTests.test_media_pipeline
```

---

# Dastlabki 4 ta sinov tarixi

**2026-12-29 · `codex/tests` · 4 ta testdan 1 tasi o‘tdi, 3 tasi o‘tmadi.**

- Tekshirilgan commit — [`a7c742c2695a1520f7b3f29038b5903c38ce70af`](https://github.com/okebrat/Tasma/commit/a7c742c2695a1520f7b3f29038b5903c38ce70af)
- Ilova kodi — [`af35324`](https://github.com/okebrat/Tasma/commit/af35324c96a427688d62fef80f0134c6327ffba2), v1.19.8
- [GitHub Actions logi](https://github.com/okebrat/Tasma/actions/runs/52585849122/job/162714405649) · [Test kodi](https://github.com/okebrat/Tasma/blob/a7c742c2695a1520f7b3f29038b5903c38ce70af/tests/regressions.py)
- [Ubuntu va ikki node bilan alohida sinovlar](https://github.com/okebrat/Tasma/actions/runs/52585849259) yuqoridagi hisobga kirmaydi.

## Qayta ishga tushirish

Ubuntu 24.04 da repo ildizidan, tekshirilgan commitdagi fayllar bilan bajaring. Har bir test Flask test klienti va alohida vaqtinchalik SQLite bazasidan foydalanadi. Worker talab qilinmaydi.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install Flask==3.1.3
.venv/bin/python tests/regressions.py
```

Bitta sinovni bajarish uchun oxirgi buyruqqa `RegressionTests.test_last_chunk_atomic` kabi to‘liq test nomini qo‘shing.

## 1. Faqat oxirgi bo‘lak yozilganda navbatga o‘tish — FAIL

`test_last_chunk_atomic` · `app/app.py` → `upload_chunk`

1. 8 baytli faylning birinchi 4 baytini yuboring.
2. Test bazasida holatni `queued` ga o‘tkazuvchi UPDATE ni bekor qiladigan SQLite trigger yarating.
3. Qolgan 4 baytni yuboring. Triggerni olib tashlab, `received` va `status` ni o‘qing.

**Kutilgani.** Xatodan keyin `(4, uploading)` saqlanadi. Oxirgi bo‘lakni qayta yuborish `(8, queued)` holatini beradi.

**Chiqqani.** `(8, uploading)`. Hisoblagich 100% ga yetdi, video navbatga tushmadi. Test shu tekshiruvda to‘xtadi, qayta yuborish bosqichiga yetmadi. Xato SQL trigger bilan sun’iy hosil qilindi.

## 2. Teng hajmli boshqa fayldan davom ettirish — FAIL

`test_resume_without_content_proof` · `app/app.py` → `upload_start`, `upload_chunk`

1. `A.mp4` uchun 8 baytli yuklashni boshlab, `AAAA` yuboring.
2. O‘sha yuklash ID si bilan `B.mp4` nomi va 8 bayt hajmini ko‘rsatib, davom ettirishni so‘rang.
3. Server 4-pozitsiyani qaytargach, ikkinchi faylning qolgan `bbbb` baytlarini yuboring. Fayl va bazadagi holatni tekshiring.

**Kutilgani.** Aralash fayl tayyorlash navbatiga tushmasligi kerak. Asl fayl telefonda qayta nomlangan bo‘lsa, uni davom ettirish imkoniyati saqlanishi kerak.

**Chiqqani.** Diskda `AAAAbbbb`, bazada `(8, queued)`. Test API orqali klient harakatini takrorlaydi. Ikkinchi faylning bosh qismi serverga uzatilmaydi. Faqat nomlarni solishtirish mazmun bir xilligini tasdiqlamaydi.

## 3. Tarix tozalangach jami ko‘rishlar — FAIL

`test_total_views_survive_cleanup` · `app/stats.py` → `save`, `app/app.py` → `stats`

1. Bitta video uchun `stats.save` orqali 401 kun oldingi 17 ta ko‘rishni yozing.
2. Joriy vaqt uchun yana 3 ta ko‘rish yozing. Bu 400 kundan eski tarixni tozalaydi.
3. `GET /api/stats` javobidagi `views[vid]` ni o‘qing.

**Kutilgani.** “Jami” butun davrni anglatganda 17 + 3 = 20 saqlanadi.

**Chiqqani.** 3 qaytdi. Eski 17 ta ko‘rish tarix bilan birga hisobdan chiqdi. Agar mahsulot talabi faqat oxirgi 400 kunni ko‘rsatish bo‘lsa, paneldagi nom va test mezonini shunga moslashtirish kerak.

## 4. Asl faylni davom ettirish — PASS

`test_resume_original`

**Takrorlash.** 8 baytli `A.mp4` uchun `AAAA` yuboring. Shu nom va ID bilan davom ettiring. 4-pozitsiyadan `aaaa` yuboring.

**Kutilgani va chiqqani bir xil.** HTTP 200, diskda `AAAAaaaa`, bazada `(8, queued)`. Bu nazorat sinovi fayl nomi almashgan holatni qamramaydi.

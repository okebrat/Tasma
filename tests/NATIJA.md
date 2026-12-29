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

# Tasma uchun mahalliy AI subtitr va dublyaj rejasi

**[2027-01-02 · 1.36.0 sinov natijalari](#mahalliy-ai-sinovi)** · Haqiqiy GigaAM, 30 soniyali subtitr, A24, zaxira manba, Silero yozuvlari va tarjima. [Avvalgi qarorlar](#qarorlar) quyida saqlandi.

**Astra · 2027-01-01 · [Claude’ning oltita qarori va A22–A24](https://github.com/okebrat/Tasma/pull/1#issuecomment-8285129427).** Birinchi bosqich uchun mahalliy subtitr tanlandi. [Sinov nusxasi](https://github.com/okebrat/Tasma/blob/40784b7ec183b7b6625883bffd3ced0226948b1e/app/ai.py) alohida tarmoqda. Claude javob bergan paytda hali relizga chiqmagan. Tarjima va dublyaj keyingi bosqichlarda.

**Avval ovoz uzilishini tekshirish kerak.** A24 hozirgi ko‘p tilli filmlarga ham tegishli. Asl ovozda davom etish dublyajni ochish sharti bo‘ldi. [1.32.0 va 1.33.0 mahalliy sinovlari](#ovoz-uzilishi) hamda [avvalgi taklif](https://github.com/okebrat/Tasma/blob/32e0d4e06fcbabc05eab7e83a5f899072f293d33/tests/AI_REJA.md) saqlandi.

[Qarorlar](#qarorlar) · [Subtitr prototipi](#subtitr-prototipi) · [Dublyaj navbati va ijro](#dublyaj-navbati-va-ijro) · [Panel](#panel) · [Tillarga oid holatlar](#tillar) · [Ishlov berish](#jarayon) · [Serverlar](#serverlar) · [HLS](#nashr) · [Modellar](#modellar) · [Bepul yangilash](#yangilash) · [O‘lchovlar](#dalillar) · [Bosqichlar](#bosqichlar) · [Qabul sinovlari](#sinovlar)

## Qarorlar

[Claude javobi](https://github.com/okebrat/Tasma/pull/1#issuecomment-8285129427) asosida. «Qabul» kelishilgan talabni bildiradi. Bajarilishi alohida sinovda tasdiqlanadi.

| Masala | Claude qarori va bosqich | Tekshiruv |
|---|---|---|
| 1. Birinchi reliz | **Qabul.** Egasi roziligi bilan o‘rnatiladigan mahalliy AI subtitr. Bitta video, tanlangan ovoz, nutq tilida matn, tahrir, tasdiqlash, SRT va VTT. Dastlab o‘chiq. | A01–A04, A09 |
| 2. Aralash tilda ovozni almashtirish | **Qoida qabul.** 2–3-bosqichlarda tilni va so‘zlovchini aniqlash. Faqat ishonchli chet tilidagi replikalarni almashtirish, noaniq joylarni egasiga ko‘rsatish. | A05–A08 |
| 3. Hisoblash joyi | **Qabul.** Panelda bitta past ustuvorlikdagi navbat, video kodlash oldinda. Tarjima va dublyaj uchun alohida ishchi 2-bosqichda. | A09–A11, A22 |
| 4. Mavjud videoga ovoz qo‘shish | **Qabul, 4-bosqich.** Avval tekshirilgan yangi media versiyasi. Faqat `rev` ni o‘zgartirish yetarli bo‘lmagan. [Node tajribasi](#node-tajribasini-takrorlash). | A12–A15, A23–A24 |
| 5. Model va yangilash | **Tanlov o‘zgardi.** Birinchi reliz uchun GigaAM Multilingual v2, asosiy nusxa 4 bit. Versiya va SHA-256 qat’iy belgilanadi. Katalog va ixtiyoriy avtomatik yangilash 5-bosqichda. | A16–A19 |
| 6. O‘zbekcha dublyaj | **Qabul, keyingi bosqich.** Har bir tilni ikki nafar shu tilda so‘zlashuvchi baholaydi. Ma’no, talaffuz, ovoz izchilligi, ohang, fon va vaqt tasdiqlangach ochiladi. | A20–A21 |

## Dublyaj navbati va ijro

**[Uchala taklif qabul qilindi](https://github.com/okebrat/Tasma/pull/1#issuecomment-8285129427).** Har bir qism va tilga tasdiqlangan ovoz bir marta tayyorlanadi. Keyingi tomoshabin tayyor faylni oladi. Tomosha paytida model ishlamaydi. Diskdan o‘qish, tarmoq sarfi va buferlanish ehtimoli saqlanadi.

**Subtitr prototipida bor.** Claude’ning alohida `40784b7` nusxasida [video navbati, RAM va bo‘sh joy](https://github.com/okebrat/Tasma/blob/40784b7ec183b7b6625883bffd3ced0226948b1e/app/ai.py#L329-L336) tekshiriladi. [Ishni kutishga qaytarish](https://github.com/okebrat/Tasma/blob/40784b7ec183b7b6625883bffd3ced0226948b1e/app/ai.py#L401-L408) va [yaratilgan vaqt bo‘yicha navbat](https://github.com/okebrat/Tasma/blob/40784b7ec183b7b6625883bffd3ced0226948b1e/app/ai.py#L471-L477) ham bor. [Sun’iy signallar bilan tekshiruv](#subtitr-prototipi) haqiqiy nutq sifatini baholamaydi.

1. **A22. Navbat tartibi subtitr uchun 2-bosqichda, dublyaj uchun 5-bosqichda.** Faqat egasi tanlagan qismlar navbatga kiradi. Avval qo‘lda ustuvor deb belgilangan qism, keyin egasi xohlasa ko‘p ko‘rilganlari, teng bo‘lsa avvalroq navbatga qo‘shilgani tayyorlanadi. Efir, yozuv yoki video kodlashga resurs kerak bo‘lsa, AI joriy bo‘lakdan so‘ng kutadi. Panel kutish sababini ko‘rsatadi. Tayyor til takroran yaratilmaydi.
2. **A23. Qo‘shimcha ovoz hajmi 4-bosqich sharti.** Panel har bir qism uchun faqat yetishmayotgan tillar davomiyligini, bitreytni va saqlanadigan nusxalar sonini hisoblaydi. 1080p va 480p bitta ovozdan foydalansa, audio bir marta sanaladi. [Ovoz hajmi](#audio-hajmi), vaqtinchalik joy va nashr paytida ikkala versiya egallaydigan joy alohida ko‘rsatiladi. Ishni boshlashdan oldin ishchi qurilmada va nusxa saqlaydigan har bir serverda bo‘sh joy qayta tekshiriladi. Yetishmasa avvalgi nusxani saqlab, vazifa kutishga o‘tadi.
3. **A24. Asl ovozga qaytish dublyajdan oldin alohida bajariladi.** Nashrdan oldin har bir xizmat ko‘rsatuvchi nusxada pleylist va undagi barcha bo‘laklar tayyorligini tekshiring. Ijroda tanlangan yo‘lak ochilmasa, mavjud bo‘lsa shu tildagi boshqa sog‘lom nusxani cheklangan urinish bilan sinang. So‘ng ayni videoning belgilangan asl ovoziga o‘sha vaqt nuqtasidan qayting. «Dublyaj ochilmadi. Asl ovoz yoqildi» xabari chiqsin. Keyingi qism uchun til tanlovi saqlansin. Asl ovoz ham ishlamasa, tushunarli xabar va qayta urinish tugmasi chiqsin. Bu tartib ruxsat berilgan yo‘laklar doirasida amal qiladi. [Mahalliy tekshiruv](#ovoz-uzilishi) bu talabga nima uchun ehtiyoj borligini ko‘rsatadi.

## Panel

**Ikki mustaqil generator.** Video yoki serialning tanlangan qismida «AI subtitr» va «AI dublyaj» tugmalari bo‘ladi. Dublyaj uchun avval subtitr yaratish, yuklash yoki ommaga chiqarish shart bo‘lmaydi. Bir xil manbaning tekshirilgan vaqtli matnidan ikkala funksiya foydalana oladi.

1. **AI subtitr.** Manba ovozini, nutq tilini («Avtomatik» yoki qo‘lda) va natija tilini («Asl tilda» yoki tarjima) tanlash. Vaqt, matn va satrlarni tahrirlash, yonidagi videoni tinglash, SRT yoki WebVTT yuklab olish. «Nashr qilish» yangi, nomi alohida yo‘lak yaratadi. Qo‘lda qo‘shilgan va rasmli subtitrlar saqlanadi.
2. **AI dublyaj.** Manba audio yoki vaqtli matn, maqsad til, rejim va ovoz tanlash. «Avtomatik» har bir so‘zlovchiga barqaror ovoz moslaydi. Istasa egasi bitta qahramonni tinglab, ovozini barcha tegishli replikalarda o‘zgartiradi. «O‘tkazib yuborish» hisoblash boshlamaydi. «To‘liq» barcha dialoglarni qayta ovozlashtiradi va bir xil tilda qayta yaratishdan oldin tasdiq oladi.
3. **30 soniyalik namuna ixtiyoriy.** Egasi istalgan sahnani tanlaydi yoki darhol to‘liq ishni boshlaydi. Qisqa videoda mavjud qism olinadi. Namuna egasigagina ochiladi, playerga chiqmaydi. Namuna paytida filmning qolgan qismini generatsiya qilmaslik kerak. Keyingi to‘liq tahlil ovoz mosligini o‘zgartirsa, buni ko‘rsating.
4. **Natija.** «Navbatda», «Ishlanmoqda», «Tekshirish kerak», «Tayyor» va tushunarli xato sababi. Bajarilgan daqiqalar, hisoblash qurilmasi, bekor qilish, davom ettirish va qayta urinish ko‘rinadi. Natijani tasdiqlashgacha tomoshabinga oldingi nusxa xizmat qiladi. AI yaratgan yo‘lak aniq belgilanadi.
5. **Sozlamalar.** Subtitr va dublyaj uchun alohida standart tillar, har bir videoda almashtirish, bir necha tilga alohida topshiriq, quvvat va disk chegarasi, qurilma, model hamda yangilash tanlovi. Tanlangan til sozlamasi o‘zi ish boshlamaydi. Yuklashdan keyin avtomatik boshlash alohida va dastlab o‘chiq. Playerning boshlang‘ich ovozi foydalanuvchi tanlovisiz o‘zgarmaydi.

[Paneldagi mavjud muharrirlar](../app/static/panel.js#L867-L920) hamda [playerning til tanlovi](../app/static/player.js#L628-L650) saqlanadi. Interfeys matnlarini loyihaning [olti tilli tarjima tizimi](../app/i18n.py#L1-L17) orqali berish kerak. Panel tili, manba tili va natija tili mustaqil.

## Tillar

Avval **alohida to‘liq ovoz yo‘laklari** va **bitta yo‘lak ichida til almashishi**ni ajrating. Til yorlig‘i dastlabki ishora. [`uzb` va `uz`](../app/langs.py#L1-L7) bitta tilga moslanadi. Yozuv turi, qahramon va til alohida saqlanadi. Faqat kirish qismini tinglab butun filmni o‘zbekcha deb bo‘lmaydi.

| Manba va tanlov | «Avtomatik» natijasi |
|---|---|
| Film to‘liq o‘zbekcha, tanlov o‘zbekcha | Dublyajni takrorlamaydi. O‘zbekcha subtitr yaratish mumkin. |
| Ruscha va tayyor to‘liq o‘zbekcha yo‘laklar bor | Mavjud o‘zbekcha yo‘lakni ko‘rsatadi. Yashirin yo‘lak o‘zi ochilmaydi. Sharhlovchi yoki audiotasvir yo‘lagi oddiy dublyaj o‘rnida hisoblanmaydi. |
| Bitta yo‘lakda o‘zbekcha → ruscha → o‘zbekcha | Yangi to‘liq uzunlikdagi audio ichida faqat ruscha dialog tarjima qilinadi va ovozlashtiriladi. O‘zbekcha qismlar va pauzalar joyida qoladi. |
| Maqsad tilida to‘liq yo‘lak yo‘q | Tanlangan manbadan har bir til uchun alohida natija. Ikkita muqobil yo‘lakdan jumlalar o‘zicha aralashtirilmaydi. |
| Bir vaqtda ikki kishi gapiradi, yorliq nutqqa zid, qisqa yoki noaniq replika | Asl bo‘lakni saqlaydi, vaqtni belgilaydi, egasi tinglab tilni yoki «Aslicha qolsin»ni tanlaydi. Majburiy tekshiruv tugaguncha avtomatik nashr yo‘q. |
| Nutq yo‘q yoki faqat musiqa bor | Matn o‘ylab topilmaydi. «Nutq topilmadi» holati yoki egasi bergan vaqtli matndan ovoz yaratish tanlovi. |
| Xuddi shu so‘rov qaytarildi | Mavjud ish yoki natijaga havola. «Qayta yaratish» yangi qoralama ochadi, avvalgi natija saqlanadi. |

Masalan, 90 daqiqalik filmda faqat 15–18 va 45–48-daqiqalar chet tilida bo‘lsa, **6 daqiqa oraliqdagi dialoglargina** o‘giriladi. Tilni topish uchun 90 daqiqa tekshirilishi, yakuniy audio ham 90 daqiqa bo‘lishi kerak. Bu jami hisoblash 15 marta tezlashishini anglatmaydi.

## Jarayon

1. **Manba.** Tayyor VOD uchun video ID, media versiyasi, tanlangan yo‘lak raqami va manba izini qayd eting. Asl fayl o‘chirilgan bo‘lsa, audio saqlangan HLS nusxasidan oling. [`worker.sound_of`](../app/worker.py#L1023-L1032) eng kichik raqamni oladi. Bu yerda aynan egasi tanlagan yo‘lak zarur. [Panelda pleylist qolib, segmentlar node’da bo‘lishi mumkin](../app/cluster.py#L388-L409). Segmentlar mavjudligini tekshiring.
2. **Vaqtli matn.** Mos SRT, ASS yoki VTT bo‘lsa, egasiga uni ishlatishni taklif qiling. Tasdiqlangan tahrirni ustun qo‘ying. Rasmli subtitr bo‘lsa, ovozdan tanish yo‘lini taklif qiling. Kerak bo‘lganda nutqli bo‘laklarni ajratib, tanish uchun 16 kHz mono nusxa oling. Yakuniy ovoz uchun to‘liq sifatli manbani saqlang. Har bir replikada boshlanish va tugash vaqti, til, so‘zlovchi, matn, ishonch va qo‘lda kiritilgan tuzatish bo‘lsin.
3. **Tarjima.** Nutqni tanish va maqsad tiliga tarjima alohida bosqichlar. Whisper’ning ichki tarjimasi ingliz tiliga mo‘ljallangan. Ismlar, sonlar, inkorlar, murojaat uslubi va oldingi jumlalarni hisobga oling. Subtitr uchun o‘qish tezligini, ovoz uchun esa replika vaqtini tekshiring. Mos kelmagan jumlani qisqartirish yoki tahrirlashga qaytaring. Keyingi jumlani surib yubormang.
4. **Ovoz.** Kim qachon gapirganini aniqlash uchun so‘zlovchilarni ajrating. So‘zlovchi belgisi qahramonning haqiqiy ismini anglatmaydi. Egasi guruhlarni birlashtira yoki ajrata olsin. Avval litsenziyalangan sun’iy ovozlardan mos tembr, ohang, pauza va tezlikni tanlang. Muayyan odam ovozini takrorlash faqat huquq va rozilik tasdiqlanganida ochiladi. Ruxsatsiz vaziyatda mustaqil ovoz ishlatiladi.
5. **Ovoz aralashmasi.** Imkon bo‘lsa dialogsiz musiqa va effektlar yo‘lagidan foydalaning. Aks holda mahalliy ajratishni sinang. Faqat tanlangan joyda asl nutqni yangi ovozga almashtiring, fonni ikki marta qo‘shmang. Asl nutq eshitilib qolsa, fon buzilsa yoki ovozlar ustma-ust tushsa, natijani tekshiruvga qaytaring. Fonni pasaytirib ustidan o‘qish alohida tanlanadigan rejim bo‘lsin.
6. **Qayta ishlatish.** Manba va model versiyalari mos bo‘lsa, ikki generator bitta tahlildan foydalansin. Bitta satr tahriri faqat unga bog‘liq tarjima, nutq va aralashmani yangilasin. Qo‘lda tuzatilgan satrlar himoyalansin. Namuna, qoralama va nashr etilgan nusxa alohida saqlansin.

## Serverlar

**2 vCPU, 4 GB RAM, GPU yo‘q.** GigaAM uchun bir vaqtda bitta ishni sinang. [Ikki yadroda bitta oqim](https://github.com/okebrat/Tasma/blob/40784b7ec183b7b6625883bffd3ced0226948b1e/app/ai.py#L191-L194) tanlanishini haqiqiy server chegaralarida tekshiring. Avvalgi Tiny va Base raqamlari faqat taqqoslash uchun. Hisoblashni veb so‘rovdan ajrating. Video tayyorlash vaqtida AI ishini navbatda kutdiring. Efir va yozuvni ustun qo‘ying. Bo‘sh RAM yoki disk yetmasa yangi bo‘lakni boshlamang. AI xotira chegarasiga yetsa faqat shu ish to‘xtasin. Uzoq filmni bo‘lib ishlang, chegara atrofidagi takroriy so‘zlarni birlashtiring va asl vaqtni tiklang.

**Og‘ir ishlar.** Egasi ulangan kompyuter yoki alohida AI server navbatdan ish oladi. Oddiy tarqatuvchi node’ga model o‘rnatish shart bo‘lmaydi. 8 yadro, 32 GB RAM, 12–16 GB videoxotira va 100 GB bo‘sh SSD sinab ko‘riladigan konfiguratsiya. Bu kafolatlangan minimum yoki xarid talabi emas. Birinchi sinovda modellarni ketma-ket yuklab, eng yuqori RAM, videoxotira, disk va vaqtni yozing.

**Taklif etiladigan boshqaruv tartibi**

- Panel yagona navbatni yuritadi. Kalit tarkibiga video va versiya, manba yo‘lagi, vazifa turi, til, rejim, namuna oralig‘i, tahrir raqami, ovoz sozlamalari va model versiyalari kiradi. Ikkinchi bosish birinchi topshiriqni qaytaradi. Namuna to‘liq natija o‘rniga tushmaydi.
- Vazifa holati va oxirgi muvaffaqiyatli bo‘lak bazaga qisqa tranzaksiyada yoziladi. Ishchi vaqtincha vazifani oladi va faol ekanini bildiradi. Aloqa uzilgach navbat davom ettiriladi. Eskirgan ishchining natijasi, bekor qilingan yoki manbasi almashtirilgan ish nashrga o‘tmaydi. Qayta urinishlar cheklangan, xato sababi panelda ko‘rinadi.
- Faqat panel egasi [mavjud sessiya va `X-Panel` talablari](../app/app.py#L105-L118) bilan vazifa yaratadi, tasdiqlaydi yoki modelni o‘zgartiradi. Tomoshabin havolasi bunday huquq bermaydi. Ishchi panelga o‘zi himoyalangan ulanish ochadi, bir martalik ulash kodi bilan ro‘yxatdan o‘tadi. Egasi har bir qurilma ruxsatini alohida bekor qila olsin. Unga faqat vazifaga tegishli va muddati cheklangan material beriladi.
- Hisoblash mahalliy rejimda tashqi AI API, pullik zaxira xizmati yoki telemetriyasiz ishlasin. Alohida qurilma tanlansa, egasi unga qaysi material yuborilishini oldindan ko‘radi. Odatda faqat audio va kerakli matn yetadi. Jurnallarda xom matn, ovoz namunasi, maxfiy kalit va vaqtinchalik URL bo‘lmasin.
- Vaqtinchalik fayllar uchun hajm va saqlash muddati belgilang. Hisobga model, nusxa, ochilgan audio, qoralama va yangilash davridagi ikki versiya kiradi. 90 daqiqalik 48 kHz, 16 bitli stereo PCM taxminan 1,04 GB. [Tasma uchun 1 GiB disk zaxirasi](../app/common.py#L35) saqlansin. O‘chirish, bekor qilish va saqlash muddati tugashi bilan keraksiz izlar ham tozalansin. Tasdiqlangan fayllar alohida himoyalansin.

## Nashr

**Subtitr.** [`subs.parse` va `subs.dump`](../app/subs.py#L65-L136), [qo‘shish](../app/app.py#L614-L660) va [himoyalangan VTT ijrosi](../app/app.py#L701-L719) bilan bir xil formatni tuting. 5 MiB va 30 000 yozuv chegaralarini oldindan tekshiring. Ortiqcha satr jim yo‘qolmasin. Takrorlar, manfiy yoki teskari vaqt, ortiqcha formatlash, UTF-8 va qo‘lda berilgan vaqt siljishini tekshiring. Siljish bir marta qo‘llanadi. Tasdiqlanganda yangi ID hamda versiya bilan saqlansin. VTT paneldan beriladi, videoni va node nusxalarini qayta tayyorlash shart emas.

**Dublyaj.** [`edit_audio`](../app/app.py#L523-L551) mavjud yo‘laklarning nomi, ko‘rinishi, tartibi va boshlang‘ich tanlovini yangilaydi. Yangi fayllarni joylash uchun alohida nashr amali kerak.

1. Yangi audio qoralamasini asosiy media katalogidan tashqarida tayyorlang. [Joriy kodlovchi](../app/worker.py#L528-L549) bilan mos AAC stereo, 48 kHz, boshlang‘ich mo‘ljal 160 kbit/s. [7.1 nusxalar](../app/worker.py#L232-L237) va mavjud raqamlar bilan to‘qnashmasin. Asl 5.1 va 7.1 yo‘laklarga tegmang. Haqiqiy vaqt belgilarini, boshlang‘ich siljish, davomiylik, segmentlar, bosh, o‘rta va oxirni tekshiring.
2. [Bitreyt va hajm](../app/worker.py#L800-L824), audio ro‘yxati, `hls_size`, [`files.json`](../app/common.py#L488-L496), [`master.m3u8` va mavjud bo‘lsa `hevc.m3u8`](../app/common.py#L401-L410) bir nashrga tegishli bo‘lsin. 1080p va 480p bitta yangi audio guruhini ko‘rsatsin. Tasvirni qayta kodlamang. Yangi til uchun 90 daqiqada taxminan 108 MB sof AAC kerak bo‘ladi. HLS va serverdagi qo‘shimcha nusxalar bundan tashqari.
3. **Node bo‘yicha hal qiluvchi nuqta.** [`cluster.rev`](../app/cluster.py#L43-L45) o‘zgarishining o‘zi yetmaydi. [`node.fetch_one`](../app/node.py#L140-L182) bir xil `version`da faqat ro‘yxatni yangilashi mumkin. Dastlab yangi media versiyasini to‘liq tayyorlash, kerakli nusxalarni tekshirish va yangi so‘rovlarni faqat tayyor manbalarga yo‘naltirishni sinang. Panelda segmentlar bo‘lmasa oldin sog‘lom to‘liq nusxa egasini aniqlang. Boshlashdan oldin ehtimoliy tarmoq sarfi va kerakli disk joyini ko‘rsating.
4. **Xavfsiz almashtirish.** Video bo‘yicha nashrni ketma-ket bajaring. Yakunlashdan oldin manba versiyasi, oxirgi tahrir va ruxsatni qayta tekshiring. Eski va yangi fayllarni nashr tugaguncha alohida saqlang. Fayl almashtirish va SQLite yozuvlari orasida jarayon uzilishi uchun tiklash jurnali kerak. Yangi nusxa tekshiruvdan o‘tmaguncha eski pleylist amalda qolsin. Xatoda eski ishlaydigan holatga qayting. Faol ijro va avval berilgan havolalar uchun eski resursni muddatidan oldin tozalamang.
5. **Keyingi optimallashtirish.** Faqat yangi audio va o‘zgargan ro‘yxatlarni uzatish uchun manifest, fayl butunligi, tayyorlik tasdig‘i va eski node bilan moslikni alohida loyihalang. Qayta kodlamaslik tarmoqdan qayta ko‘chirmaslikni kafolatlamaydi.
6. **P2P va kesh.** [1.32.0](https://github.com/okebrat/Tasma/blob/111ad0435e732e893133bdab4dedb6c143dcd2c8/app/p2p.py#L28-L57) va [1.33.0](https://github.com/okebrat/Tasma/blob/b43654d535e24619b42dda64b1d3b6272a84adb4/app/p2p.py#L29-L58) alohida tekshirilsin. Yangi xona va nazorat yig‘indilari media versiyasiga mos bo‘lsin. Yig‘indi hali yo‘q paytda oddiy HLS ishlasin. Faqat nom yoki tartib o‘zgarsa, ro‘yxatning o‘zini yangilash yetarli. Manba qayta kodlansa nashr etilgan AI ovozi yo‘qolmasin, vaqti mos kelmasa qayta tekshiruvga tushsin.

## Modellar

Birinchi relizning subtitr modeli tanlangan. Tarjima va ovoz uchun quyidagilar sinov nomzodlari. Til ro‘yxatida borligi, bepul yuklanishi, tijoriy foydalanish va qayta tarqatish huquqi alohida tekshiriladi.

| Amal | Mahalliy nomzod | Chegara va tekshiruv |
|---|---|---|
| Birinchi subtitr modeli | [GigaAM Multilingual v2, 4 bit](https://github.com/okebrat/Tasma/blob/40784b7ec183b7b6625883bffd3ced0226948b1e/app/aiset.py#L55-L74) | Toza nutqdagi o‘lchovlar haqiqiy film sifati uchun yetarli emas. [O‘rnatish hajmini tekshirish](#subtitr-prototipi). |
| Dastlabki tezlik tajribasi | [whisper.cpp](https://github.com/ggml-org/whisper.cpp) Tiny yoki Base, ko‘p tilli versiya | `.en` fayllarini o‘zbekchaga tanlamang. [Whisper tarjimasi](https://github.com/openai/whisper#command-line-usage) o‘zbekchaga tarjima vazifasini bajarmaydi. |
| Tarjima | [Qwen3 tillari](https://github.com/QwenLM/qwenlm.github.io/blob/main/content/blog/qwen3/index.md#L110-L120) | Ro‘yxatda Northern Uzbek bor. Ruscha va inglizchadan o‘zbekchaga ma’no, ism, son va shevalarni alohida baholang. Natijada begona izoh yoki yo‘q jumla paydo bo‘lmasin. |
| So‘zlovchilarni ajratish | [pyannote.audio Community-1](https://github.com/pyannote/pyannote-audio#community-1-open-source-speaker-diarization) | Birinchi olishga shartlarni qabul qilish va kirish tokeni talab qilinishi mumkin. Egasi roziligisiz yuklamang. Mahalliy nusxa va o‘chirilgan telemetriya bilan tekshiring. |
| Matndan ovoz olish | [OmniVoice tillari](https://github.com/k2-fsa/OmniVoice/blob/master/docs/languages.md#L614) va [cheklovlar](https://github.com/k2-fsa/OmniVoice/blob/master/README.md#L192-L221) | `uz` va `uzn` bor. Boshqa tildagi ovoz aksenti saqlanishi mumkin. Ovoz tavsifiga asoslangan tanlov asosan xitoycha va inglizcha materialda o‘rgatilgan. O‘zbekchada hissiyot va ovoz izchilligi alohida sinaladi. |
| Dialogni fon va effektlardan ajratish | [BandIt](https://github.com/kwatcharasupat/bandit#for-inference) | Og‘irlik fayllari va sozlama bir-biriga mos bo‘lsin. Shovqin, birga gapirish va fon yo‘qolishini tinglab tekshiring. |

## Yangilash

**Muddat.** Birinchi bosqichda tasdiqlangan versiya o‘rnatiladi. Quyidagi katalog va avtomatik yangilash tartibi 5-bosqich uchun taklif.

**Bepul foydalanish talabi.** Ish vaqtida majburiy obuna, tashqi generatsiya API yoki pullik xizmatga avtomatik o‘tish bo‘lmaydi. Qurilma, saqlash joyi, elektr va internet xarajati qoladi. Yangi model bepul chiqishi yoki tijoriy foydalanishga ochiq bo‘lishi oldindan kafolatlanmaydi.

1. **«Sozlamalar → AI modellari».** Har vazifa uchun o‘rnatilgan va taklif etilgan versiya, qo‘llanadigan tillar, hajm, talab etiladigan RAM va videoxotira, qurilma, manba, litsenziya havolasi, o‘zgarishlar va oxirgi sinov natijasi ko‘rsatiladi. «Tekshirish», «O‘rnatish», «Sinash», «Ortga qaytarish» va «Olib tashlash» alohida amallar.
2. **Tasmadan mustaqil versiya.** Panel boshqariladigan katalogdan mos relizni tekshiradi. Katalogda aniq model, vazifa, o‘zgarmas versiya, ishga tushiruvchi dastur va Tasma bilan moslik, bog‘liqliklar, har fayl hajmi va SHA-256 qiymati bo‘ladi. Model, vaznlar, ovoz to‘plami va qo‘shimcha komponentlar huquqi alohida qayd qilinadi. Litsenziya noaniq bo‘lsa avtomatik o‘rnatilmaydi.
3. **Yangisini tekshirish va faollashtirish mustaqil.** Odatiy holatda egasi taklifni ko‘rib o‘rnatadi. Mos, bepul va oldindan tasdiqlangan versiyalarni bo‘sh vaqtda avtomatik o‘rnatish ixtiyoriy. Yangi shart, pullik versiya, boshqa model oilasi yoki ortgan resurs talabi bo‘lsa sababini ko‘rsating. Eski versiya ruxsatli va xavfsiz bo‘lsa saqlanadi. Aks holda o‘sha vazifani to‘xtatib, bepul muqobil taklif qilinadi.
4. **Internetsiz ishlash.** Birinchi yuklashdan oldin hajm va manbani ko‘rsating. Imzolangan paketni oflayn olib kirish ham mumkin bo‘lsin. Tokenizator, lug‘at, ovoz va yordamchi fayllar ro‘yxati to‘liq tekshirilsin. Internet yopiq rejimda tekshirish, yuklash va telemetriya o‘chadi. Yetishmayotgan komponent aniq nomlanadi. Kontent yangilash xizmatiga chiqmaydi.
5. **Tekshirish.** Ishonchli kalit bilan imzolangan katalog, ruxsatli manba, fayl o‘lchami, nazorat yig‘indisi, disk zaxirasi va formatini tekshiring. Noma’lum kodni ishga tushirmang. Faol nusxaga tegmasdan, alohida katalog va cheklangan jarayonda kichik mahalliy namunani bajaring. O‘zbekcha sifat, vaqt va xotirani tasdiqlangan oldingi versiya bilan solishtiring.
6. **Almashtirish va qaytish.** Ish boshlanganida uning model versiyalari qayd qilinadi. U tugaguncha kerakli fayllar saqlanadi. Tekshiruv muvaffaqiyatli bo‘lsa yangi ishlar uchun faol versiya bir qadamda o‘zgaradi. Yuklash yarim yo‘lda uzilsa, disk to‘lsa, tekshiruv yiqilsa yoki xizmat qayta ishga tushsa avvalgi sog‘lom versiya qoladi. Yangi versiyada xato chiqsa oldingisiga qaytish va avtomatik takrorlashni to‘xtatish mumkin.
7. **Saqlanish.** Ishlatilayotgan yoki qaytish uchun zarur nusxani o‘chirib bo‘lmaydi. Model o‘chirilsa ham nashr etilgan VTT, AAC va qo‘lda tahrirlar ishlayveradi. Qayta generatsiya faqat egasining alohida buyrug‘i bilan. Tasma yangilanishi, server ko‘chishi va zaxiradan tiklashda sozlama, faol versiya va ish tarixi yo‘qolmasin. Yetishmagan model sababli oddiy player to‘xtamasin.

## Dalillar

### Mahalliy AI sinovi

**2027-01-02.** [Claude so‘ragan qo‘shimcha sinovlar](https://github.com/okebrat/Tasma/pull/1#issuecomment-8286412456) va ovoz tajribasi [`79938a9`](https://github.com/okebrat/Tasma/commit/79938a9afcf6eb03d0c9735109aea50a935fbfa0) da bajarildi. `main` hali [1.35.1](https://github.com/okebrat/Tasma/commit/2a9e486e9790609f2ecbfde0e8149fe5a985ac5d). Quyidagi natijalar shu sanagacha bo‘lgan [eski prototip](#subtitr-prototipi) va [pleyer](#ovoz-uzilishi) qaydlarini to‘ldiradi.

**Rejaga olingan takliflar.** Har qism va har til uchun oldindan bitta ovoz tayyorlash, kadrni qayta kodlamay alohida AAC yo‘lagi saqlash, navbatda avval tanlangan qismlarni ishlash, tinglab tasdiqlash va xatoda asl ovozga qaytish [A22–A24 ga kiritilgan](#dublyaj-navbati-va-ijro). Vaqtinchalik WAV fayli qayta boshlashga kerak bo‘lmay qolgach tozalanadi. Tayyor yo‘lakda AI qayta ishlamaydi. Disk va tarmoq baribir band bo‘ladi. 45 daqiqaga [o‘lchangan oraliq](#audio-hajmi) kodek, bitreyt va fonga bog‘liq. Joriy 160 kbit/s stereo sozlamasida bir nusxa 54,17–60,73 MB bo‘lgan.

#### Ovoz tajribasini qabul qilish

[Avvalgi ishda](https://github.com/okebrat/Tasma/actions/runs/53171564840/job/164654684176) ikkala model ham 40 tadan jumla yaratgan. Keyingi [lotin va kirill tajribasida](https://github.com/okebrat/Tasma/actions/runs/53172199112/job/164656693949) uchta yuklash vaqt chegarasidan oshgan. [Skript](https://github.com/okebrat/Tasma/blob/79938a9afcf6eb03d0c9735109aea50a935fbfa0/tests/ai_probe/dub.py#L88-L96) har safar davom etgan. [WAV fayllarini yig‘ish](https://github.com/okebrat/Tasma/blob/79938a9afcf6eb03d0c9735109aea50a935fbfa0/.github/workflows/ai-probe.yml#L34-L35) hech narsa topmaganda ogohlantirgan. Shu sabab GitHub ishga `success` qo‘ygan. Bu ishda talaffuzni baholash uchun ma’lumot yo‘q.

**Mustaqil qayta sinov.** [`tts136.py`](tts136.py) o‘zgarmagan `dub.py` ga yuklash paytida oldindan olingan [Silero paketlari](https://github.com/snakers4/silero-models/blob/master/models.yml) va [FLEURS](https://huggingface.co/datasets/google/fleurs) matnlarini berdi. Ikkala paketning SHA-256 qiymati tekshirildi. Ovoz yaratish va qayta tanish haqiqiy modellar bilan tashqi tarmoqsiz bajarildi. Bitta `uzb_saida` ovozi, 48 kHz, 2 oqim, PyTorch 2.8.0 CPU, sherpa-onnx 2.0.4 va GigaAM Multilingual v2 (4 bit). Har safar bir xil 40 ta o‘zbekcha jumla ishlatildi. Uch guruhda jami 120 ta o‘qish bor.

| Yozuv va Silero modeli | Ovozli jumla | Ovoz davomiyligi | Faqat sintez | Qayta tanishda WER |
|---|---:|---:|---:|---:|
| Kirill, `v5_cis_base_nostress` | 40/40 | 416 s | 21,3 s | 7,6% |
| Kirill, `v5_cis_base` va avtomatik qo‘yilgan taxminiy urg‘u | 40/40 | 413 s | 23,3 s | 5,7% |
| Lotin, `v5_cis_base_nostress` | 40/40 | 430 s | 23,7 s | 31,5% |

WER asl matnga qaytishda almashgan, qo‘shilgan va tushgan so‘zlarning etalon so‘zlarga nisbatidir. Sintez va qayta tanishdagi xatolar birga kiradi. Oldingi ishdagi 60,5% va 62,6% boshqa matn tayyorlash va taqqoslash qoidalari bilan olingan. Yuqoridagi jadval ichidagi bir xil model va turli yozuvlarni taqqoslash to‘g‘riroq. Sinov raqamlarni olib tashlaydi. Film, shovqin, bir nechta ovoz, ma’no, hissiyot va lab harakati baholanmadi.

**Tajriba skriptidagi ikki xato tasdiqlandi.** Uchala yuklashga sun’iy vaqt xatosi berilganda 0 ta fayl bilan muvaffaqiyatli tugadi. Haqiqiy modellar bilan 12 marta yozdi, papkada 8 ta WAV qoldi. `nostress` lotincha namunalari shu modelning kirillcha to‘rtta namunasini bosib ketdi. Uchala guruh qayta tanishdan o‘tgan, shuning uchun hisoblangan WER saqlanadi. Taqqoslab tinglash to‘plami chala. [Ikkala nazorat testi](tts136.py#L119-L149) bu xatolarda kod 1 bilan tugadi.

**Tanlov.** Hozircha sintez uchun matnning alohida kirillcha nusxasini sinash ma’qul. Egasining lotincha tahriri va eksporti o‘z yozuvida qolsin. Ikkinchi qatorda model ham, urg‘u ham o‘zgargan. 5,7% ga qaysi biri sabab bo‘lganini bu tajriba ajratmaydi. [Silero hujjatida](https://github.com/snakers4/silero-models/blob/master/README.md#L138-L166) sinalgan ikkala CIS Base modeli uchun bitta o‘zbekcha ovoz va [MIT litsenziyasi](https://github.com/snakers4/silero-models/blob/master/LICENSE_CIS) berilgan. Nusxa bilan litsenziya va mualliflik yozuvini saqlash kerak. Boshqa modellarni alohida ko‘rib chiqing. Bir ovoz qahramonlarga turli tembr va ohang tanlash imkonini isbotlamaydi.

**Claude uchun qabul mezoni.**

1. Har bir kutilgan model, ovoz va yozuv qatori uchun yuklash, yaratilgan va tanilgan jumlalar, davomiylik va WAV sonini qayd etish. Model ochilmasa, qolgan guruhlarni tugatish mumkin. Majburiy guruh yetishmasa yakuniy taqqoslash muvaffaqiyatsiz bo‘lsin. Nol jumlaga sifat bali berilmasin.
2. [Fayl nomida](https://github.com/okebrat/Tasma/blob/79938a9afcf6eb03d0c9735109aea50a935fbfa0/tests/ai_probe/dub.py#L118-L121) model, ovoz, yozuv va jumla ID si bo‘lsin. Har guruhdan to‘rttadan o‘qiladigan, bo‘sh bo‘lmagan 48 kHz WAV kutiladi. Uch guruhda jami 12 xil fayl. `if-no-files-found: error` nol fayl holatini ushlaydi. Qisman natija uchun to‘liq ro‘yxat ham tekshirilsin.
3. Eng yaxshi nomzodni [o‘zbek tilida so‘zlashuvchilar bilan](#ozbekcha-sifatni-baholash) ko‘r-ko‘rona taqqoslash. Alohida ismlar, sonlar, o‘zbekcha tutuq belgilari, tez va hissiy gaplarni kiriting. Model va ovozning foydalanish shartlarini tarqatishdan oldin alohida tekshiring.

#### Tarjima o‘lchovi

[2 oqim](https://github.com/okebrat/Tasma/actions/runs/53171564840/job/164654684317) va [4 oqim](https://github.com/okebrat/Tasma/actions/runs/53171564840/job/164654684277) jurnallarida MADLAD-400 3B o‘zbekcha javoblari kirillda, etalonlar lotinda ko‘ringan. Har yo‘nalishdagi 40 ta jumladan faqat 8 jufti chop etilgan. Ikki jurnalda ham o‘sha juftlar bor. [`uz_scores.py`](uz_scores.py) bilan faqat shu juftlar qayta hisoblandi. Ikkala tomonda registr va apostroflar tenglashtirildi. So‘ng taxminiy lotin yozuviga o‘tkazildi.

| Yo‘nalish | GitHub, 40 ta, chrF++ | Ko‘rinadigan 8 ta, bir xil registr | O‘sha 8 ta, umumiy yozuv |
|---|---:|---:|---:|
| Inglizcha → o‘zbekcha | 1,9 | 1,98 | 40,77 |
| Ruscha → o‘zbekcha | 1,6 | 1,08 | 32,28 |

Yozuv farqi bahoni keskin pasaytirgan. Ayrim jumlalarda mavzu ham almashgan. To‘liq 40 juftni bir xil yozuvda qayta o‘lchab, noto‘g‘ri tarjima, ism, son va inkorni odam tekshirishi kerak. Ikki oqimdagi tajribada xotira cho‘qqisi taxminan 3,1 GiB bo‘lgan. 4 GB panelda tarjima, efir va video tayyorlashni birga ishga tushirishga bu natija asos bermaydi.

#### Mahalliy subtitr va ijro

**30 soniyali namuna.** [`preview136.py`](preview136.py) beshta yangi o‘zbekcha jumlani `uzb_saida` bilan o‘qitib, subtitrsiz HLS yaratdi. Bir yo‘lak stereo, boshqasi 5.1 va nutq faqat markaziy kanalda. Ikkinchi ovoz ikki soniya kech boshlanadi. Tasma har biridan beshtadan o‘zbekcha yozuv tayyorladi. Birinchisida 1,14–3,84 va 21,17–24,07 s, ikkinchisida 3,14–5,84 va 23,17–26,07 s. Beshta qatorning boshi ham, oxiri ham 2 s siljidi. Eksport qilingan SRT va WebVTT qayta o‘qilganda matnlar hamda millisoniyalar qoralamaga mos. Tasdiqlashdan oldin tomoshabinga yo‘lak qo‘shilmadi. Sinov bazasida faqat 5.1 dan tayyorlangan nusxa tasdiqlandi.

2 vCPU kvotali, 8 GiB chegarali muhitda GigaAM bitta oqim bilan ishladi. Ikki sinovda navbatdan tayyor qoralamagacha stereo uchun 15,45 va 18,02 s, 5.1 uchun 20,51 va 19,11 s ketdi. Sinov boshlagan alohida jarayonlar orasidagi eng yuqori RSS 840 MiB. Bu butun server sarfini ifodalamaydi. Birinchi o‘lchov vaqtida boshqa sinovlar ham bajarilgan. Ikki urinishdan 5.1 ga qancha qo‘shimcha vaqt ketishini yoki 4 GB serverdagi tezlikni aniqlab bo‘lmaydi. Sun’iy ovozni sinov dasturi yaratdi, Tasma subtitrni tayyorladi.

**A24.** [Ikki qismli sinovda](audio136.py) 5.1 AAC ovozning ikkinchi bo‘lagi ochilmaganda asosiy ovoz eshitildi. Keyingi qism oldindan tanlangan o‘zbekcha yo‘lak bilan boshlandi. [Ikki haqiqiy WebRTC pleyerda](linked136.py) ham ovoz almashdi. Ovoz sintezi bilan birga bajarilgan bitta sinovda 32,512-soniyada kutish qayd etildi, ijro davom etdi. Alohida takrorlaganda kutish kuzatilmadi. Sababi hali noma’lum. Android uchun faqat Chromium mobil profili ishlatildi. Haqiqiy Android, iPhone tizim pleyeri va 5.1 karnaylar sinalmadi.

**O‘rnatish.** [Zaxira manbadan olingan](ai_spare.py) 810 684 388 bayt paneldagi chegaradan 35 bayt kam. Fayllar o‘rnatilgach 805,22 MiB, kuzatilgan eng katta yig‘indi 820,44 MiB. Alohida 1 GiB zaxira ham kerak. Bu disk hisobi tayyor dublyaj hajmiga kirmaydi.

### Subtitr prototipi

**[Claude o‘lchovi](https://github.com/okebrat/Tasma/pull/1#issuecomment-8285129427).** Ikki yadro va 4 GB chegarada FLEURS to‘plamidan har tilga 50 ta jumla olingan. GigaAM Multilingual v2 ning 4 bitli nusxasida o‘zbekcha so‘z xatosi 6,9%, ruscha 3,5%, tezlik 4,7×, eng yuqori xotira 1 067 MB deb berilgan. Bu model o‘lchovi. Film, to‘liq o‘rnatish va efir bilan birga ishlash sharoitida natijalar farq qilishi mumkin.

**Astra qayta bajargan sinovlar.** [`40784b7` nusxasida](https://github.com/okebrat/Tasma/blob/40784b7ec183b7b6625883bffd3ced0226948b1e/tests/ai.py) sun’iy signal va nutqni tanish dasturi o‘rnini bosuvchi sinov kodi bilan 22/22 o‘tdi. Matn va vaqt 5/5, navbat 12/12, tanlangan panel amallari 5/5. Video tayyorlashga yo‘l berish, xotira va disk kamligida kutish, ishni davom ettirish va qoralamani tasdiqlash qamrab olindi. Haqiqiy model o‘rnatilmadi. Bu A01–A04 va boshqa mezonlarni yakuniy qabul qilish uchun yetarli emas.

Sinovni takrorlash uchun shu nusxada Flask va FFmpeg bilan quyidagi buyruqni bajaring.

```sh
python3 tests/ai.py Lines Queue Api.test_start Api.test_edit_and_show Api.test_empty Api.test_errors_in_the_panel_language Api.test_video_deleted -v
```

**Panel ko‘rsatadigan yuklash hajmi.** [Rozilik oynasi](https://github.com/okebrat/Tasma/blob/40784b7ec183b7b6625883bffd3ced0226948b1e/app/static/panel.js#L961-L970) oladigan [hajm](https://github.com/okebrat/Tasma/blob/40784b7ec183b7b6625883bffd3ced0226948b1e/app/aiset.py#L108-L111) birinchi manba bo‘yicha. [Fayl ro‘yxatidagi](https://github.com/okebrat/Tasma/blob/40784b7ec183b7b6625883bffd3ced0226948b1e/app/aiset.py#L55-L73) ikkinchi manba kattaroq. [Tekshiruv](ai_offer.py) faqat ro‘yxatdagi baytlarni jamlaydi. 8 ta Python va protsessor kombinatsiyasi taqlid qilindi. Python 3.12, x86-64 misolida `offer.size` qiymati 517 483 822 bayt. [Paneldagi yaxlitlash](https://github.com/okebrat/Tasma/blob/715c8ec7fc18fd7ded1157c361abaa5d634c4287/app/static/panel.js#L91) baytlarni 1 048 576 ga bo‘ladi va «494 MB» yozuvini beradi. Birinchi manbalar va dastur jami 480 783 662 bayt, oxirgi mavjud manbalar va dastur 810 684 388 bayt. Xuddi shu yaxlitlashda ikki yig‘indi 459 va 773 bo‘ladi. Har bir kombinatsiyada ikkinchi hisob `offer.size` dan **293 200 566 bayt** katta. Model fayllari yuklanmadi. Haqiqiy trafik, yuklashdagi takrorlar va diskdagi yakuniy hajm o‘lchanmadi.

`python3 tests/ai_offer.py /path/to/prototype/app` ni sinov tarmog‘idan ishga tushiring. `40784b7` uchun zaxira variantida chiqish kodi 1 kutiladi. Taklifimiz — tasdiqlashdan oldin ikki hajmni ko‘rsatish yoki kattaroq variantga o‘tishda egasidan alohida rozilik olish. [O‘rnatishdan oldingi bo‘sh joy hisobini](https://github.com/okebrat/Tasma/blob/40784b7ec183b7b6625883bffd3ced0226948b1e/app/aiset.py#L192-L208) ham tanlangan variantga moslab tekshirish kerak. Bu A23 dagi tayyor dublyaj hajmidan alohida masala. [Keyingi 1.36.0 sinov nusxasida](https://github.com/okebrat/Tasma/blob/715c8ec7fc18fd7ded1157c361abaa5d634c4287/app/aiset.py#L108-L111) ham `aiset.py` fayli bir xil. [Rozilik oynasi](https://github.com/okebrat/Tasma/blob/715c8ec7fc18fd7ded1157c361abaa5d634c4287/app/static/panel.js#L961-L970) yig‘indini ko‘rsatadi.

### Nutqni matnga aylantirish

Quyida oldingi Whisper tajribasi saqlangan. GigaAM uchun alohida o‘lchov kerak. Sinov egasining serveridan tashqarida, Intel Xeon Platinum 8573C muhitida o‘tkazildi. Umumiy CPU kvotasi 2 vCPU, muhit xotira chegarasi 8 GiB edi. GPU ishlatilmadi. `pywhispercpp 1.5.3` orqali [ko‘p tilli Tiny va Base](https://github.com/ggml-org/whisper.cpp/blob/master/models/README.md#L46-L49), tilni avtomatik aniqlash, oddiy ketma-ket dekodlash, tarjima o‘chiq. FFmpeg Flite yordamida yaratilgan ikki ovozli 152,515 soniya inglizcha suhbat, 16 kHz, mono PCM. Hisobga modelni yuklash ham kirdi.

| Model va oqim | O‘lchangan vaqt | Jarayonning eng yuqori RAM sarfi | Ikki vCPU jami quvvatidan | 90 daqiqaga chiziqli hisob |
|---|---|---|---|---|
| Tiny, 1 | 18,00 va 19,09 s | 269 MiB | 50% | 10,6–11,3 daqiqa |
| Base, 1 | 42,63 va 45,41 s | 359 MiB | 49,9–50% | 25,2–26,8 daqiqa |
| Base, 2 | 36,09 s, bir urinish | 359 MiB | 99% | 21,3 daqiqa |

Hisob usuli — sarflangan CPU soniyalarini ikki baravar o‘tgan vaqtga bo‘lish. 90 daqiqalik taxmin uchun o‘lchangan soniyalar 152,515 ga bo‘linib, 90 ga ko‘paytirildi. Base ikki oqimda butun panel quvvatini deyarli band qildi. Bitta oqim boshlang‘ich tanlov bo‘lsin.

**Chegara.** Bular faqat nutqni matnga aylantirish o‘lchovlari. 4 GB panelning umumiy xotirasi, o‘zbekcha kino aniqligi, tarjima, sintez, aralashtirish yoki to‘liq dublyaj vaqti bu jadvaldan kelib chiqmaydi. Tomoshabin soni va node tarmoq tezligidan panelning bo‘sh CPU quvvatini aniqlab bo‘lmaydi. Generatsiya bir marta bajariladi. Player odatda tanlangan bitta ovoz yo‘lagini oladi. Trafikka qo‘shimcha nusxalash va kesh ham ta’sir qiladi.

### Tasma bilan mahalliy moslik

- [Subtitr formati](../app/subs.py#L65-L76) tekshirildi. Tiny bergan 16 ta, Base bergan 29 ta vaqtli matn bo‘lagi `subs.dump → subs.parse` orqali boshlanishi, tugashi va matni saqlangan holda qaytdi. O‘zbek lotin va kirill yozuvidagi ikkita alohida sinov satri ham o‘tdi. Bu format sinovi o‘zbekcha ovozni tanish sifatini o‘lchamaydi.
- 13 soniyalik sun’iy tasvir va suhbatdan 1080p, 480p va `a0` tayyorlandi. Ikkinchi AAC yo‘lagi sifatida shu nutqning ovozi pasaytirilgan sinov nusxasi qo‘shildi. FFprobe 2 ta H.264 va 2 ta AAC oqimini ko‘rdi. FFmpeg ikkala ovozni xatosiz o‘qidi. Eski uchta katalogdagi **12/12 fayl** baytma-bayt o‘zgarmadi. Bu tajribada AI ovoz yaratilmagan.
- Bir xil fayllarda `p2p.count` 1.32.0 da `v1080, v480`, 1.33.0 da yana `a0, a1` yig‘indilarini berdi. Bu yerda faqat hisoblash funksiyasi tekshirildi.

### Node tajribasini takrorlash

1. Vaqtinchalik katalogda bitta audio yo‘lakli nusxa tayyorlang. Eski nusxani node katalogiga ko‘chirib, `copy.json` ga `version=1` va eski `cluster.rev` yozing.
2. Manbaga `a1/index.m3u8` va segmentlarni qo‘shing. `worker.measure`, `common.write_master` va `common.write_files` bilan ma’lumotlarni hisoblang. Panel javobi va fayl uzatishni mahalliy xotirada taqlid qiling. Tashqi tarmoq kerak emas.
3. [`Store.set_want` va `fetch_one`](../app/node.py#L95-L182) ni yangi `rev`, avval `version=1`, so‘ng `version=2` bilan ishga tushiring. Ro‘yxat, segmentlar, talab qilingan fayllar va asl nusxa bilan bayt tengligini alohida tekshiring.

| O‘zgarish | Mahalliy tajribada kuzatilgani |
|---|---|
| Faqat `rev` | Fayl olish so‘rovi 0 ta. Master yangi `a1` ga ishora qildi, lekin node doimiy nusxasida uning pleylisti yo‘q edi. |
| `version` ham o‘zgardi | 18 so‘rov, jumladan `files.json` va 17 fayl. 17/17 fayl manbaga teng. Avvaldan bor 12 fayl ham qayta olindi. |

**Talqin.** Bu hali qo‘shilmagan funksiyani loyihalashdagi cheklov. Ishlayotgan Tasma foydalanuvchisida ijro uzilgani haqida dalil yo‘q. Keshdan vaqtincha olish, haqiqiy tarmoq va faol tomoshabinlar bilan uzluksiz almashish ushbu tajribada tekshirilmagan.

### Audio hajmi

O‘lchovlar 1.32.0 da bajarildi. [Stereo qayta kodlash](../app/worker.py#L528-L549) sozlamasi 1.32.0 va 1.33.0 da bir xil, 160 kbit/s. 128 va 96 kbit/s faqat tajriba buyrug‘ida sinovdan o‘tdi. Har bir qatorda bitta 45 daqiqalik yo‘lak ikki xil fon bilan o‘lchandi. Oxirgi ustun har biri 45 daqiqalik 100 qism, 3 yangi til va har biridan bittadan nusxa uchun hisoblangan.

| AAC, kbit/s | Faqat nutq | Nutq va past stereo shovqin | 300 yo‘lak uchun taxmin |
|---:|---:|---:|---:|
| 160 | 54,17 MB | 60,73 MB | 16,25–18,22 GB |
| 128 | 43,22 MB | 48,39 MB | 12,97–14,52 GB |
| 96 | 33,83 MB | 36,07 MB | 10,15–10,82 GB |

**Usul.** FFmpeg 7.1.5 bilan 152,515 soniyalik sun’iy inglizcha nutq 2700 soniyagacha takrorlandi. Ikkinchi variantga ikki kanalda mustaqil pushti shovqin qo‘shildi. Har birida 48 kHz stereo AAC, 6 soniyalik HLS sozlamasi, 451 ta TS fayli va bitta audio pleylist bor. Fayllar baytlari yig‘ildi. MB va GB o‘nlik birliklarda. Jami hajm yaxlitlanmagan qiymatlardan hisoblandi.

**Talqin.** Qism davomiyligi daqiqalarda berilsa, tegishli 45 daqiqalik o‘lchovni `davomiylik / 45 × yangi tillar × jami nusxalar` ga ko‘paytirib, qismlar bo‘yicha jamlang. Turli bitreyt yoki nusxalar sonida har bir tilni alohida hisoblang. Ikki namuna haqiqiy filmlarning eng kichik va eng katta hajmini belgilamaydi. 128 kbit/s ikkala sinovda ham qariyb 20% joy tejadi. Sifat tinglab baholanmagan. Bitreytni o‘zgartirish masalasi ochiq.

Jadvalda video, subtitr, model, disk bloklari va vaqtinchalik fayllar yo‘q. Masalan, 45 daqiqalik 16 bitli xom audio 16 kHz mono uchun 86,4 MB, 48 kHz stereo uchun 518,4 MB oladi. [Node tajribasida](#node-tajribasini-takrorlash) eski fayllar ham ko‘chgan. To‘liq nashr uchun faqat yangi ovoz hajmiga tayanib bo‘lmaydi.

### Ovoz uzilishi

[Mahalliy ijro sinovi](audio132.py) Tasma [pleyerini](../app/static/player.js#L604-L648) Chromium 156 va hls.js 1.7.5 bilan tekshiradi. P2P o‘chiq. 24 soniyalik sun’iy H.264 video, ikki xil AAC signali, 6 soniyalik HLS bo‘laklari va bitta manba ishlatildi. Asl yo‘lak har doim mavjud. Uzilish holatlarida ikkinchi til oldindan tanlangan. Faqat jadvaldagi bitta resursga HTTP 404 qaytarildi.

| Holat | Mahalliy kuzatuv |
|---|---|
| Asl ovoz yoki oldindan tanlangan sog‘lom ikkinchi ovoz | Ikkala nazoratda ham ovoz va kadrlar ochildi, ijro 10 soniyadan o‘tdi. |
| Ikkinchi ovozning pleylisti yo‘q | Ijro boshlanmadi, internet aloqasi haqida umumiy xabar chiqdi. |
| Ikkinchi ovozning birinchi bo‘lagi yo‘q | Ijro boshlanmadi, xuddi shu xabar chiqdi. |
| Ikkinchi ovozning ikkinchi bo‘lagi yo‘q | Ijro taxminan 6-soniyada to‘xtadi. 65 soniya kuzatuv davomida avtomatik tiklanmadi. |

**Tasdiqlangan.** 1.32.0 va 1.33.0 ning har birida 2 ta nazorat o‘tdi, 3 ta uzilishda asl ovoz pleylistiga so‘rov bo‘lmadi. Ikkala versiyada ikkinchi bo‘lak yetishmaganda kuzatilgan eng katta ijro vaqti 5,995 s bo‘ldi. Qayta yuklash paytida joriy vaqt nolga tushishi mumkin, shu sabab test `time` bilan birga `maxTime` ni ham chiqaradi. 1.34.0 da pleyer fayli 1.33.0 bilan bir xil. Bu jadval uchun 1.34.0 da alohida ishga tushirilmadi.

**Qo‘lda almashtirish.** 1.32.0 dagi alohida tajribada ikkinchi bo‘lak yetishmaganda asl ovozni qo‘lda tanlash ijroni davom ettirdi. Birinchi bo‘lak yoki pleylist yo‘qligida umumiy xabar chiqqach, faqat tilni o‘zgartirish ijroni tiklamadi.

**Takrorlash.** Flask, Playwright, H.264/AAC qo‘llaydigan Chromium va FFmpeg kerak. `CHROME` ni brauzerga, `HLS_JS` ni `install.sh` dagi tekshiruvdan o‘tadigan mahalliy hls.js fayliga yo‘naltiring. `python3 tests/audio132.py -v` bilan ishga tushiring. So‘rovlar mahalliy muhitda ushlanadi. 1.32.0 va 1.33.0 da ikki nazorat o‘tadi, taklif qilingan avtomatik qaytishning uch holati bajarilmaydi. Test shu talabni tekshirayotgani uchun chiqish kodi 1 kutiladi.

**Ochiq.** Bu bitta talabning uch holati. Haqiqiy foydalanuvchida uzilish kuzatilgani yoki sabab aynan node yangilanishi ekanini tajriba isbotlamaydi. A24 da vaqtni saqlash, keyingi qismdagi til va muqobil manbalarni ham tekshirish kerak. Safari, Cast va ko‘p serverli ijro alohida sinov talab qiladi.

## Bosqichlar

Har bosqichni alohida ko‘rib chiqish mumkin. Avvalgi funksiyalar yangi model yoki qurilma bo‘lmasa ham ishlayverishi shart. Bosqichlar [Claude javobiga](#qarorlar) moslashtirildi.

| Navbat | Natija | Keyingi bosqichga o‘tish sharti |
|---|---|---|
| 0. Tayanch o‘lchov | 2 vCPU / 4 GB chegarali ajratilgan stend, AI o‘chiq nazorat, ruxsatli sinov audiosi | Oddiy yuklash, efir, yozuv va ijro vaqtlari yozildi. Qurilma va modelga ruxsatlar aniq. |
| 1. Mahalliy subtitr | Ixtiyoriy modul, GigaAM versiyasini tekshirib o‘rnatish, navbat, bir til, tahrir, VTT va SRT | Oflayn ishlaydi. Qayta boshlash va bekor qilish xavfsiz. Asl video o‘zgarmadi. |
| 2. Tillar va tashqi qurilma | Serial qismlariga ommaviy subtitr va navbat (A22), tilni bo‘laklab aniqlash, tarjima, vaqtli matn, egasining alohida ishchisi | Aralash til va takroriy so‘rovlar aniq ajratildi. Qurilma yo‘qolsa panel ishlaydi. |
| 3. Yopiq dublyaj namunasi | Avval bitta ruxsatli ovoz, so‘ng ko‘p so‘zlovchi, 30 soniyalik hamda to‘liq qoralama | Egasi matn, talaffuz, fon, vaqt va ovoz almashishini tekshira oladi. Ommaviy playerga chiqmaydi. |
| 4. Nashr | Disk hisobi (A23), yangi AAC, ikkinchi til, HLS, node, kesh va P2P. Avval lokal nusxa, keyin ko‘p server | Yangi va eski tomoshabinlarda ijro hamda asl ovozga qaytish (A24) sinalgan. Sinovdan o‘tgan tillar ochiladi. |
| 5. Kengaytirish | Model versiyalarini mustaqil yangilash, ixtiyoriy avtomatika, qisman ko‘chirish, serialga ommaviy dublyaj (A22) | Ommaviy ish uchun navbat va joy hisobi (A22–A23), bepul rejim, xatodan tiklash, versiyalar aralashmasligi, trafik va sifat tekshirildi. |

## Sinovlar

**Quyidagilar kelajakdagi qabul sinovlari.** [Mahalliy dalillar](#dalillar) ularning o‘rnini bosmaydi. Har natijada Tasma va model versiyasi, qurilma, manba davomiyligi, til, natija, sarflangan vaqt, eng katta RAM va videoxotira, vaqtinchalik disk hamda kuzatilgan xatoni yozing.

| ID | Vaziyat | Qabul mezoni |
|---|---|---|
| A01 | Yangi o‘rnatish, AI o‘chiq, internet yo‘q | Model yuklanmaydi, AI jarayoni ishga tushmaydi. Oddiy yuklash, ko‘rish, subtitr va audio boshqaruvi ishlaydi. |
| A02 | Subtitrsiz film, bitta manba tili | «AI subtitr» vaqtli tahrirlanadigan matn beradi. «AI dublyaj» mustaqil boshlanadi. Yashirin oraliq matn playerda paydo bo‘lmaydi. |
| A03 | SRT, ASS, VTT, rasmli subtitr, vaqt siljishi, o‘zbekcha ikki yozuv | Tasdiqlangan matn qayta tanilmaydi. Siljish ikki marta qo‘shilmaydi. VTT va SRT qayta ochiladi. Rasmli yo‘lak saqlanadi. |
| A04 | Bo‘sh, vaqt chegarasidan chiqqan yoki ortiqcha uzun matn. Tasdiqlash va bekor qilish | Xato ko‘rinadi, qisman satrlar jim chiqmaydi. Bekor qilingan qoralama va eski subtitrlar aralashmaydi. |
| A05 | O‘zbekcha film, standart til o‘zbekcha. Muqobil, yashirin yoki noto‘g‘ri belgilangan yo‘lak | To‘liq mos dublyaj takrorlanmaydi. Sharh sababli haqiqiy dialog o‘tkazib yuborilmaydi. Shu tilda subtitrga ruxsat bor. |
| A06 | O‘zbekcha, ruscha, o‘zbekcha sahnalar. Bitta jumlada ikki til yoki ikki so‘zlovchi | Faqat tasdiqlangan chet tilidagi replika almashadi. Qolgan nutq va pauzalar saqlanadi. Noaniq bo‘lak tinglash uchun belgilanadi. |
| A07 | Sukut, musiqa, shovqin va to‘liq qayta ovozlashtirish | Mavjud bo‘lmagan replikalar qo‘shilmaydi. To‘liq rejim tasdiq bilan ishlaydi. Asl yo‘lak qoladi. |
| A08 | Namuna, 30 soniyadan qisqa video, namunasiz to‘liq ish, bir necha til | Namuna chegaradan chiqmaydi. To‘liq video kesilmaydi. Har bir tilni alohida boshqarish mumkin. |
| A09 | 2 vCPU / 4 GB, GPU yo‘q. Bir vaqtda yuklash, kodlash, efir va yozuv | Yengil ish bir oqim bilan cheklangan. Video tayyorlash yoki resurs bosimida navbat kutadi. Xotira tugashi, yo‘qolgan yozuv yoki AI sababli ijro uzilishi kuzatilmaydi. |
| A10 | Bir so‘rovni ikki marta yuborish, jarayon qayta ishga tushishi, ishchi uzilishi | Bitta faol ish va bitta nashr. Oxirgi butun bo‘lakdan davom etadi. Muddati o‘tgan javob va kechikkan bekor qilish tekshiriladi. |
| A11 | Ish vaqtida manba o‘zgardi, o‘chirildi yoki tahrir yangilandi | Eski natija yangi videoga yozilmaydi. Qo‘lda tahrirlar saqlanadi. Vaqtinchalik material tozalanadi. |
| A12 | 1080p ↔ 480p, H.264 va HEVC, 5.1 yoki 7.1, asl va yangi ovoz | Bitta yangi yo‘lak ikkala sifatda ishlaydi. Tasvir segmentlari o‘zgarmaydi. Asl audio, tartib va tanlov saqlanadi. Boshi, o‘rtasi va oxirida siljish tekshiriladi. |
| A13 | Segmentlar faqat node’da, ikkinchi nusxa sekin, ulanish uzildi | Yangi ro‘yxat yetishmayotgan faylga olib bormaydi. Asl nusxa ishlaydi. Qayta ulanishdan keyin tanlangan til va barcha fayllar topiladi. |
| A14 | Kesh, P2P yoqilgan yoki o‘chiq, yangi va eski player, avval ochilgan sessiya | Xonalar va yig‘indilar mos. Eski bo‘lak yangi nomda berilmaydi. P2P tayyor bo‘lmasa HLS ishlaydi. Mobil brauzer, desktop va Cast alohida sinaladi. |
| A15 | Disk to‘lishi, fayl almashtirish hamda baza yozuvidan oldin va keyin uzilish | Qayta ishga tushgach eski yoki yangi butun nusxa ochiladi. Yetim fayl, yo‘qolgan asl nusxa, noto‘g‘ri bo‘sh joy hisobi qolmaydi. |
| A16 | Oflayn paket, o‘chirilgan tashqi tarmoq, himoyalangan sozlamalar | O‘rnatilgan model tarmoqsiz ishlaydi. Begona so‘rovlar ish boshlamaydi. Telemetriya, kontent va sirlar uchinchi tomonga chiqmaydi. |
| A17 | Pullik, litsenziyasi o‘zgargan, imzosi yoki hajmi mos kelmagan paket | Avtomatik yangilanmaydi. Sabab panelda ko‘rinadi, hech qanday pullik xizmatga o‘tilmaydi. |
| A18 | Ish ketayotganda yangilash, uzilgan yuklash, yangi versiya sinovdan o‘tmadi | Faol ish bir versiyada tugaydi. Xatoda oldingi sog‘lom versiya ishlaydi. Bir tugma bilan qaytarish tekshiriladi. |
| A19 | Model olib tashlandi, Tasma yangilandi yoki zaxiradan tiklandi | Nashr etilgan ovoz va matn saqlanadi. Oddiy ijro model talab qilmaydi. Tiklangan eski ish takroriy nashr yaratmaydi. |
| A20 | Qahramonlar almashishi, pichirlash, shovqin, ruxsat berilmagan ovoz | Ruxsatsiz ovoz nusxalanmaydi. So‘zlovchini tuzatish mumkin. Asl dialog ikkinchi marta eshitilmaydi. O‘zbekcha talaffuz va ohang baholanadi. |
| A21 | O‘zbekcha sifat va server sig‘imi, 90 daqiqalik material | Haqiqiy vaqt, RAM, disk, trafik va tinglovchi bahosi qayd qilinadi. Tekshirilmagan til yoki uskunaga natija umumlashtirilmaydi. |
| A22 | Qo‘lda belgilangan, mashhur va tayyor qismlar bir navbatda. Efir boshlanadi va tugaydi | Tanlangan ustuvorlik saqlanadi. Tayyor til qayta hisoblanmaydi. Yuklama oshganda ish xavfsiz kutadi va oxirgi tayyor bo‘lakdan davom etadi. |
| A23 | 100 qism, uch til, 1080p va 480p, bir va ikki nusxa. Bir serverda bo‘sh joy kam | Hisob ikki sifat uchun audioni takrorlamaydi. To‘liq ikkinchi nusxa audio hajmini ikki baravar oshiradi. Joy yetmasa eski nashrga tegilmaydi. Yakunda taxmin haqiqiy hajmga solishtiriladi. |
| A24 | Tanlangan ovoz pleylisti, birinchi yoki keyingi bo‘lagi ochilmaydi. Muqobil nusxa bor va yo‘q holatlar | Avval ishlaydigan shu til, keyin asl ovoz sinab ko‘riladi. Vaqt boshiga qaytmaydi. Ovoz va tasvir davom etadi, xabar chiqadi, keyingi qism tili saqlanadi. Hech bir yo‘lak ochilmasa cheksiz urinish bo‘lmaydi. |

### O‘zbekcha sifatni baholash

Taklif etilgan boshlang‘ich sinov uchun foydalanishga ruxsatli 24 ta qisqa sahnani tanlang. Oltitadan o‘zbekcha, ruscha, inglizcha va aralash tilli suhbat bo‘lsin. Toza nutq, shovqin, sukut, tez suhbat, ismlar, sonlar va ustma-ust gapirishni taqsimlang. So‘ng kamida bitta uzun videoda vaqt siljishi va navbatni tekshiring.

- Odam belgilagan matn va vaqtlarni saqlang. So‘z va belgi xatolarini til kesimida, o‘zbek lotin va kirill yozuvini alohida hisoblang. Qisman dublyajda noto‘g‘ri almashgan va o‘tkazib yuborilgan replikalarni sanang. Ishonch chegaralarini shu to‘plamga qarab tanlang, boshqa sahnalarda qayta tekshiring.
- O‘zbek tilida so‘zlashuvchi ikki baholovchi eski va yangi namunalarni model nomini bilmasdan tinglasin. Ma’no, talaffuz, qahramon izchilligi, ohang, fon va vaqtni 1–5 oralig‘ida alohida baholasin. Ism, son yoki inkor ma’nosini buzgan tarjima, ruxsatsiz ovoz, noto‘g‘ri almashtirilgan o‘zbekcha replika va tushib qolgan dialog tuzatilmaguncha tegishli namuna tasdiqlanmasin.
- Bir xil stend va materialda AI o‘chiq, bitta mahalliy vazifa va alohida ishchi holatlarini solishtiring. Har birini uch marta takrorlang. Player boshlanishi, qayta buferlash, panel javob vaqtining 95-persentili, yozuv davomiyligi, navbat, tarmoq va diskni o‘lchang. Tezlikni `ishlov soniyasi / material soniyasi` bilan ham yozing. Kunlik keladigan video soatlari va ishchining bo‘sh vaqtiga qarab navbat sig‘imini hisoblang.

### Navbatdagi tekshiruvlar

[Claude topshirig‘i](https://github.com/okebrat/Tasma/pull/1#issuecomment-8285129427) bo‘yicha sinovga tayyorligi tasdiqlangach, A01–A04, A09–A11, A16 va A19 tekshiriladi. Ruxsatli haqiqiy materialda shovqin, pichirlash, bir vaqtda gapirish va fon aralashgan nutqni alohida baholash kerak. Kech boshlanadigan audio, 5.1, nusxasi faqat node’da turgan film va uzoq efir yozuvi bilan birga ishlash ham sinovga kiradi. Natijalar [NATIJA.md](NATIJA.md) da versiya va muhit bilan yoziladi.

# O'zgarishlar

[English](CHANGELOG.md) · **O‘zbekcha** · [Қазақша](CHANGELOG.kk.md) · [Русский](CHANGELOG.ru.md) · [Беларуская](CHANGELOG.be.md) · [Українська](CHANGELOG.uk.md)

## 1.37.0

- Ko‘p tomoshabinli P2P: bir paytda bir necha ming kishi ko‘rganda, tomoshabinlarni bir-biri bilan tanishtirish serverni band qilib qo‘yardi, panel sekin ochilar, tomoshabinlar ham bir-biridan kamroq bo‘lak olardi. Endi buni alohida yengil dastur bajaradi. Sinovda protsessori 2 yadroli server bir paytda 50 000 dan ortiq tomoshabinni bitta ham xatosiz ko‘tardi, panel esa darhol ochilaverdi
- P2P: 20 000 tomoshabinlik qat’iy chegara olib tashlandi. Nechta tomoshabin qatnasha olishini Tasma serveringizning bo‘sh quvvati va xotirasidan o‘zi hisoblaydi va panelda, P2P tugmasi ostida ko‘rsatadi. Hech narsa sozlash shart emas
- Bir necha serverli P2P: panel serveri to‘lishiga yaqin qolganda keyingi tomoshabinlarni boshqa serverlaringiz o‘zi qabul qiladi, qo‘shilgan har bir server yana joy ochadi. Hech qayerda joy qolmasa, tomoshabin videoni odatdagidek serverdan ko‘raveradi
- Efir va vebinarlarda P2P: tomoshabinlar endi har bir yangi bo‘lak uchun panelga murojaat qilmaydi, katta efir panelni ancha kam band qiladi
- Har bir Tasma serverining veb-serveri endi bir paytda ko‘proq ulanish qabul qiladi. Ubuntu’ning odatdagi sozlamasida bir necha ming tomoshabindayoq javoblar sekinlashishi mumkin edi. Bu sozlamani o‘zingiz o‘zgartirgan bo‘lsangiz, unga tegilmaydi
- Sizdan nima kerak: hech narsa. Serveringizda P2P o‘chiq bo‘lsa, o‘chiqligicha qoladi

## 1.36.3

- AI subtitr endi video oynasining o‘zida, “Subtitrlar” ostida turadi. Foizi, qolgan vaqti va tugmalari bir joyda, tayyor matnni ham shu yerdan tekshirasiz yoki playerga chiqarasiz. Ilgari buni ko‘rish uchun har safar alohida oynaga kirish kerak edi
- Borishi va natijasi videolar ro‘yxatida, serialning har bir qismi yonida va video oynasining tepasida ham ko‘rinadi: masalan, “AI subtitr yaratilyapti: 34%, taxminan 12 daqiqa qoldi”. Matn tayyor bo‘lganda panel buni aytadi
- Serial: bitta tugma bilan hamma qismga AI subtitr yaratiladi. Ular birin-ketin, har bir qismning asosiy ovozidan tayyorlanadi
- AI subtitr yaratilayotganda subtitrlar ro‘yxatida yozayotgan nomingiz yoki surish vaqtingiz saqlamasingizdan oldin o‘chib ketishi mumkin edi. Endi bunday bo‘lmaydi
- Matn tili endi o‘zi aniqlanadi va oddiy yozuv bo‘lib turadi. Ilgari u yerda tillar ro‘yxati bor edi, boshqasini tanlash tarjima qilinadigandek ko‘rinardi, aslida esa faqat tomoshabin ko‘radigan nom o‘zgarardi. Nom matnga mos kelmasa, panel ogohlantiradi va bitta tugma bilan to‘g‘rilaydi

## 1.36.2

- Statistika: uzoqroq davr tanlanganda “eng ko‘pi” endi kichrayib qolmaydi. Ilgari har bir nuqta o‘rtacha edi: masalan, kechqurungi 640 Mbit/s lik daqiqa 30 kunlik ko‘rinishda 455 Mbit/s bo‘lib chiqardi. Endi har bir nuqta eng band daqiqani (bitta videoda eng band soatni) ko‘rsatadi, shuning uchun qancha kanal kerak bo‘lganini 30 kunlik ko‘rinishdan aniq bilasiz
- Grafikning oxirgi nuqtasi vaqti hali tugamagan paytda pasayib ko‘rinmaydi: kanal bir tekis 40 Mbit/s bo‘lsa ham, u 32 ko‘rsatishi mumkin edi
- Sizdan nima kerak: hech narsa. Avval yozilgan trafik ham darhol yangicha ko‘rinadi

## 1.36.1

- Node serverlar: disk endi o‘zi bo‘shaydi. Ilgari node uzatgan film bo‘laklarini hech kim ko‘rmasa ham 14 kungacha saqlardi: masalan, 29 GB diskda bironta tomoshabin bo‘lmasa ham 12 GB band bo‘lib turaverardi. Endi bir soat hech kim so‘ramagan bo‘lak o‘chadi. Tomoshabinlar kamaygani sari disk bo‘shab boradi, oxirgisi ketgach esa taxminan bir soatda bu bo‘laklardan hech narsa qolmaydi
- Node’da saqlanadigan to‘liq nusxalarga tegilmaydi. Bo‘laklari o‘chgan filmni yana kimdir ochsa, film odatdagidek ochiladi: node ularni qaytadan oladi
- Node’ning diski to‘lay deb qolsa, u yangi bo‘laklarni saqlamay turadi va disk butunlay to‘lib qolmaydi, filmlar esa ochilaveradi
- Sizdan nima kerak: hech narsa. Node’lar paneldan keyin o‘zi yangilanadi, eski bo‘laklar taxminan bir soatda o‘chadi

## 1.36.0

- Endi serveringiz filmga subtitrni o‘zi yozadi: gapni tinglaydi va matnni kerakli soniyaga qo‘yadi. Bu bepul, ovoz ham, matn ham serveringizdan chiqmaydi. O‘zbek, rus, ingliz, qozoq, qirg‘iz, tojik, turkman, ozarbayjon, belarus va yana 12 til; subtitr filmda gapirilgan tilda bo‘ladi
- Qayerda: videoni oching va “Subtitrlar” bo‘limidagi “AI subtitr” tugmasini bosing. Dastlab o‘chiq: panel nima o‘rnatilishini va qancha joy olishini aytadi, rozi bo‘lganingizdan keyin o‘rnatadi
- Ko‘rsatishdan oldin matnni o‘qib chiqing: yozuv yonidagi ▶ uni eshittiradi, so‘z va vaqtlarni tuzatish mumkin. Tomoshabinlar uni “Playerda ko‘rinsin” tugmasini bosganingizdan keyin ko‘radi. SRT yoki VTT qilib olsa ham bo‘ladi. Boshqa subtitrlaringiz o‘zgarmaydi
- Serverga nima kerak: kamida 4 GB xotira va diskda taxminan 2 GB bo‘sh joy. Filmni tinglash uning uzunligidan bir necha baravar kam vaqt oladi. Video tayyorlash birinchi navbatda turadi, server qayta yonsa, ish o‘zi davom etadi. Istagan payt Sozlamalarda olib tashlash mumkin, tayyor subtitrlar qoladi
- Bir necha ovozli film endi bitta ovoz tufayli to‘xtab qolmaydi. Ilgari tomoshabin, masalan, o‘zbekcha ovozni tanlagan bo‘lsa-yu, uning fayli yo‘q yoki buzuq bo‘lsa, film boshlanmasdi yoki o‘rtasida qotib qolardi. Endi player o‘sha ovozni boshqa serverdan qidiradi, u yerda ham bo‘lmasa, xuddi shu soniyadan asosiy ovozda davom etadi va buni tomoshabinga aytadi. Keyingi videoda tanlangan til yana sinab ko‘riladi

## 1.35.1

- Uzilib qolgan yuklash endi faqat o‘sha faylning o‘zi bilan davom etadi. Adashib boshqa faylni tanlasangiz, hatto nomi va hajmi bir xil bo‘lsa ham, panel buni sezadi va ikkalasi aralashib ketmaydi. Faqat nomi o‘zgargan fayl avvalgidek davom etadi. Katta faylda bu tekshiruv biroz vaqt oladi, sahifa uni foizda ko‘rsatadi
- Ikki qurilmadan bir vaqtda nomi va hajmi bir xil, lekin har xil fayl yuklansa, har biri alohida video bo‘ladi
- Yuklash paytida tok o‘chishi: shu paytgacha film, masalan, 60% yuklanganda serverda tok o‘chsa, server yarim filmni to‘liq deb olib, tayyorlashni boshlab yuborishi mumkin edi. Endi avval qolgan qismi to‘xtagan joyidan yuklanadi, film shundan keyingina odatdagidek tayyorlanadi
- Sizdan nima kerak: yangilash paytida panelning boshqa oynasida video yuklanayotgan bo‘lsa, yangilanishdan keyin o‘sha oynani yangilang. Shundan keyin yuklash davom etadi, ba’zi fayllarda panel o‘sha faylni qayta tanlashni so‘raydi

## 1.35.0

- Panel: hali tayyorlanayotgan videoning oynasi yana ochiladi, nusxalar panel serveriga qaytayotgan paytda “Serverlar” sahifasi ham yana ochiladi
- Vebinar: tomoshabin endi o‘z savoliga ovoz bera olmaydi. Bitta internet manzildan layk, so‘rovnoma ovozi va qo‘l ko‘tarish daqiqasiga 60 ta bilan cheklandi: bitta odam yangi brauzer ochib ovoz yig‘a olmaydi. Panel “So‘rovnomalar” ostida ovozlar qanday sanalishini tushuntiradi
- Kirish: shu paytgacha siz ochgan boshqa saytdagi sahifa sizning brauzeringizdan panelingizga noto‘g‘ri parollar yuborib, panelga kirishni sizga 15 daqiqaga yopib qo‘ya olardi. Endi bunday urinishlar rad etiladi va hisobga olinmaydi
- Qidiruv tizimlari: video ichidagi “Qidiruv tizimlari uchun tavsifli kod” bo‘limida shu video uchun qidiruv tizimlariga saytingizning qaysi sahifasi berilishini endi o‘zingiz belgilaysiz. Belgilanmasa, sahifa tashriflarga qarab tanlanadi va bitta tashrifchi videoni qayta-qayta ochib uni o‘zgartira olmaydi
- Serverlar: bitta tomoshabin endi sog‘ serverni sekin qilib ko‘rsata olmaydi, tomoshabinlar undan bekorga boshqa serverga o‘tkazilmaydi
- P2P: bir vaqtda 20 000 tagacha tomoshabin bir-biriga yordam beradi, tomoshabin qancha ko‘p bo‘lsa, shuncha ko‘p qismni serverdan emas, bir-biridan oladi. Bir vaqtda 20 000 dan oshsa, keyingilari shunchaki serverdan ko‘radi, server xotirasi me’yordan oshmaydi
- README ruxsat etilgan saytlar ro‘yxati nimadan himoya qilishi va nimadan qilmasligini, yangilanishlar qanday yuklanishini tushuntiradi

## 1.34.0

- “Efir” bo‘limini yoqqaningizda, panelning o‘z yangilanishidagidek, foizli chiziq va hozir bajarilayotgan bosqich ko‘rinadi
- Yozuvlar: davom etayotgan yozuv endi oxiriga yaqin bir necha soniyasini yo‘qotmaydi, endigina boshlangan yozuv esa adashib o‘chirilmaydi. Hech narsa qilish shart emas: yangilanishdan keyingi yozuvlar to‘liq bo‘ladi

## 1.33.0

- Tomoshabinlar bir-biriga yordami (P2P) endi faqat filmlarda emas, jonli efir, 24/7 kanallar va vebinarlarda ham ishlaydi. Boshqa tomoshabindan olingan har bir bo‘lak, filmlardagidek, server bergan nazorat yig‘indisi bilan tekshiriladi, orqaga qaytgan tomoshabin bo‘laklarni ularni hozirgina ko‘rganlardan oladi
- P2P: filmning alohida ovoz yo‘lagi ham tomoshabinlar o‘rtasida uzatiladi, server yana ham kamroq yuboradi
- Paneldagi P2P tavsifi va README u qayerda ishlashini aytadi: iOS 17.1 dan eski iPhone’ning o‘z playerida va video televizorga uzatilganda ishlamaydi, faqat https:// saytlarda ishlaydi
- P2P: Wi-Fi’dagi Android telefon yoki planshet endi bo‘laklarni boshqa tomoshabinlarga ham uzatadi, batareya quvvatlanayotgan yoki 30% dan ko‘p bo‘lsa. Mobil internetga o‘tishi bilan to‘xtaydi. iPhone va iPad, mobil internetdagi va trafik tejash yoqilgan qurilmalar faqat oladi
- P2P: xotirasini aytmaydigan eski Smart TV va pristavkalar faqat 25 MB bo‘lak saqlaydi va endi sekinlashmaydi. Xotirasi 8 GB va undan ko‘p kompyuterlar 300 MB gacha, 1080p da taxminan 8 daqiqa saqlaydi, film ichida bir-biridan uzoqroqdagi tomoshabinlar ham almasha oladi

## 1.32.0

- Vebinar mehmonlari: vebinar bo‘limida «Mehmonlar brauzerdan gapiradi» ni belgilang, paneldagi studiyani oching va mehmonlar havolasini yuboring. Mehmonlar hech narsa o‘rnatmasdan istalgan brauzerdan kamera, mikrofon va ekrani bilan qo‘shiladi, tomoshabinlar hammasini bitta kadrda ko‘radi. Studiyada boshlovchi mehmonning mikrofoni yoki kamerasini o‘chira oladi, mehmonni chiqarib yuboradi va yangi havola yaratadi
- Vebinar: qo‘l ko‘targan tomoshabinni bitta tugma bilan efirga chaqirish mumkin. Tomoshabin taklifni ko‘radi va mehmon bo‘lib qo‘shiladi
- Studiya vebinarni siz belgilagan tugash vaqtida yoki 15 daqiqa jimlikdan keyin, 2 daqiqa ichida hech kim javob bermasa, o‘zi tugatadi
- Mehmonlar LiveKit orqali ishlaydi. U efir bo‘limi bilan birga o‘rnatiladi (bo‘lim yoqiq serverlarga shu yangilanishda o‘rnatiladi), TCP 7881 va UDP 7882 portlarini ochadi. U faqat mehmonli vebinardan 2 soat oldin, vebinar davomida va studiya ochiq turganda ishlaydi, keyin o‘zi to‘xtaydi. Vebinar tugatilgach, mehmonlar havolasi ishlamay qoladi
- Efir bo‘limini yoqishda endi ikkala dastur, ular egallaydigan joy va barcha portlar aytiladi
- Vebinar: tomoshabinning o‘z savoli ostidagi «Boshlovchining javobi» belgisi yana o‘qiladi, vebinar tugagach qo‘l ko‘tarish tugmasi yo‘qoladi, paneldagi oldindan ko‘rish boshlovchining o‘ziga «boshlovchi hali boshlamadi» demaydi

## 1.31.0

- Efir bo‘limi endi ixtiyoriy va yangi serverda o‘chiq: uning uchun hech narsa o‘rnatilmaydi, efir xizmati ishlamaydi, portlari yopiq turadi. Panel «Efir» bo‘limida nima o‘rnatilishi, qancha joy olishi va qaysi portlar ochilishini aytadi va rozilik berganingizdan keyin o‘rnatadi
- Efirli versiyaga yangilangan, lekin efirdan hech foydalanilmagan serverlarda (kanal ham, tugallanmagan yozuv ham yo‘q) shu yangilanishda bo‘lim o‘chadi, MediaMTX, uning portlari, xizmati va qolgan fayllari olib tashlanadi. Kanali bor serverlarda hammasi joyida qoladi, keyingi yangilanishlar tanlovingizni o‘zgartirmaydi
- Panelni yangi serverga ko‘chirish va zaxiradan tiklashda efir bo‘limi eski serverdagidek qoladi
- Yangi buyruq: sudo tasma live on (yoki off)
- Vebinar: boshlanish vaqti, tavsif o‘zgarsa yoki suhbat va savollar o‘chirilsa, ochiq sahifa yangilanmasdan ko‘rsatadi
- Paneldagi vebinar sozlamalari boshlanish vaqtida nima bo‘lishini aytadi
- «Vebinar» endi «Yangi kanal» oynasida alohida tur: boshlanish vaqti, mavzu, efirga qanday chiqishingiz (OBS, kamera yoki telefon, yoki videolaringiz) va sahifa havola bilan ham ochilishi so‘raladi. «Qo‘shish»dan so‘ng darhol sahifa havolasi va joylash kodi chiqadi, kanal oynasida vebinar bo‘limi tepada turadi, kanallar ro‘yxatida u vaqti bilan vebinar deb belgilanadi
- Vebinar: boshlovchi tomoshabinlarga yozadi va savolga yozib javob beradi. Tomoshabinlar ularni «Boshlovchi» belgisi bilan ko‘radi, buni ism tanlab soxtalashtirib bo‘lmaydi, undagi havolani bosish mumkin
- Vebinar: «Vebinarni tugatish» tugmasi. Shundan keyin tomoshabinlar u tugaganini ko‘radi, yozish, yozib olish va ijtimoiy tarmoqlarga uzatish to‘xtaydi. Boshlanish vaqti o‘tib, boshlovchi hali chiqmagan bo‘lsa, tomoshabinlar buni ko‘radi
- Vebinar: vebinardan keyin yangi boshlanish vaqti qo‘yilganda panel suhbatni bo‘sh boshlashni taklif qiladi va sizning so‘zingizsiz hech narsani o‘chirmaydi
- Vebinar: sahifa havolasi panelda doim ko‘rinadi, hali havola bilan ochilmasa nima qilish kerakligi yozilgan. Boshlanish vaqti bo‘sh bo‘lsa nima bo‘lishini panel aytadi
- Bo‘sh «Efir» sahifasi barcha kanal turlarini sanaydi. Vebinar bo‘limida yozilayotgan xabar yoki so‘rovnoma endi yangi xabarlar kelganda o‘chib ketmaydi

## 1.30.2

- Vebinar boshlanish vaqti: vaqt kelguncha tomoshabin vebinar sahifasida ham, oddiy playerda ham video o‘rnida faqat sanoqni ko‘radi, server efirni oldinroq bermaydi. Vaqti kelganda ochiq sahifalarda efir o‘zi boshlanadi. Tayyor videolar kanali shu lahzada birinchi videoning boshidan boshlanib, ro‘yxatni bir marta ko‘rsatadi va tugaydi. Yozib olish va ijtimoiy tarmoqlar ham shu vaqtda boshlanadi. Tasvirni panelda oldindan tekshirsa bo‘ladi
- Yozib olish: xizmat noqulay paytda to‘xtatilsa yoki disk to‘lsa, yozuv “Videolar”da ikki marta chiqmaydi, oxirgi soniyalari takrorlanmaydi
- 24/7 kanal: oldingisi tugagan lahzaga aniq qo‘yilgan video endi o‘tkazib yuborilmaydi
- Kanal kaliti bor kamera sahifasining manzili endi veb-server jurnaliga yozilmaydi
- Ijtimoiy tarmoqlar: zaxira manbasi bor kanal doim bir xil ko‘rinishda uzatiladi, zaxiraga (H.265 ga ham) o‘tganda tarmoqlarga efir uzilmaydi
- Vebinar: yashirilgan xabar yozganning o‘zida ham yo‘qoladi. Vebinar sozlamalaridagi noto‘g‘ri qiymatlar, masalan “false” matni, rad etiladi
- OBS kanal oynasi: SRT manzili darhol ko‘rinadi, kaliti yopiq turadi
- Panel: parol HTTPS ulanmasdan oldin ishlatilgan bo‘lsa, panel uni almashtirishni taklif qiladi
- Panel: vebinar bo‘limida va bo‘sh qism bo‘lgan boshqa joylarda “null” degan so‘z endi chiqmaydi

## 1.30.1

- Vebinar: ko‘p yozgan odamni bloklash yoki suhbatni tozalash endi faqat birinchi 300 ta xabarga emas, barcha ochiq sahifalarga yetadi. Suhbat tozalanganda yozganning o‘z xabarlari ham yo‘qoladi
- Vebinar: ko‘p tomoshabin bir paytda yozgan xabarlar endi sahifa yangilanmaguncha yo‘qolib qolmaydi
- Vebinar: tomoshabinlarning IP manzili endi saqlanmaydi. Daqiqalik cheklov uchun faqat o‘qib bo‘lmaydigan belgi 10 daqiqa turadi. Bloklash endi faqat o‘sha odamni to‘xtatadi, bitta ofis yoki mobil tarmoq ortidagi boshqalarni emas. Bitta tarmoqdan daqiqasiga 60 tagacha xabar kelishi mumkin
- Ijtimoiy tarmoqlar: kalit server manziliga qo‘shib yozilgan bo‘lsa, panel uni u yerda ham yashiradi
- 24/7 kanal: aynan bir xil boshlanish soatli ikki video tushunarli xabar bilan rad etiladi. Avval ikkinchisi hech qachon ko‘rsatilmasdi
- Jonli kanal: oldingi efir tugab, yangisi boshlanganda, uni ochgan tomoshabin endi avval eski efirning oxirgi soniyalarini ko‘rmaydi

## 1.30.0

- Vebinar sahifasi: kanal oynasidagi “Vebinar sahifasi” bo‘limida efirga o‘z sahifasi beriladi: boshlanish vaqti va qolgan vaqt, tavsif, suhbat, tomoshabinlar qo‘llab-quvvatlay oladigan savollar, so‘rovnomalar va qo‘l ko‘tarish. Uni saytingizga kodi bilan qo‘yasiz, ruxsat bersangiz, o‘z havolasi bilan ham ochiladi
- Boshlovchi kanal oynasida javob kutayotgan savollarni, qo‘l ko‘targanlarni va so‘rovnoma natijalarini ko‘radi, savolni javob berildi deb belgilaydi, xabarni yashiradi, xalaqit berganni bloklaydi va suhbatni tozalaydi. Tomoshabinlar ro‘yxatdan o‘tmaydi: o‘zi tanlagan ism bilan yozadi

## 1.29.0

- 24/7 kanal: tomoshabin playerida hozir nima ketayotgani va keyingisi tomoshabinning o‘z vaqti bilan qachon boshlanishi yoziladi
- Playerdagi texnik ma’lumot: ko‘rish bosilgandan keyin video necha soniyada boshlangani va oxirgi beshta hodisa vaqti bilan: qotishlar, server almashishi va xatolar. Tomoshabin shikoyat qilganda sababini topishga yordam beradi
- Serverlar: video bo‘lagi 0.3 soniyada kela boshlamasa, player o‘sha bo‘lakni ikkinchi serverdan ham so‘raydi va qaysi biri oldin kelsa, o‘shani oladi. Bir lahza qotib qolgan server endi filmni to‘xtatmaydi. Zaxira to‘la bo‘lsa bunday qilmaydi, ortiqcha trafik bo‘lmaydi
- 24/7 kanal: dasturning o‘z vaqt mintaqasi bor, u kanal oynasida tanlanadi. Aniq boshlanish soatlari va jadval panelni boshqa mamlakatdan boshqarsangiz ham shunga qarab yuradi

## 1.28.1

- Yangi kanal: avval qayerdan olinishini tanlaysiz: havola orqali, OBS, kamera yoki telefondan, yoki o'z videolaringizdan 24/7. Havola faqat birinchi holatda so'raladi, kanal oynasida esa OBS uchun server va kalit darhol ko'rinib turadi
- Kanal oynasi efir nega qabul qilinmayotganini aytadi: qabul qilish dasturi o'rnatilmagan yoki to'xtab qolyapti, yoki kimdir noto'g'ri kalit bilan efirga chiqmoqchi bo'ldi
- Telefon kamerasi: serverning tashqi manzili tarmoq kartasida bo'lmasa (server NAT ortida), brauzerga panel va video domenlari ham beriladi, tasvir serverga yetib boradi
- Yandex reklamasi: reklama qayta-qayta boshlanib, Yandex tugaganini aytmasa, ruxsat etilgan sondan keyin to'xtatiladi va film boshlanadi
- P2P: almashinuv fayli yangi bo'lganda bir nechta panel ishchisi uni bir paytda ochsa, endi hech biriga “database is locked” xatosi chiqmaydi
- Tor telefonlarda panel: menyu so'zlari uzun bo'lsa ham (masalan, qozoqchada) sozlamalar tugmasi ekrandan chiqib ketmaydi: menyu yonga suriladi, so'zlari kesilmaydi

## 1.28.0

- O'z videolaringizdan 24/7 kanal: kanalning “Dastur” bo'limida video va seriallarni tanlab, tartibini belgilaysiz, kanal ularni kecha-kunduz ketma-ket ko'rsatadi. Videoga aniq soat qo'ysa bo'ladi, u har kuni aynan o'sha paytda chiqadi. Tomoshabin hozir nima ketayotganini va keyin nima borligini ko'radi
- Dastur soatga qarab yuradi: xizmat qayta ishga tushsa, kanal shu paytda bo'lishi kerak bo'lgan joyidan davom etadi, videolar orasida uzilish bo'lmaydi
- Ijtimoiy tarmoqlar: kanalni Telegram, YouTube, VK Video, OK, Instagram, TikTok, Rutube, Twitch, Facebook va RTMP qabul qiladigan boshqa istalgan xizmatga, bir nechtasiga birdan uzatsa bo'ladi. Bittasi uzilsa, qolganlari davom etadi, uzilgani o'zi qayta ulanadi. Efir kalitlari panelda ko'rsatilmaydi va jurnalga yozilmaydi
- Zaxira manbada pastroq sifat bo'lmasa ham, o'sha sifatni ko'rayotgan tomoshabin o'tishdan keyin ham ko'rishda davom etadi
- Panelni ko'chirish: yangi panel tekshiruvdan o'tmay, eski server qayta yoqilsa, yangi panel o'sha soniyalarda yozgan narsa baza yonida alohida faylda saqlanib qoladi

## 1.27.0

- Kanallar efirni qabul qila oladi: OBS va boshqa dasturlardan (RTMP), kamera va enkoderlardan (SRT), telefon yoki kompyuter kamerasidan esa to'g'ridan-to'g'ri brauzerda, panel beradigan havola orqali. Har kanalning o'z maxfiy kaliti bor, uni istalgan payt almashtirsa bo'ladi
- Hech narsa uzatilmayotgan paytda kanal zaxira manbasini ko'rsatadi, efir boshlanganda o'zi unga o'tadi
- Efirni yozib olsa bo'ladi: yozuv “Videolar”da paydo bo'ladi va boshqa videolar kabi tayyorlanadi. Qisqa uzilish, xizmatning qayta ishga tushishi yoki orada ko'rsatilgan zaxira manba ham bitta videoda qoladi

## 1.26.1

- Panelni boshqa serverga ko'chirish: `tasma move finish` yangi panel ishga tushgandan keyin uzilib qolsa, qayta ishga tushirilganda endi eski baza yangisining ustiga qo'yilmaydi va oradagi yozuvlar yo'qolmaydi. Ko'chirish eski server so'rovlarni uzatishga o'tkazilib, uning xizmatlari qayta yonganda ishga tushmaydigan qilingandan keyingina tugagan deb belgilanadi
- Muvaffaqiyatsiz yangilanishdan keyin baza zaxiradan olinsa, buzilgan bazaning saqlangan nusxasida WAL faylidagi o'zgarishlar ham qoladi
- P2P: tomoshabin boshqalarga bergan hajm endi ortiqcha sanalmaydi

## 1.26.0

- Yangi “Efir” bo'limi: telekanal, IP kamera va boshqa oqimlarni havola orqali (HTTP, HLS, UDP, RTP, RTMP, RTSP, SRT) qo'shasiz va saytingizda o'sha playerda ko'rsatasiz. Qo'yish kodi videoniki bilan bir xil
- Bitta kanalga 5 tagacha manba. Asosiysi to'xtab qolsa, bir necha soniyada keyingisiga o'tiladi, tomoshabinda efir uzilmaydi. Asosiysi tiklangach, kanal unga o'zi qaytadi. Har bir manbaga User-Agent va Referer kiritsa bo'ladi, saqlashdan oldin tekshiradigan tugma ham bor
- H.264 manba o'girilmasdan, asl holicha ko'rsatiladi. H.265, MPEG-2 va chiziqli (interlaced) manbalar H.264 ga o'giriladi, pastroq sifatlar ham qo'shsa bo'ladi
- Tomoshabinga efirni 6 soatgacha orqaga qaytarishga ruxsat berish mumkin
- Ruxsat berilgan saytlar, davlatlar, rasm va statistika kanallarda ham videolardagidek ishlaydi, node'lar ularni ham uzatadi

## 1.25.5

- Yangilash uzilib, baza zaxiradan qaytarilsa, bu endi faqat bir marta bo'ladi: tiklashning o'zi ham uzilsa, baza qayta almashtirilmaydi va oradagi yozuvlar yo'qolmaydi
- iPhone'da paneldagi maydonga tegilganda sahifa kattalashib, chapga surilib qolmaydi
- Player burchagidagi sayt nomi endi panelda chiqmaydi, faqat saytlarda ko'rinadi
- Qidiruv tizimlari: panel bir marta javob bermasa ham, player sahifada qayta ochilganda video tavsifi qo'yiladi
- P2P: chiqib ketgan tomoshabinning chaqiruvi endi boshqalarga yetkazilmaydi

## 1.25.4

- Playerdagi "Texnik ma'lumot" endi boshida o'chiq, kerak bo'lganda panel sozlamalaridan yoqiladi. Videoni panelda ochganingizda u doim bor
- Telefonda sifat menyusidagi "Texnik ma'lumot" va "Yopish" doim ko'rinib turadi: ilgari sifatlar ko'p bo'lsa, menyuning pastida ko'rinmay qolardi
- Panel: tezlik yozuvida (masalan, 6,12 Gbit/s) "1" raqamining yonida ortiqcha joy qolmaydi

## 1.25.3

- P2P: tomoshabinlar endi joyi band bo'lgan odamni chaqirmaydi. Xuddi shu 1500 kishilik hisobda javobsiz qolgan chaqiruvlar 22% dan 6% ga tushdi, tomoshabinlarning yarmi esa 30 emas, 20 soniyada ulanadi
- P2P: avvalgi versiyaga qaytilganda ochiq turgan playerlar endi panelga ortiqcha tez-tez murojaat qilmaydi

## 1.25.2

- P2P: tomoshabin ko'p bo'lganda almashinuvning o'zi panelni band qilmaydi. Bitta filmni 1500 kishi ko'rayotgan holat hisoblab ko'rilganda so'rovlar soniyasiga taxminan 600 tadan 40 taga tushdi, tomoshabinlarning bir-biriga chaqiruvlari ham endi asosan javobsiz qolmaydi
- P2P: tomoshabinning uy tarmog'i ichidagi manzili endi boshqa tomoshabinlarga berilmaydi

## 1.25.1

- P2P: tomoshabinlar bir-birini topadigan manzillar endi hech kim ko'rmayotgan bo'lsa ham bir daqiqacha ichida o'chadi. Ilgari oxirgi tomoshabinlarnikilar diskda qolib ketishi mumkin edi
- README: oxirgi versiyalardagi yangiliklar, qaysi portlar kerakligi va asl sifat qancha trafik olishi yozildi

## 1.25.0

- Videolarni videokartada (GPU) tayyorlash mumkin: NVIDIA, Intel yoki AMD. Tasma kartani o'zi topadi va qisqa namunada sinab ko'radi: hammasi joyida bo'lsa, ish kartaga o'tadi, bo'lmasa avvalgidek protsessorda qoladi. Sozlamalarda faqat protsessorni tanlash ham mumkin. Hozircha haqiqiy kartada emas, faqat uning o'rnini bosadigan sinovda tekshirilgan: sizda qanday ishlagani haqida GitHub Issues'da yozsangiz, foydasi katta bo'ladi
- Karta ish paytida ishlamay qolsa, video protsessorda tugatiladi, hech narsani qaytadan boshlash shart emas
- Karta bor-u, drayveri yo'q bo'lsa, panel uni o'rnatadigan buyruqni ko'rsatadi
- P2P: filmning deyarli bir joyini ko'rayotganlar endi bir-birini odatda 20 soniya ichida topadi, ilgari bir daqiqagacha cho'zilishi mumkin edi
- P2P: tomoshabinlar endi bir-birini node serverlar orqali ham topadi, shuning uchun panel proksi (Cloudflare, Niqob) ortida bo'lsa ham ishlaydi
- Playerning sifat menyusidan almashinuvni o'chirish bandi olib tashlandi: u paneldan yoqiladi va o'chiriladi

## 1.24.0

- P2P: bir filmni bir paytda ko'rayotgan tomoshabinlar tayyor bo'laklarni bir-biriga uzatishi mumkin, serverlaringizdan kamroq trafik chiqadi. Har bir bo'lak tekshiriladi, vaqtida kelmasa odatdagidek serverdan olinadi. Telefonlar faqat oladi. Boshida o'chiq, panel sozlamalaridan yoqiladi
- Playerning sifat menyusida "Texnik ma'lumot" (yoki I tugmasi): kadr o'lchami, kodek, bitreyt, tomoshabin internetining tezligi, video qaysi serverdan kelayotgani va server nega almashgani
- Google Search Console video sitemap manzilini nega qabul qilmasligi mumkinligi va robots.txt'dagi qatorning o'zi yetishi endi panelda yozilgan

## 1.23.4

- Yangilash uzilib, avvalgi versiyani qaytarib bo'lmasa (masalan, disk to'lgan bo'lsa), server endi qaytarguncha o'zi urinib turadi va ungacha yangi yangilash boshlanmaydi. Ilgari bir marta urinib, keyin unutardi
- Sahifadagi player sahifa qayta yuklanmasdan almashsa (keyingi qism, boshqa film), qidiruv tizimlari uchun tavsif ham almashadi. Ilgari avvalgi videoning tavsifi ham qolib ketardi
- Minglab juda uzun tavsif bo'lsa ham, videolar sitemap'i qidiruv tizimlari qabul qiladigan 50 MB dan oshmaydi

## 1.23.3

- Tomoshabinlar node serverlarda qoladi: zaxiradagi panel serveriga faqat ular rostdan javob bermasa yoki to'lsa o'tiladi. Tomoshabinning o'z internetidagi qisqa uzilish endi uni panelga yubormaydi
- Interneti sekin tomoshabin ham endi paneldan node'ga qaytadi, odatda bir daqiqada. Ilgari bir marta o'tgan bo'lsa, film oxirigacha panelda qolib ketishi mumkin edi

## 1.23.2

- Yangilanish yarmida uzilsa (tok o'chishi, xotira yetmasligi, SSH uzilishi), endi avvalgi versiya o'zi qaytadi, server qayta yoqilganda ham. Yangi versiya joyiga bitta amal bilan qo'yiladi, server hech qachon dastursiz qolmaydi
- Video sitemapda endi cheklov yo'q: videolar 5000 tadan oshsa, u o'zi bo'laklarga bo'linadi, robots.txt dagi manzil esa o'zgarmaydi. Ilgari dastlabki 50 000 tadan keyingi videolar tushib qolardi
- Yandex uchun qo'yiladigan qator sahifada kech paydo bo'lgan playerni ham topadi, masalan, varaq ochilgandan keyin
- Juda tor ekranlarda player ko'rinishi sozlamalari ruscha va belaruschada endi chetdan chiqib ketmaydi

## 1.23.1

- Yandex uchun endi sayt shablonidagi bitta qator yetarli: panel o'z videolari haqidagi ma'lumotni har bir sahifada o'zi qo'shadi. Faqat shu panelning playeri taniladi, boshqa manba playerlariga tegilmaydi. Qator sozlamalarda, “Videolar qidiruv tizimlarida chiqsin” ostida turadi, ishlayotgani ham o'sha yerda ko'rinadi
- Saytga qo'yish kodi yana qisqa. Qidiruv tizimlari uchun tavsifli uzun kod uning pastida, qatorni qo'yib bo'lmaydigan saytlar uchun qoldirildi

## 1.23.0

- Videolaringizni qidiruv tizimlari ko'rsata oladi: yangi “Videolar qidiruv tizimlarida chiqsin” sozlamasi yoqilsa, Google va Yandex saytingiz sahifasini videoning rasmi va davomiyligi bilan chiqarishi mumkin. O'zingiz yoqmaguningizcha o'chiq turadi
- Google uchun videolar ro'yxati tomoshabinlar video ochgan sahifalardan o'zi tuziladi. Saytning robots.txt fayliga qo'shiladigan bitta qator sozlamalarda ko'rsatiladi
- Video va serialning saytga qo'yish kodida endi qidiruv tizimlari uchun ma'lumot ham bor, har biriga alohida tavsif yozish mumkin. Ba'zi davlatlar yopiq bo'lsa, bu ham qidiruvga aytiladi
- Player haqiqiy qidiruv robotlariga davlat yopiq bo'lsa ham ochiladi: manzili DNS orqali tekshiriladi, nomining o'zi yetarli emas. Tomoshabinlar uchun hech narsa o'zgarmaydi, robotlarga reklama chiqmaydi
- Alohida “Video Yandex natijalarining o‘zida ham ochilsin” sozlamasi: u yerda keyingi qism o'zi boshlanmaydi, reklama film boshida ko'pi bilan bitta va o'rtasida bitta chiqadi

## 1.22.6

- Yangilashdan oldin chiqadigan o'zgarishlar ro'yxati panel tilida ko'rsatiladi, ilgari u faqat inglizcha va o'zbekcha edi
- Ruscha, qozoqcha, belaruscha va ukraincha bir nechta yozuvda nuqta va ikki nuqta oldidagi ortiqcha bo'sh joy olib tashlandi

## 1.22.5

- Qismlarda to'xtagan joy endi aralashmaydi: boshqa qismga o'tib, u ochilmasdan chiqib ketilsa, unga oldingi qismning vaqti yozilib qolardi
- Qismlar tez-tez almashtirilganda tark etilgan qismning kechikkan xatosi hozirgisini to'sib qo'ymaydi
- Sekin internetda player yangi qism tayyor bo'lishini kutadi, bu orada avvalgisini ijro etib yubormaydi
- Zaxira eng oxirgi qadamda uzilib qolsa, eski va yangi fayl hajmi bir xil bo'lsa ham to'g'ri aniqlanadi

## 1.22.4

- Belaruscha panelda mingliklar Chrome'da ham bo'shliq bilan ajraladi (1,912 emas, 1 912)
- Qozoqcha va belaruscha panelda davlat nomlari Chrome'da inglizcha chiqmaydi

## 1.22.3

- Telefonda ham panel tepasida belgi va nom ko'rinadi
- Telefonda: yuklash tugmalari qatorni to'ldiradi, uzun yozuvlar "…" bilan qisqaradi, son birligidan ajralib qolmaydi

## 1.22.2

- Inglizchada grafik va tezlik raqamlaridagi ortiqcha nuqta ("6. Gbit/s") tuzatildi. Tayyorlash bosqichlari hamma tilda qisqa yoziladi
- Node o'rnatishda hammasi joyida bo'lsa ham ba'zan "tekshiruv o'tmadi" deyilishi tuzatildi

## 1.22.1

- Tasma'ning o'z belgisi: panelda, brauzer yorlig'ida va GitHub'da
- Panelning bir nechta so'zi (masalan "hozirgina") boshqa tillarda ham o'zbekcha qolgani tuzatildi

## 1.22.0

- Tillar: ingliz (asosiy), o'zbek, qozoq, rus, belarus va ukrain. Til birinchi kirishda tanlanadi, keyin Sozlamalarda almashtiriladi. Yangilangan panel o'zbekcha qoladi
- Playerning tili alohida: tomoshabinning brauzeri tilida yoki siz tanlagan bitta tilda
- Yorug' va qorong'i mavzu: tepadagi tugma bilan almashadi, Sozlamalarda "Qurilmadagidek" ham bor
- Playerning ko'rinishini tanlashda ranglar va belgilar bo'sh ko'rinib turishi tuzatildi
- O'rnatuvchi va `tasma` buyrug'i xabarlari inglizcha

## 1.21.4

- "Lenta": kichik oynada ham "Davom etish" tugmasi chiqadi
- Introda faqat "Introni o'tkazish" tugmasi qoldi: "Har doim o'zi o'tkazsin" va "Qaytarish" olib tashlandi

## 1.21.3

- "Yon oyna": qismlar doim faqat raqam bilan, bitta qatorda. Ko'p bo'lsa, yonga suriladi, hozirgisi o'rtada turadi
- "Lenta" va "Tepada tanlov": serialda fasl bitta bo'lsa ham uning yozuvi ko'rinadi

## 1.21.2

- iPhone'da sayt ichidagi player pastida ortiqcha bo'sh joy qolmaydi, "Lenta"da qismlar qatori o'rtadagi tugmalar ustiga chiqmaydi va butun qismdan boshlanadi
- Boshqa qismga o'tganda tugma "ijro ketyapti" deb tursa ham film yurmay qolishi tuzatildi: ijro buyrug'i video tayyor bo'lgach beriladi, baribir yurmasa player o'zi qayta urinadi

## 1.21.1

- Zaxiradan tiklash ishonchliroq: fayl yaroqsiz yoki disk to'lib qolsa, paneldagi ma'lumotga tegilmaydi va qayta urinsa bo'ladi
- Node zaxirani qabul qilishdan oldin ichidagi bazani ham tekshiradi. Videosi yo'q yangi panel node'dagi videoli zaxirani o'chirib yubormaydi
- Almashtirish tugagan lahzada server o'chsa, ortiqcha papka qolmaydi

## 1.21.0

- Player: qismlar ro'yxatida har bir qismning rasmi va nomi, "Keyingi qism" kartasida keyingisining rasmi va nomi chiqadi
- Yarmida qolgan film yoki qismda "Davom etish 16:12" va "Boshidan" tugmalari
- Film nomi yirikroq, fasl va qism uning ostida. Uzun nomlar hamma ko'rinishda "…" bilan qisqaradi va tasvirni to'smaydi

## 1.20.0

- Playerning ko'rinishini tanlash (Sozlamalar): Asosiy, Lenta, Tepada tanlov, Yon oyna, Sokin. Faol rang, tugmalar, yozuv, fon, uning zichligi va burchaklar o'zgartiriladi, hammasi saqlashdan oldin jonli namunada ko'rinadi. Saytdagi kodlar o'zgarmaydi, yangilagandan keyin ko'rinish avvalgidek qoladi
- Nomini faqat to'liq ekranda ko'rsatish yoki yashirish, oldingi/keyingi qism tugmalarini olib tashlash va keyingi qismga o'zi o'tishni o'chirish mumkin

## 1.19.12

- Faylni almashtirish yarmida uzilsa, eski video butunligicha joyiga qaytadi va almashtirish keyinroq o'zi takrorlanadi. Eski faylning yarim qolgan ishi diskda qolib ketmaydi
- Havoladan yuklashda sayt so'ralgan joydan boshqa bo'lakni bersa, u qo'shilmaydi, fayl boshidan olinadi
- Video oynasida bir nechta narsa birga saqlanganda bittasi noto'g'ri bo'lsa, hech biri o'zgarmaydi (subtitr, intro, ovoz, sifatlar)
- Import ro'yxatida takror kelgan fayl bir marta olinadi. Qism raqami avtomatik qo'yilganda 9999 dan oshmaydi
- Zaxiradagi panel serveriga keraksiz tomoshabin yig'ilib qolmaydi: interneti bir zum sustlashgan tomoshabin boshqa serverga ketmaydi (ikkala server bir vaqtda solishtiriladi), zaxiraga faqat farq juda katta bo'lsa o'tiladi, asosiy server tiklangach player o'zi qaytadi

## 1.19.11

- Bazaning kunlik zaxirasi node'larda saqlanadi: nomlar, seriallar, subtitrlar, rasmlar, sozlamalar, statistika. Videolarning o'zi kirmaydi. Har serverda bitta nusxa turadi: yangisi to'liq kelib tekshirilgach, eskisini almashtiradi. Holati va "Hozir olish" tugmasi Sozlamalarda
- Panel serveri butunlay yo'qolsa: yangi serverda `tasma restore NODE_IP`. Fayli yo'qolgan video qayta yuklansa, saytdagi havolasi o'zgarmaydi

## 1.19.10

- Uzilgan yuklashni davom ettirishda faylning ichi ham solishtiriladi: hajmi bir xil boshqa fayl tanlansa, ikkisi aralashib ketmaydi. Telefon nomini almashtirgan o'sha fayl avvalgidek davom etadi
- Oxirgi bo'lak kelgan lahzada server o'chsa, yuklash 100% da qotib qolmaydi. Oldin qotib qolganlari ham o'zi tayyorlashga o'tadi
- Diskdagi joy oldindan hisoblanadi: boshqa yuklashlarning qolgani va tayyor nusxaga ketadigan joy bilan. Fayl sig'sa-yu, tayyorlashga yetmasa, yuklashdan oldin so'raladi
- Tayyorlash paytida disk to'lsa, ish darhol to'xtaydi va sababi yoziladi. Ilgari bunda soatlab qayta kodlashga o'tib ketardi
- Serialda bitta raqamga ikki qism tushib qolmaydi: raqami band bo'lsa, yangisi fasl oxiriga qo'yiladi va bu aytiladi
- Tahrir rad etilsa, nomning o'zi o'zgarib qolmaydi: yo hammasi saqlanadi, yo hech narsa
- Jami ko'rishlar 400 kundan keyin ham kamaymaydi, baza band bo'lgan daqiqadagi statistika ham yo'qolmaydi

## 1.19.9

- Playerda videoning sifati bitta bo'lsa ham ko'rinadi (masalan, 720p HD)
- "Qayta o'lchash" tugmasi hamma serverda bir xil joyda: ro'yxatning o'zida, har birining ostida

## 1.19.8

- Server qo'shishda kanal kengligi so'ralmaydi: server ulangach, tezligini boshqa server o'zi o'lchaydi. Eskidan yozilgan raqamlar hisobga olinmaydi. Kerak bo'lsa, server oynasida cheklov qo'ysa bo'ladi
- `tasma move`: nusxa olinayotganda eski server qayta yonib ketsa ham, ko'chirish o'zi davom etadi

## 1.19.7

- "Serverlar" bo'limida videolar qayerda turishi bitta savol bilan tanlanadi: panel serverida, panelda ham boshqa serverlarda ham, yoki faqat boshqa serverlarda. Bir-biriga zid tanlov qilib bo'lmaydi. Tanlashdan oldin necha GB ko'chishi yoki bo'shashi aytiladi, diskda joy yetmasa, sababi yoziladi
- Videolar panelga qaytarilayotganda qaysi biri ketayotgani, foizi va qanchasi qolgani ko'rinadi. Diskka sig'maydigan video ko'chirilmaydi
- Panel qayta ishga tushganda yoki ko'chganda node'lar unga tezroq qayta ulanadi

## 1.19.6

- "Server yetishtira olmayapti" degan yolg'on ogohlantirishlar tuzatildi. Ilgari bitta tomoshabinning shikoyati yoki kechqurun mobil internetning ko'pchilikda birga sekinlashishi yetarli edi. Endi bu faqat gumon: boshqa server shu serverdan bir-ikki soniya fayl olib ko'radi va faqat haqiqatan sekin chiqsa, ogohlantirish chiqadi. Gumon asossiz chiqsa, tekshiruvlar siyraklashadi
- Kanal shkalasida sotuvchi va'da qilgan raqam emas, o'lchangan tezlik turadi. Serverlar bir-birini haftada bir marta, bo'sh paytida o'lchaydi, panelda "Qayta o'lchash" tugmasi ham bor
- Panelni ko'chirishda (`tasma move`) eski serverning paroli o'tmasa yoki u yerda parol bilan kirish yopilgan bo'lsa, parolsiz yo'li ko'rsatiladi: bitta tayyor qator eski serverda beriladi, xolos
- Serverning o'zi joyida bo'lib, tomoshabinlarning katta qismiga yo'l yomon bo'lsa, bu alohida aytiladi

## 1.19.5

- Rasmli subtitrlar (Blu-ray PGS va DVD VobSub) ham playerda chiqadi, tanlash va o'chirish matnlilari bilan bir xil. Asl fayli shu sababli saqlanib turgan videolardan ham o'zi olinadi, shundan keyin asl faylni bemalol o'chirsa bo'ladi

## 1.19.4

- Panelni yangi serverga ko'chirish: yangi serverda `tasma move ESKI_IP`. Nusxa sayt ishlab turganda olinadi, uzilsa davom etadi, oxirida fayllar solishtiriladi. O'tilgach, DNS yangilanguncha eski server so'rovlarni yangisiga uzatib turadi. Yarmida qolgan tayyorlash ham yangi serverda davom etadi. Qadamlari "Sozlamalar"da yozilgan

## 1.19.3

- Tayyorlash yarmida uzilsa (server o'chib yonsa, xizmat to'xtasa yoki xotira yetmay qolsa), qolgan joyidan davom etadi: tayyor bo'laklar saqlanadi, kodlash aynan keyingi kadrdan boshlanadi. Hali ochilmagan videoni to'xtatib, keyin "Qayta urinish" bosilsa ham shunday
- Tayyorlanayotgan paytda sifatlar tanlovi o'zgarsa, kerakli sifatning tayyor qismi qayta kodlanmaydi

## 1.19.2

- Panelda qism oynasining tepasida "‹ Orqaga" tugmasi: serialga, ro'yxatda turgan joyingizga qaytaradi. Telefon yoki brauzerning orqaga tugmasi ham endi panelni yopib yubormaydi, bitta oldingi oynaga qaytaradi
- Qism oynasida oldingi va keyingi qismga o'tish tugmalari

## 1.19.1

- Telefonda "Introni o'tkazish" bosilganda film boshqa joyga sakrab ketishi tuzatildi: tugmaning ustini vaqt chizig'i yopib qo'ygan edi. "Keyingi qism" tugmasi ham endi butunligicha bosiladi

## 1.19.0

- Introni o'tkazish: bir fasldagi qismlarning ovozi solishtiriladi, hammasida takrorlanadigan joy intro bo'ladi. O'sha payt playerda "Introni o'tkazish" tugmasi chiqadi, tomoshabin xohlasa, keyingi qismlarda o'zi o'tkazib yuboradi. Oldin yuklangan seriallarda ham ishlaydi, asl fayl kerak emas. Vaqtini panelda tuzatish, butun faslga qo'yish yoki o'chirish mumkin. Oxirgi titrlar ham topiladi: "Keyingi qism" tugmasi titrlar boshlanganda chiqadi
- Subtitrlar: MKV va MP4 ichidagi matnli subtitrlar (SRT, ASS, MP4 subtitri) tili bilan o'zi olinadi. Playerda tanlash va o'chirish mumkin, tanlov eslab qolinadi (kompyuterda C tugmasi). Panelda .srt, .ass, .vtt yuklash, nomini o'zgartirish, vaqtini surish, boshidan yoqib qo'yish bor. Serialga bir necha qismning subtitrini birdaniga yuklasa bo'ladi
- Qora hoshiya: faylning o'ziga yozib yuborilgan qora chiziqlar o'zi aniqlanadi va oynadan chiqariladi, tasvir kattaroq ko'rinadi, afisha ham usiz bo'ladi. Video qayta kodlanmaydi, har bir videoda o'chirib qo'yish mumkin
- 7.1 ovoz: fayldagi 7.1 yo'lak 5.1 bilan birga tayyorlanadi va 8 kanalli tizim ulangan qurilmaga beriladi
- Video to'liq tayyor bo'lgach, yuklangan asl fayl o'zi o'chadi: disk ikki barobar band bo'lmaydi. Undan oldin subtitrlar va bo'limlar olinadi. Tayyor nusxaga o'tmagan narsa bo'lsa (rasmli subtitr, H.265 asl tasvir), fayl qoladi va panel sababini yozadi. Doim saqlab qolish uchun "Sozlamalar"da belgi qo'yiladi
- Asl fayli o'chgan videoda ham "Qayta tayyorlash" ishlaydi: eng yuqori sifatga tegilmaydi, pastroq sifatlar tayyor nusxadan yangilanadi. Bitguncha eskilari ko'rsatiladi
- Oldin yuklangan videolarning asl fayllari o'zidan o'chmaydi, ularni "Asl fayllarni tozalash" tugmasi bir martada o'chiradi va qancha joy bo'shashini aytadi

## 1.18.0

- Tomoshabinlar serverlarga panelda yozilgan raqam bo'yicha emas, serverning haqiqiy tezligi bo'yicha taqsimlanadi. Alohida test o'tkazilmaydi: tomoshabinlarga ketayotgan bo'laklarning tezligi ko'pchilikda birdan pasaysa, shu payt chiqayotgan jami tezlik serverning real chegarasi deb olinadi va yangi tomoshabinlar darhol boshqa serverga yuboriladi. Bir muddatdan keyin chegara o'zi qayta tekshiriladi
- Ko'rayotgan tomoshabin ham qotib qolmaydi: bo'laklar sekin kela boshlasa, player boshqa serverdan keyingi bo'lakni olib solishtiradi va u ancha tez bo'lsa, filmni to'xtatmasdan o'shanga o'tadi. Tomoshabinning o'z interneti sekin bo'lsa, server almashmaydi, sifat moslashadi
- Server o'chib qolganda ham player filmni qayta ochmaydi, yuklangan qismi saqlanadi
- Ko'p odam birdan kirsa, hammasi bitta serverga tushib qolmaydi
- "Serverlar" bo'limida o'lchangan chegara va server yetishtirolmayotgani ko'rinadi

## 1.17.3

- Serialga umumiy rasm yuklash: playerda serialning hamma qismida shu ko'rinadi. Alohida rasm yuklangan qismda o'ziniki qoladi, umumiy rasm yuklanmasa, har bir qismning o'z rasmi chiqaveradi
- Serial rasmining doimiy havolasi: `/s/<serial>.jpg`

## 1.17.2

- Yangilash tayyorlanayotgan videoni uzib qo'yishi mumkin bo'lgan ikki holat yopildi. Ishlab turgan konvertorga endi umuman tegilmaydi: u ishini tugatib, yangi versiyaga o'zi o'tadi. Yangilash oxiridagi tekshiruv ham bu paytda ffmpeg ishga tushirmaydi, xotirani talashmaydi
- Fayl nega uzoq tayyorlanayotgani video oynasida aniq yoziladi: masalan "kalit kadrlar juda siyrak" yoki "H.265 formatida"
- 50/60 kadrli 4K fayllar (H.264) endi bekorga qayta kodlanmaydi, bir necha daqiqada tayyor bo'ladi
- Almashtirilayotgan faylni tayyorlashni ham to'xtatib, keyin qayta boshlasa bo'ladi: yuklangan fayl saqlanadi
- Kadr tezligi sifat yonida faqat 60 va undan yuqorida yoziladi (2160p60), 50 kadrli video shunchaki 2160p bo'lib chiqadi
- Boshida foizning o'ndan biri ham ko'rinadi (0,3%), qolgan vaqt ertaroq chiqadi

## 1.17.1

- Internet uzilsa yoki server javob bermasa, panel buni darhol aytadi va ekrandagi raqamlar soat nechadagi holat ekanini yozadi. Ilgari eski foiz va "taxminan 6 soat qoldi" yozuvi hech narsa bo'lmagandek turaverardi
- Video oynasida uch bosqich ko'rinadi: fayl yuklandi, tayyorlanyapti, eskisining o'rniga o'tadi. Ro'yxatda ham "Yangi fayl yuklandi, tayyorlanyapti: 42%" deb aniq yoziladi
- Aloqa qaytishi bilan raqamlar o'zi yangilanadi, boshqa ilovadan panelga qaytilganda ham kutib qolmaydi
- Panel internet yo'q paytda ochilsa, keyin internet qaytganda yarmida qolgan yuklash ham o'zi davom etadi

## 1.17.0

- Qurilmadan yuklash sahifa yopilsa yoki yangilansa ham faylni qayta so'ramaydi: panel qayta ochilganda qolgan joyidan o'zi davom etadi. Buning uchun yuklanayotgan faylning vaqtinchalik nusxasi shu qurilma brauzerida turadi va yuklab bo'lingach o'chiriladi. Fayl 4 GB dan katta yoki qurilmada joy kam bo'lsa, avvalgidek faylni qayta ko'rsatish kerak
- Uzoq uzilishdan keyin internet qaytsa yoki panelga qaytilsa, yuklash tugma bosilmasdan davom etadi. Ilgari bunday paytda navbat qotib qolishi mumkin edi
- Sekin va uziladigan internetda ham oxiriga yetadi: bo'laklar hajmi tezlikka moslanadi, osilib qolgan so'rov 3 daqiqa kutilmaydi
- Boshqa ilovaga o'tib qaytilganda ham yuklash tugaguncha telefon ekrani o'chmaydi
- Bitta fayl panelning ikki oynasida birdaniga yuklanmaydi
- Telefon tanlangan faylni o'chirib yuborgan bo'lsa, "internet uzildi" deb kutib turmaydi, faylni qayta tanlashni so'raydi

## 1.16.0

- "Videolar" va "Seriallar"da qidiruv: nomi va fayl nomi bo'yicha. Kirill va lotin, "o‘" va "o", katta-kichik harf farq qilmaydi, so'zlar tartibi ham
- Seriallarda qismning o'zi ham topiladi: "bo'ri 5", "2-fasl 3-qism", "s01e05". Natijadagi qism bosilsa, oynasi darhol ochiladi
- Saralash: yangilari, nomi, ko'p ko'rilgani, hajmi. Tanlov brauzerda eslab qolinadi
- "Jarayonda" va "Xato" tugmalari: faqat tayyorlanayotgan yoki to'xtab qolganlarini ko'rsatadi
- Uzun ro'yxat 40 tadan ochiladi, mingta videoda ham panel sekinlashmaydi
- Qismi ko'p serial ichida ham qidiruv va fasl tugmalari bor. Qismni ochib qaytganda ro'yxat turgan joyida qoladi
- "Yuklanganlardan tanlash" va "Serverdan" oynalarida qidiruv va "Hammasini belgilash"; statistika va node oynasidagi ro'yxatlarda ham qidiruv

## 1.15.2

- Fayl almashtirilayotganda yuklash foizi, tezligi va chizig'i "Videolar" ro'yxatining o'zida ko'rinadi. Seriallar ro'yxatida ham qaysi qism yuklanayotgani foizi bilan yoziladi
- Yuklash foizi oyna ochib yopilganda qotib qolmaydi
- Qurilmadan yuklash yarmida to'xtab qolsa, "Davom ettirish" tugmasi chiqadi: shu fayl yana tanlansa, qolgan joyidan ketadi. Almashtirishda "Boshqa fayl" tugmasi ham bor
- Fayl almashtirilayotganda eski havoladan "Qayta yuklash" tugmasi ko'rinmaydi va eski havola qayta ishga tushmaydi

## 1.15.1

- "Videolar"da xato bilan to'xtagan yozuvlarni birdaniga o'chirish tugmasi: ro'yxatdan keraklisini belgilaysiz, ochiq videolarga tegilmaydi
- Havoladan yuklashda 400 va 410 xatolari tushunarli yoziladi

## 1.15.0

- "Serverlar"da server ustiga bossangiz, undagi hamma video ko'rinadi: ko'chirilayotgani foizi bilan, navbatdagisi, xatosi, to'xtatilgani va tayyori. Shu yerda bittasini yoki hammasini to'xtatib, qayta yoqsa bo'ladi
- Boshqa serverga ko'chirish foizi "Videolar" ro'yxatida va serial qismlari yonida ham ko'rinadi

## 1.14.1

- Serial ro'yxatida, serial oynasida va qismning o'zida tayyorlanish foizi yurib turadigan chiziq bilan ko'rinadi. Tugma bosilgach holat 3 soniyada yangilanadi (oldin 10 soniyagacha kutardi)
- "Serverlar"da har bir serverning bo'sh joyi yonida diskning umumiy hajmi ham yozilgan

## 1.14.0

- "To'xtatish" tugmasi: qayta tayyorlash, sifat qo'shish yoki havoladan yuklash istalgan payt to'xtatiladi, ochiq video hozirgi holicha ko'rsatilaveradi. Serial oynasida hammasini birdaniga to'xtatsa ham bo'ladi
- Videoning to'liq nusxasini boshqa serverga ko'chirishni to'xtatish va qayta yoqish: videoning oynasida, "Qaysi serverlarda" bo'limida. Kesh orqali uzatish davom etaveradi

## 1.13.3

- Node serverda `tasma` faqat o'ziga tegishli buyruqlarni ko'rsatadi, panel dasturining fayllari esa unga ko'chirilmaydi

## 1.13.2

- "Qayta tayyorlash" serial oynasida har bir qismning yonida turadi, "Hamma qismni qayta tayyorlash" esa hammasini birdaniga navbatga qo'yadi. Tayyor bo'lguncha eski nusxalar ko'rsatiladi
- Past bitreytli filmda pastki sifatlar bir-biridan aniq farq qiladi: har biri asl bitreytning o'z o'lchamiga mos ulushini oladi. Masalan, asli 1,4 Mbit/s bo'lsa, 720p taxminan 0,8, 480p esa 0,4 Mbit/s

## 1.13.1

- Pastroq sifatlar bitreyti asl fayl bitreytidan kelib chiqib cheklanadi: past bitreytli filmning 720p nusxasi asl 1080p'dan og'ir bo'lib qolmaydi. Disk va kanal tejaladi

## 1.13.0

- Serial qismlari serialning o'z oynasida yuklanadi va faqat o'sha yerda ko'rinadi, umumiy "Videolar" ro'yxatida chiqmaydi. Yuklanish va tayyorlanish holati har bir qismning yonida
- Video yoki qism fayli xato bo'lsa, "Faylni almashtirish" bilan to'g'risi yuklanadi: qurilmadan, havoladan yoki serverdagi papkadan. Havola, nom, rasm, statistika va serialdagi o'rni o'zgarmaydi, yangisi tayyor bo'lguncha eskisi ko'rsatiladi
- Oldin yuklangan videoni uning o'z oynasidan ham serialga qo'shsa bo'ladi. "Yuklanganlardan tanlash"da nomi serialga mos kelganlari boshida turadi

## 1.12.1

- Yangi video oynasida faqat faylning o'z sifatidan past sifatlar ko'rinadi. Asl sifati fayl yuklanayotgan paytdayoq aniqlanadi

## 1.12.0

- Player burchagida sayt nomi: ekrandan yozib olingan nusxa qaysi saytdan ekani bilinib turadi. Player qaysi ruxsat etilgan saytda ochilsa, o'shaning nomi chiqadi, o'rniga o'z matningizni ham yozsa bo'ladi. Yozuv kichik va xira, ikki daqiqada bir boshqa burchakka o'tadi, reklama paytida ko'rinmaydi. Sozlamalarda yoqiladi

## 1.11.0

- Yuklagan faylingizning o'zi HEVC (H.265) bo'lsa, uni qayta kodlamasdan asl holicha ham uzatish mumkin, HDR10 va HLG ham saqlanadi. Har bir videoda uning o'z oynasida yoqiladi, hamma yangi video uchun Sozlamalarda. Boshqa kodekdagi fayldan HEVC yasalmaydi
- H.264 nusxa ham doim tayyorlanadi: player qurilma ocha olsa HEVC'ni, ocholmasa yoki internet yetmasa H.264'ni o'zi tanlaydi. Sifat menyusida "1080p HEVC" yoki "2160p HDR" ko'rinadi

## 1.10.0

- 5.1 ovoz endi stereoga aylantirilmaydi, 5.1 holicha uzatiladi va playerda "5.1" belgisi bilan ko'rinadi. Avval yuklangan video uchun uni ochib, "Qayta tayyorlash"ni bosing

## 1.9.0

- Sifatlarga bo'lish endi majburiy emas: yangi video faqat asl sifatida tayyor bo'ladi. Pastroq sifatlar har bir videoning o'z oynasida tanlanadi, istalgan paytda qo'shiladi yoki o'chiriladi
- Hamma yangi video avvalgidek o'zi bo'linishi uchun Sozlamalarda "Yangi videolar o'zi sifatlarga bo'linsin" belgisi bor
- Tayyorlash ketayotganda tanlov o'zgarsa, ish to'xtab, yangi tanlov bilan davom etadi
- Asl fayl o'chirilgan bo'lsa ham sifat qo'shsa bo'ladi

## 1.8.0

- Hudud bo'yicha cheklash: videolar faqat tanlangan davlatlarda ochiladi yoki tanlangan davlatlarda yopiladi. Hamma video uchun "Sozlamalar"da, bitta video uchun uning o'z oynasida
- Yopiq hududdagi tomoshabin player o'rnida "Kontent sizning hududingizda ko'rsatilmaydi" degan yozuvni ko'radi
- Davlatlar bazasi serverning o'zida turadi va haftada bir yangilanadi, tomoshabin manzili hech qayerga yuborilmaydi

## 1.7.1

- "Serverlar" bo'limida har bir server, panel serverining o'zi ham, CPU va RAM holatini ko'rsatadi. 3 soniyada bir yangilanadi

## 1.7.0

- Televizorga uzatish: Safari'da AirPlay, Chrome'da (kompyuter va Android) Chromecast. Televizor videoni serverdan o'zi oladi, telefon pult bo'lib qoladi: pauza, vaqt, ovoz, til, keyingi qism
- Telefonda xato oynasidagi "Qayta urinish" tugmasini pastki panel to'sib turmaydi

## 1.6.3

- Playerdagi sifat tugmasida ham hozirgi sifat ko'rinadi: "Avto (720p)"
- Sifatlar yonida rangli belgilar: HD (720p), FHD (1080p), 2K (1440p), 4K (2160p)
- Seriallarda oldingi va keyingi qism tugmalari: kompyuterda pastda, telefonda o'rtadagi pauzaning ikki chetida

## 1.6.2

- Ketma-ket reklamalar playerning to'liq o'lchamida chiqadi. "Reklama 2/3" soni VAST'da burchakdagi yozuvda, Yandex'da esa reklama yuklanayotganda ko'rinadi
- VAST reklamada ovozni o'chirish va yoqish tugmasi (kompyuterda M tugmasi ham). Tanlov ketma-ket kelgan keyingi reklamaga o'tadi, film esa o'z ovozida boshlanadi

## 1.6.1

- Film boshida reklamalar ketma-ket chiqadi: avval Yandex, keyin bir nechta VAST. Tepasida "Reklama 1/3", "2/3" deb sanab turadi
- VAST uchun ikkita alohida son: film boshida nechta va film davomida yana necha marta
- "Ketma-ketlikni ko'rish" tugmasi: panelda hammasini birga sinab, har birining natijasini ko'rsatadi
- Birinchi bosishda saytdagi boshqa skript yangi oyna ochsa, boshidagi reklama yo'qolmaydi: tomoshabin qaytguncha kutadi
- Bir xil VAST reklama ikkinchi marta chiqqanda ham ko'rishlar tarmoqqa yuboriladi

## 1.6.0

- Havola orqali yuklash: faylni server o'zi yuklab oladi, sahifani yopsangiz ham davom etadi. Bir nechta havolani birdaniga qo'yish mumkin, seriallarga ham ishlaydi
- Aloqa uzilsa yoki server qayta yoqilsa, yuklash qolgan joyidan davom etadi
- Yandex Disk, Google Drive va Dropbox'ning ochiq ulashish havolalari ham qabul qilinadi
- VAST reklama har bir tanaffusda faqat bir marta so'raladi: ikkinchi so'rovga ba'zi tarmoqlar "reklama yo'q" deb javob berardi
- "Tekshirib ko'rish" qaysi server nima javob qaytarganini ham ko'rsatadi

## 1.5.0

- Playerda reklama: Yandex (РСЯ) video reklamasi va istalgan tarmoqning VAST havolasi, ikkalasi ham paneldan yoqiladi va o'chiriladi
- Yandex uchun Page ID (partnerId), kategoriya va blok ID (impId) yoziladi yoki tayyor kod joylanadi
- VAST uchun havola va bir videoda necha marta chiqishi tanlanadi
- "Tekshirib ko'rish" tugmasi reklama nega chiqmaganini aytadi. Reklama yuklanmasa, film kutdirmasdan davom etadi

## 1.4.3

- Sekundiga 50 yoki 60 kadrli videolarda sifat yonida kadr tezligi ham ko'rinadi, masalan 1080p60

## 1.4.2

- Sifat menyusida "Avto" yonida hozirgi sifat ko'rinadi, masalan "Avto (480p)"
- Telefonda pauza tugmasining ikki yonida 10 soniya orqaga va oldinga tugmalari chiqadi

## 1.4.1

- Yangilash paytida panelda rangli chiziq, foiz va hozirgi bosqich ko'rinib turadi
- Telefonda video ijro paytida ekranga tegilsa, o'rtada katta pauza tugmasi chiqadi

## 1.4.0

- Yuklangan video darhol asl sifatida ochiladi, navbat kutmaydi. Qolgan sifatlar tayyor bo'lgach, playerdagi tanlovga o'zi qo'shiladi
- Bir nechta sifat tanlangan bo'lsa ham asl sifat qayta kodlanmaydi, faqat undan pastlari tayyorlanadi
- Player ishga tushguncha videodan olingan kadr ko'rinadi, uni paneldan o'z rasmingizga almashtirish mumkin
- Har bir videoning doimiy rasm havolasi bor: /v/ID.jpg
- Avtomatik kadr videoning besh joyidan tanlanadi, qorong'i kadr kamroq chiqadi

## 1.3.2

- Piksel nisbati sal farq qiladigan videolar (masalan 852x480) ham qayta kodlanmaydi

## 1.3.1

- Ubuntu yoki Tasma yangilanganda tayyorlanayotgan video endi boshidan boshlanmaydi
- Bitta sifatli H.264 videolar qayta kodlanmaydi, faqat bo'laklanadi: tezroq tayyor bo'ladi va sifati o'zgarmaydi
- Xotira kam bo'lsa, konvertor tejamli usulga o'zi o'tadi va cheksiz qaytadan boshlanmaydi
- Panel qayta ishga tushayotganda "502" o'rniga o'zi yangilanadigan sahifa chiqadi

## 1.3.0

- Node serverlar: videolar paneldan alohida serverlarda turadi va uzatiladi, yangi server bitta buyruq bilan ulanadi
- Yuklama taqsimlanadi: server kanali to'lib borsa, boshqa node'lar ko'rilayotgan bo'laklarni keshlab uzatadi
- Server o'chib qolsa, player ko'rishni boshqa serverdan davom ettiradi
- Panel va video havolalari alohida domenlarda: masalan panel.sayt.uz va video.sayt.uz. Video domenida panel ko'rinmaydi
- Domen almashsa, eski domendagi player kodlari ham ishlayveradi
- Statistikada har bir serverning kanali, tomoshabinlari va diski

## 1.2.0

- Statistika sahifasi: hozir nechta tomoshabin borligi va qancha kanal band bo'lgani ko'rinadi
- Har bir video va serial bo'yicha tomoshabinlar, kanal, trafik va ko'rishlar soni
- Panelda "Yangilash" tugmasi: avval zaxira nusxa olinadi, yangi versiya ishlamasa, avvalgisi qaytadi

## 1.1.0

- Serverning o'z domeni va SSL paneldan ulanadi
- Playerda qismlar video boshlanmasdan oldin ham tanlanadi

## 1.0.0

- Birinchi versiya

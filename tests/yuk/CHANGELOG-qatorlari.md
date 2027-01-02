# P2P: o'zgarishlar ro'yxati uchun qatorlar (6 tilda)

## en (CHANGELOG.md)
- P2P for a large audience: when several thousand people watched at once, matching viewers with each other kept the server busy, the panel opened slowly and viewers got fewer pieces from each other. Now a separate light program does the matching. In our test a server with 2 processor cores handled 60,000 viewers at once without an error, and the panel kept opening at once
- P2P: the fixed limit of 20,000 viewers is gone. Tasma works out from the free power and memory of your server how many viewers can take part and shows the number in the panel, under the P2P switch. There is nothing to set
- P2P with several servers: when the panel server is nearly full, your other servers take the next viewers by themselves, so each added server makes room for more. If there is no room anywhere, the viewer simply watches from the server as usual
- P2P on live channels and webinars: viewers no longer ask the panel about every new piece, so a large broadcast loads the panel much less
- The web server of every Tasma server now accepts more connections at once. With Ubuntu's usual setting a few thousand viewers could already meet slow answers. If you have changed this setting yourself, it stays as it is

## uz (CHANGELOG.uz.md)
- Ko‘p tomoshabinli P2P: bir paytda bir necha ming kishi ko‘rganda, tomoshabinlarni bir-biri bilan tanishtirish serverni band qilib qo‘yardi, panel sekin ochilar, tomoshabinlar ham bir-biridan kamroq bo‘lak olardi. Endi buni alohida yengil dastur bajaradi. Sinovda protsessori 2 yadroli server bir paytda 60 000 tomoshabinni bitta xatosiz ko‘tardi, panel esa darhol ochilaverdi
- P2P: 20 000 tomoshabinlik qat’iy chegara olib tashlandi. Nechta tomoshabin qatnasha olishini Tasma serveringizning bo‘sh quvvati va xotirasidan o‘zi hisoblaydi va panelda, P2P tugmasi ostida ko‘rsatadi. Hech narsa sozlash shart emas
- Bir necha serverli P2P: panel serveri to‘lishiga yaqin qolganda keyingi tomoshabinlarni boshqa serverlaringiz o‘zi qabul qiladi, qo‘shilgan har bir server yana joy ochadi. Hech qayerda joy qolmasa, tomoshabin videoni odatdagidek serverdan ko‘raveradi
- Efir va vebinarlarda P2P: tomoshabinlar endi har bir yangi bo‘lak uchun panelga murojaat qilmaydi, katta efir panelni ancha kam band qiladi
- Har bir Tasma serverining veb-serveri endi bir paytda ko‘proq ulanish qabul qiladi. Ubuntu’ning odatdagi sozlamasida bir necha ming tomoshabindayoq javoblar sekinlashishi mumkin edi. Bu sozlamani o‘zingiz o‘zgartirgan bo‘lsangiz, unga tegilmaydi

## ru (CHANGELOG.ru.md)
- P2P для большой аудитории: когда одновременно смотрели несколько тысяч человек, знакомство зрителей друг с другом занимало сервер, панель открывалась медленно, а фрагментов друг от друга зрители получали меньше. Теперь этим занимается отдельная лёгкая программа. В нашей проверке сервер с 2 ядрами процессора выдержал 60 000 зрителей одновременно без единой ошибки, а панель открывалась сразу
- P2P: жёсткого предела в 20 000 зрителей больше нет. Tasma сама считает по свободной мощности и памяти вашего сервера, сколько зрителей могут участвовать, и показывает число в панели, под переключателем P2P. Настраивать ничего не нужно
- P2P на нескольких серверах: когда сервер панели почти заполнен, следующих зрителей сами принимают остальные ваши серверы, и каждый добавленный сервер даёт ещё место. Если места нет нигде, зритель просто смотрит с сервера, как обычно
- P2P в эфирах и на вебинарах: зрители больше не обращаются к панели за каждым новым фрагментом, и большой эфир нагружает её намного меньше
- Веб-сервер каждого сервера Tasma теперь принимает больше соединений одновременно. С обычной настройкой Ubuntu ответы могли замедляться уже при нескольких тысячах зрителей. Если вы сами меняли эту настройку, она останется вашей

## uk (CHANGELOG.uk.md)
- P2P для великої аудиторії: коли одночасно дивилися кілька тисяч людей, знайомство глядачів одне з одним займало сервер, панель відкривалася повільно, а фрагментів одне від одного глядачі отримували менше. Тепер це робить окрема легка програма. У нашій перевірці сервер із 2 ядрами процесора витримав 60 000 глядачів одночасно без жодної помилки, а панель відкривалася відразу
- P2P: жорсткої межі у 20 000 глядачів більше немає. Tasma сама рахує за вільною потужністю й пам’яттю вашого сервера, скільки глядачів можуть брати участь, і показує число в панелі, під перемикачем P2P. Налаштовувати нічого не потрібно
- P2P на кількох серверах: коли сервер панелі майже заповнений, наступних глядачів самі приймають інші ваші сервери, і кожен доданий сервер дає ще місце. Якщо місця немає ніде, глядач просто дивиться із сервера, як зазвичай
- P2P в ефірах і на вебінарах: глядачі більше не звертаються до панелі за кожним новим фрагментом, і великий ефір навантажує її значно менше
- Вебсервер кожного сервера Tasma тепер приймає більше з’єднань одночасно. Зі звичайним налаштуванням Ubuntu відповіді могли сповільнюватися вже за кількох тисяч глядачів. Якщо ви самі змінювали це налаштування, воно залишиться вашим

## be (CHANGELOG.be.md)
- P2P для вялікай аўдыторыі: калі адначасова глядзелі некалькі тысяч чалавек, знаёмства гледачоў паміж сабой займала сервер, панэль адкрывалася павольна, а фрагментаў адзін ад аднаго гледачы атрымлівалі менш. Цяпер гэта робіць асобная лёгкая праграма. У нашай праверцы сервер з 2 ядрамі працэсара вытрымаў 60 000 гледачоў адначасова без ніводнай памылкі, а панэль адкрывалася адразу
- P2P: жорсткай мяжы ў 20 000 гледачоў больш няма. Tasma сама лічыць па свабоднай магутнасці і памяці вашага сервера, колькі гледачоў могуць удзельнічаць, і паказвае лік у панэлі, пад пераключальнікам P2P. Наладжваць нічога не трэба
- P2P на некалькіх серверах: калі сервер панэлі амаль запоўнены, наступных гледачоў самі прымаюць астатнія вашы серверы, і кожны дададзены сервер дае яшчэ месца. Калі месца няма нідзе, глядач проста глядзіць з сервера, як звычайна
- P2P у эфірах і на вэбінарах: гледачы больш не звяртаюцца да панэлі па кожны новы фрагмент, і вялікі эфір нагружае яе значна менш
- Вэб-сервер кожнага сервера Tasma цяпер прымае больш злучэнняў адначасова. Са звычайнай наладай Ubuntu адказы маглі запавольвацца ўжо пры некалькіх тысячах гледачоў. Калі вы самі мянялі гэту наладу, яна застанецца вашай

## kk (CHANGELOG.kk.md)
- Үлкен аудиторияға арналған P2P: бір уақытта бірнеше мың адам көргенде, көрермендерді бір-бірімен таныстыру серверді бос қоймайтын, панель баяу ашылатын, көрермендер де бір-бірінен азырақ бөлік алатын. Енді мұны бөлек жеңіл бағдарлама атқарады. Сынақта процессоры 2 ядролы сервер бір уақытта 60 000 көрерменді бірде-бір қатесіз көтерді, ал панель бірден ашыла берді
- P2P: 20 000 көрермендік қатаң шек алынып тасталды. Қанша көрермен қатыса алатынын Tasma серверіңіздің бос қуаты мен жадынан өзі есептейді және панельде, P2P қосқышының астында көрсетеді. Ештеңе баптаудың қажеті жоқ
- Бірнеше сервердегі P2P: панель сервері толуға жақындағанда, келесі көрермендерді басқа серверлеріңіз өздері қабылдайды, қосылған әр сервер тағы орын ашады. Еш жерде орын қалмаса, көрермен бейнені әдеттегідей серверден көре береді
- Эфир мен вебинарлардағы P2P: көрермендер енді әр жаңа бөлік үшін панельге жүгінбейді, үлкен эфир панельге әлдеқайда аз жүк түсіреді
- Әр Tasma серверінің веб-сервері енді бір уақытта көбірек қосылым қабылдайды. Ubuntu-дың әдеттегі баптауымен бірнеше мың көрерменде-ақ жауаптар баяулауы мүмкін еді. Бұл баптауды өзіңіз өзгерткен болсаңыз, ол сол күйінде қалады

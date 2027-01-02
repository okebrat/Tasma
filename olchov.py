"""Tarjimonlarni solishtirish (vaqtinchalik): llama-server ishlab turibdi. olchov.py NOMI TUR YADRO uzga|uzdan

Natija to'liq bo'lmasa (bitta gap tushib qolsa, bo'sh kelsa yoki server javob bermasa), ish xato bilan tugaydi.
"""
import json, os, re, sys, time, unicodedata, urllib.request
name, kind, cores = sys.argv[1], sys.argv[2], int(sys.argv[3])
HF = "https://huggingface.co/datasets/google/fleurs/resolve/main/data/%s/test.tsv"
# Film gaplari: o'zimiz yozdik. Qisqa, hissiy, inkorli, ismli, sonli, iborali, sen/siz
RU = """Ладно, поехали домой, мама ждёт.
Я же тебе говорил: не лезь не в своё дело.
Ну ты даёшь! Сколько лет, сколько зим!
Ты мне не отец, и никогда им не был.
Стой! Не стреляй, он без оружия.
Она ушла три года назад и ни разу не позвонила.
Господин полковник, связи с лагерем нет уже двое суток.
Только не говори маме, что я курил.
Если до полуночи не вернусь, уезжайте без меня.
Да пошёл ты со своими советами!
Это не я убил Марата, клянусь.
Вы опоздали на сорок минут. Совещание давно закончилось.
У меня руки не доходят до этого ремонта.
Не смей так со мной разговаривать!
Дедушка, расскажи ещё раз, как ты встретил бабушку.
Мы не можем ждать до завтра, её нужно оперировать сейчас.
Он не то чтобы врёт, просто недоговаривает.
Анна Сергеевна, вас к телефону.
Держись крепче, сейчас тряхнёт!
Кому ты звонишь? Положи трубку. Живо.
За эти деньги я бы и пальцем не пошевелил.
Думаешь, мне легко было тебя отпустить?
Открывай, полиция!
Ничего страшного, до свадьбы заживёт.
Я не уверен, что он вообще приедет в Самарканд.
Осталось два патрона, а их четверо.
Поздравляю, у вас девочка, три килограмма двести.
Прости меня. Я не должен был тебя бросать.
Тихо! Кажется, там кто-то есть.
Хватит ныть, вставай и пошли.""".split("\n")
EN = """Where have you been? I was worried sick!
Put the gun down. Nobody has to get hurt.
You're kidding me, right?
I never said I loved you. I said I needed you.
Get out of my house before I call the cops.
Dad, please don't go. Not tonight.
We've got twelve minutes before the whole building blows.
Nobody leaves this room until I find out who did it.
She's not breathing! Somebody call an ambulance!
I don't owe you anything, Michael.
It's not what it looks like, I swear.
Your Honor, my client has never been to Chicago.
Long story short, we lost everything.
Don't you dare hang up on me!
He can't know we were here.
Would you like some tea, Mrs. Collins?
I'm not afraid of you anymore.
Easy, tiger. We're on the same side.
They took my son, and I want him back.
Is that supposed to scare me?
You have the right to remain silent.
Let's call it a day, I'm beat.
If you hadn't lied to me, she would still be alive.
Who told you that? Was it Sarah?
There were seven of us. Only two made it out.
Shut up and drive!
I'd rather die than work for him.
Hang in there, buddy, help is on the way.
What do you mean, the money is gone?
Good night, sweetheart. Sleep tight.""".split("\n")


UZ = """Qani ketdik uyga, oyim kutib o‘tiribdi.
Senga necha marta aytaman, bu ishga aralashma deb?
Voy, o‘zingmisan? Ko‘rinmay ketding-ku!
Sen mening akam emassan, hech qachon bo‘lmagansan ham.
To‘xta, otma! Uning qo‘lida hech narsa yo‘q.
Uch yil bo‘ldi ketganiga, biror marta telefon ham qilmadi.
Dadamga chekkanimni aytib qo‘ymagin, xo‘pmi?
Yarim kechagacha qaytmasam, meni kutmanglar.
Bor-e, maslahating o‘zingga siylov!
Qodirni men o‘ldirganim yo‘q, xudo haqi.
Qirq daqiqa kechikdingiz, majlis allaqachon tugagan.
Shu uyni ta’mirlashga sira qo‘lim tegmayapti.
Men bilan bunaqa gaplashma!
Buvijon, bobom bilan qanday tanishganingizni yana bir aytib bering.
Ertagacha kutib bo‘lmaydi, hoziroq operatsiya qilish kerak.
Yolg‘on gapirayotgani yo‘g‘-u, lekin nimanidir yashiryapti.
Nigora opa, sizni telefonga chaqirishyapti.
Kimga telefon qilyapsan? Go‘shakni qo‘y, tez bo‘l.
Shu pulga barmog‘imni ham qimirlatmayman.
Seni qo‘yib yuborish menga oson bo‘ldi deb o‘ylaysanmi?
Hechqisi yo‘q, to‘yingacha tuzalib ketadi.
U Samarqandga kelarmikin, bilmadim.
Ikkita o‘q qoldi, ular esa to‘rtta.
Tabriklayman, qizli bo‘ldingiz, uch kiloyu ikki yuz gramm.
Kechir meni. Seni tashlab ketmasligim kerak edi.
Jim! U yerda kimdir bor shekilli.
Bo‘ldi, yig‘lama, tur, ketdik.
Ko‘zingga qara, mashina kelyapti!
Bu gap shu yerda qolsin, hech kimga og‘iz ochma.
Mayli, sen aytgancha bo‘la qolsin, lekin keyin o‘zingdan ko‘r.""".split("\n")


def rows(code):
    out = {}
    for r in urllib.request.urlopen(HF % code, timeout=60).read().decode().split("\n"):
        x = r.split("\t")
        if len(x) > 4:
            out[int(x[0])] = x[2]
    return out


PAIRS = {"sh": "ш", "ch": "ч", "o'": "ў", "g'": "ғ", "yo": "ё", "yu": "ю", "ya": "я", "ts": "ц"}
BACK = dict([(b, a) for a, b in PAIRS.items()] + list(zip("абдефгҳижклмнопқрстувхйз", "abdefghijklmnopqrstuvxyz")) + [("э", "e"), ("ы", "i"), ("ъ", "'"), ("ь", ""), ("щ", "sh")])


def norm(s):
    """Ikkalasi ham lotincha, bir xil tutuq belgisi bilan: aks holda yozuvlar farqi xato bo'lib ko'rinardi."""
    s = re.sub("[‘’ʻʼ`´']", "'", unicodedata.normalize("NFC", s).lower())
    return " ".join(re.sub(r"[^\w' ]", " ", "".join(BACK.get(c, c) for c in s)).split())


def chrf(got, ref, top=6, beta=2):
    def grams(s, n):
        d = {}
        for i in range(len(s) - n + 1):
            d[s[i:i + n]] = d.get(s[i:i + n], 0) + 1
        return d
    total = []
    for n in range(1, top + 1):
        hit = a = b = 0
        for h, r in zip(got, ref):
            x, y = grams(h.replace(" ", ""), n), grams(r.replace(" ", ""), n)
            hit += sum(min(v, y.get(k, 0)) for k, v in x.items()); a += sum(x.values()); b += sum(y.values())
        p, q = hit / max(a, 1), hit / max(b, 1)
        total.append((1 + beta ** 2) * p * q / (beta ** 2 * p + q) if p + q else 0)
    return 100 * sum(total) / top


def ask(text, source, to):
    if kind == "hy":
        msg = "Translate the following text into %s. Note that you should only output the translated result without any additional explanation:\n\n%s" % (to, text)
        extra = {"temperature": 0, "top_k": 1, "repeat_penalty": 1.05}
    else:
        msg = "Translate this line of film dialogue from %s into natural spoken %s. Keep the meaning, names, numbers and negation exactly. Output only the translation.\n\n%s" % (source, to + (", in the Latin script" if to == "Uzbek" else ""), text)
        extra = {"temperature": 0, "top_k": 1, "chat_template_kwargs": {"enable_thinking": False}}
    body = dict({"messages": [{"role": "user", "content": msg}], "max_tokens": 400}, **extra)
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8080/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=900))
    out = (r["choices"][0]["message"].get("content") or "").strip()
    return out, r.get("usage", {}).get("completion_tokens", 0), r["choices"][0].get("finish_reason")


def peak():
    pid = os.environ["SERVER"]
    return int(re.search(r"VmHWM:\s+(\d+)", open("/proc/%s/status" % pid).read())[1]) // 1024


what = sys.argv[4]
sets = [("film ru-uz", "Russian", RU, None), ("film en-uz", "English", EN, None)] if what == "uzga" else [("film uz-ru", "Uzbek", UZ, None), ("film uz-en", "Uzbek", UZ, None)]
done, bad = {}, 0
for title, source, lines, ref in sets:
    t, tokens, got = time.time(), 0, []
    for line in lines:
        out, n, why = ask(line, source, {"ru": "Russian", "en": "English", "uz": "Uzbek"}[title[-2:]])
        tokens += n
        got.append(out)
        if not out or why != "stop":
            bad += 1
            print("YOMON", why, line, "=>", out[:200], flush=True)
    took, words = time.time() - t, sum(len(x.split()) for x in lines)
    nums = [(a, b) for a, b in zip(lines, got) if sorted(re.findall(r"\d+", a)) != sorted(re.findall(r"\d+", b))]
    print("== %s | %s | %d yadro | %d gap | %.1f soniya | %.1f so'z/s | %.1f token/s | xotira %d MB | kirillcha %d | raqami mos emas %d%s" % (
        name, title, cores, len(got), took, words / took, tokens / took, peak(), sum(bool(re.search("[а-яёўқғҳ]", x.lower())) for x in got), len(nums),
        " | chrF++ %.1f" % chrf([norm(x) for x in got], [norm(x) for x in ref]) if ref else ""), flush=True)
    for k, (a, b) in enumerate(zip(lines, got)):
        if ref is None or k % 4 == 0:
            print("  %s\n    %s%s" % (a, b.replace("\n", " ⏎ "), "\n    [odam: %s]" % ref[k] if ref else ""), flush=True)
    done[title] = got
want = sum(len(x[2]) for x in sets)
have = sum(len(x) for x in done.values())
with open("natija-%s-%d.json" % (name, cores), "w", encoding="utf-8") as f:
    json.dump(done, f, ensure_ascii=False, indent=1)
print("TO'LIQ: %d / %d gap, yomoni %d" % (have, want, bad))
sys.exit(0 if have == want and not bad else 1)

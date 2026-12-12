"""2026-12-12 (CEO: "email template bhi banao jo mail jayega donor ko, ngo ko, uplift ke baare mein, sahyog setu ke
baare mein"). Outreach emails for donors / CSR teams, NGOs and founders / incubators, in the poster look:
both logos, today's impact numbers, the four Uplift Live Foundation sectors (full names), what working together
means for that reader, the matching LinkedIn poster, and Uplift's social links.

    from languages.outreach_emails import render_email
    subject, html, text = render_email("donor", "en", name="Ms Sharma", organisation="ABC Foundation",
                                       sender="Abhishek Agrawal", role="Chief Executive Officer")

Email-safe HTML: tables, inline styles, hosted images (sahyogsetu.in/public/static/share/), plain-text copy.
No money amounts anywhere (standing rule for public Uplift material).
"""
import html as _h

IMG = "https://sahyogsetu.in/public/static/share/"
SITE = "https://sahyogsetu.in/"
ULF_SITE = "https://www.upliftlivefoundation.org/"
CONTACT = "connect@upliftlivefoundation.org"
SOCIAL = [("facebook", "https://www.facebook.com/upliftlivefoundation.org"), ("instagram", "https://www.instagram.com/upliftlivefoundationorg"),
          ("linkedin", "https://www.linkedin.com/company/uplift-live-foundation"), ("x", "https://x.com/upliftlive"),
          ("youtube", "https://www.youtube.com/@UpliftLiveFoundation")]
SECTORS = {"en": ["Social Protection & Financial Inclusion", "Livelihood Enhancement & Entrepreneurship Development",
                  "Institutional Strengthening & Community Development", "Digital Empowerment & Cyber Awareness"],
           "hi": ["सामाजिक सुरक्षा और वित्तीय समावेशन (Social Protection & Financial Inclusion)",
                  "आजीविका संवर्धन और उद्यमिता विकास (Livelihood Enhancement & Entrepreneurship Development)",
                  "संस्थागत सुदृढ़ीकरण और सामुदायिक विकास (Institutional Strengthening & Community Development)",
                  "डिजिटल सशक्तिकरण और साइबर जागरूकता (Digital Empowerment & Cyber Awareness)"]}

T = {
    "donor": {"en": {
        "subject": "Partnering to take government schemes and skills to the last mile",
        "pre": "Uplift Live Foundation and Sahyog Setu: a ready platform for your CSR or giving programme.",
        "hello": "Dear {name},",
        "intro": ["I am writing from Uplift Live Foundation, a women-led, not-for-profit trust that helps families reach the government schemes, skills and safety they are entitled to.",
                  "Our free portal, Sahyog Setu (sahyogsetu.in), brings 4,600+ central and state schemes, eligibility checks, business guides and practical quizzes with certificates into one place, in English and Hindi. Our team takes it to the ground through scheme camps and trainings with SHG women, youth, workers and farmers."],
        "with_title": "How {organisation} can work with us",
        "with": [("A ready platform", "Use Sahyog Setu for your community programme from day one: schemes, eligibility checks, quizzes and certificates."),
                 ("Training on the ground", "Scheme camps and sessions with SHGs, youth, workers and farmers in your focus districts."),
                 ("Clear reports", "District-wise reach and learning results for your reviews, privacy-safe (no small groups shown)."),
                 ("Your programme name", "On the quizzes, certificates and camp material of the programme you support.")],
        "cred": "Uplift Live Foundation is registered under the Indian Trusts Act, 1882, with 12A/12AB and 80G registration and CSR-1 registration CSR00079080.",
        "ask": "Could we have a 20-minute call in the next two weeks to see how this fits your plans?",
        "btn": "Reply to set up a call", "poster": "linkedin-partner-photo.png", "poster_link": SITE + "scheme-viewer/"},
    },
    "ngo": {"en": {
        "subject": "Use Sahyog Setu free in your trainings: let's collaborate",
        "pre": "Schemes, eligibility checks, quizzes with certificates and group quiz shows for your sessions, at no cost.",
        "hello": "Dear {name},",
        "intro": ["Greetings from Uplift Live Foundation. Like {organisation}, we work with communities every day, and we have built a free tool that we would be glad to share with you.",
                  "Sahyog Setu (sahyogsetu.in) lists 4,600+ government schemes with simple eligibility checks, and has practical quizzes on schemes, SHGs, business and cyber safety. Participants can join from their own phone without a login, or play together as a group on one laptop or projector."],
        "with_title": "What your team gets",
        "with": [("Free, no login", "Participants join from their own phone, or as a group in the room."),
                 ("Group quiz show", "One laptop or projector for the whole room, with points and helps."),
                 ("Certificates", "In each participant's or each group's own name."),
                 ("Next-session sheet", "Topic-wise results that show what to teach again.")],
        "cred": "",
        "ask": "We would be happy to run a short demo for your field team, online or in person. Would that be useful?",
        "btn": "Reply to plan a demo", "poster": "linkedin-ngo.png", "poster_link": SITE + "quizzes/"},
        "hi": {
        "subject": "अपनी ट्रेनिंग में सहयोग सेतु मुफ़्त में इस्तेमाल करें: साथ मिलकर काम करें",
        "pre": "योजनाएँ, पात्रता जाँच, प्रमाण पत्र वाले क्विज़ और ग्रुप क्विज़ शो, बिना किसी खर्च के।",
        "hello": "आदरणीय {name},",
        "intro": ["उपलिफ्ट लाइव फ़ाउंडेशन की ओर से नमस्कार। {organisation} की तरह हम भी रोज़ समुदायों के साथ काम करते हैं, और हमने एक मुफ़्त टूल बनाया है जिसे हम आपके साथ साझा करना चाहते हैं।",
                  "सहयोग सेतु (sahyogsetu.in) पर 4,600+ सरकारी योजनाएँ आसान पात्रता जाँच के साथ हैं, और योजनाओं, SHG, व्यवसाय और साइबर सुरक्षा पर व्यावहारिक क्विज़ हैं। प्रतिभागी अपने फ़ोन से बिना लॉगिन जुड़ सकते हैं, या एक लैपटॉप/प्रोजेक्टर पर समूह में खेल सकते हैं।"],
        "with_title": "आपकी टीम को क्या मिलेगा",
        "with": [("मुफ़्त, बिना लॉगिन", "प्रतिभागी अपने फ़ोन से या कमरे में समूह के रूप में जुड़ें।"),
                 ("ग्रुप क्विज़ शो", "पूरे कमरे के लिए एक लैपटॉप या प्रोजेक्टर, अंक और मदद के साथ।"),
                 ("प्रमाण पत्र", "हर प्रतिभागी या हर समूह के अपने नाम से।"),
                 ("अगले सत्र की शीट", "विषय के अनुसार परिणाम, ताकि पता चले क्या दोबारा सिखाना है।")],
        "cred": "",
        "ask": "हम आपकी फ़ील्ड टीम के लिए ऑनलाइन या आमने-सामने एक छोटा डेमो कर सकते हैं। क्या यह आपके काम आएगा?",
        "btn": "डेमो के लिए जवाब दें", "poster": "linkedin-ngo.png", "poster_link": SITE + "quizzes/?lang=hi"},
    },
    "founders": {"en": {
        "subject": "Grassroots entrepreneurs need a start: Udyam Yatra on Sahyog Setu",
        "pre": "8 free steps from a business idea to project report, licences and loans, for SHG and rural entrepreneurs.",
        "hello": "Dear {name},",
        "intro": ["I am reaching out from Uplift Live Foundation. We work with SHG women, youth and small producers who want to start or grow a small business, and we know how much a good mentor or incubator can change their path.",
                  "On our free portal Sahyog Setu we have built Udyam Yatra: eight simple steps from choosing a business to a bank-format project report, licences, loans, branding and selling, in English and Hindi."],
        "with_title": "Where {organisation} could help",
        "with": [("Mentoring", "Short sessions or office hours for the entrepreneurs we train."),
                 ("Incubation", "A path into your programme for the most promising rural and SHG enterprises."),
                 ("Market links", "Buyers, platforms and partners for local products."),
                 ("Co-created content", "Business guides and quizzes on topics your team knows best.")],
        "cred": "",
        "ask": "Would you be open to a short call to explore working together?",
        "btn": "Reply to start a conversation", "poster": "linkedin-founders.png", "poster_link": SITE + "entrepreneurship-viewer/start/"},
    },
}
COMMON = {
    "en": {"nums": "Sahyog Setu so far", "sectors": "Uplift Live Foundation works in four areas", "see": "Visit Sahyog Setu",
           "regards": "Warm regards,", "follow": "Follow Uplift Live Foundation", "disc": "Sahyog Setu is a free information portal and is not a government website. Scheme details come from official sources; please check the official website before applying.",
           "why": "You are receiving this email because we believe our work fits yours. Reply \"no\" and we will not write again.",
           "labels": ["schemes listed", "quizzes completed", "certificates earned", "districts reached"]},
    "hi": {"nums": "अब तक सहयोग सेतु", "sectors": "उपलिफ्ट लाइव फ़ाउंडेशन चार क्षेत्रों में काम करता है", "see": "सहयोग सेतु देखें",
           "regards": "सादर,", "follow": "सोशल मीडिया पर उपलिफ्ट लाइव फ़ाउंडेशन", "disc": "सहयोग सेतु एक मुफ़्त सूचना पोर्टल है, सरकारी वेबसाइट नहीं। योजनाओं की जानकारी आधिकारिक स्रोतों से है; आवेदन से पहले आधिकारिक वेबसाइट पर जाँच लें।",
           "why": "यह ईमेल आपको इसलिए भेजा गया क्योंकि हमें लगता है कि हमारा काम आपके काम से मेल खाता है। \"नहीं\" लिखकर जवाब दें, हम दोबारा नहीं लिखेंगे।",
           "labels": ["योजनाएँ", "क्विज़ पूरे हुए", "प्रमाण पत्र", "ज़िलों तक पहुँच"]},
}


def numbers():
    try:
        from quizzes.models import QuizAttempt
        from schemes.models import Schemes
        qa = QuizAttempt.objects.filter(completed_at__isnull=False)
        places = {p.strip() for p in qa.exclude(place="").values_list("place", flat=True)}
        return [f"{Schemes.objects.filter(status=1).count():,}", f"{qa.count():,}", f"{qa.filter(passed=True).count():,}", f"{len(places)}"]
    except Exception:
        return ["4,600+", "-", "-", "-"]


def render_email(kind, lang="en", name="", organisation="your organisation", sender="", role="", img_base=IMG):
    t = T[kind].get(lang) or T[kind]["en"]
    lang = lang if lang in T[kind] else "en"
    c = COMMON[lang]
    e = lambda s: _h.escape(s.format(name=name or ("Sir/Madam" if lang == "en" else "महोदय/महोदया"), organisation=organisation))
    F = "font-family:'Noto Sans','Noto Sans Devanagari',Arial,sans-serif"
    nums = numbers()
    tiles = "".join(
        f'<td width="25%" style="padding:6px"><table role="presentation" width="100%" style="background:{bg};border-radius:12px"><tr><td style="padding:14px 10px;text-align:center;{F}">'
        f'<div style="font-size:26px;font-weight:700;color:#14301F">{_h.escape(n)}</div><div style="font-size:13px;color:#33422F">{_h.escape(l)}</div></td></tr></table></td>'
        for n, l, bg in zip(nums, c["labels"], ["#E0EAFD", "#D2F4F4", "#FDF0DD", "#CAE4F7"]))
    items = "".join(
        f'<tr><td style="padding:8px 0;{F}"><table role="presentation" width="100%"><tr><td width="38" valign="top" style="padding-top:2px">'
        f'<div style="width:26px;height:26px;border-radius:13px;background:#FFD700;color:#14301F;font-weight:700;text-align:center;line-height:26px;font-size:15px">&#10003;</div></td>'
        f'<td style="{F};font-size:15px;line-height:1.5;color:#1C2B21"><b>{e(a)}</b><br><span style="color:#4B5A51">{e(b)}</span></td></tr></table></td></tr>'
        for a, b in t["with"])
    sectors = "".join(f'<li style="margin:0 0 4px">{_h.escape(s)}</li>' for s in SECTORS[lang])
    social = "".join(f'<a href="{u}" style="display:inline-block;margin:0 6px 0 0"><img src="{img_base}brand/{n}.png" width="36" height="36" alt="{n}" style="display:block;border:0"></a>' for n, u in SOCIAL)
    sign = (f'<p style="margin:18px 0 0">{c["regards"]}<br><b>{_h.escape(sender)}</b>' + (f'<br>{_h.escape(role)}' if role else "") +
            '<br>Uplift Live Foundation</p>') if sender else f'<p style="margin:18px 0 0">{c["regards"]}<br><b>Uplift Live Foundation</b></p>'
    html = f'''<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>{_h.escape(t["subject"])}</title></head>
<body style="margin:0;padding:0;background:#F4F7F4">
<div style="display:none;max-height:0;overflow:hidden">{_h.escape(t["pre"])}</div>
<table role="presentation" width="100%" style="background:#F4F7F4"><tr><td align="center" style="padding:24px 12px">
<table role="presentation" width="640" style="max-width:640px;width:100%;background:#ffffff;border-radius:16px;overflow:hidden">
<tr><td style="padding:18px 26px;border-bottom:6px solid #FFD700"><table role="presentation" width="100%"><tr>
<td><a href="{ULF_SITE}"><img src="{img_base}brand/ulf-logo.png" height="70" alt="Uplift Live Foundation" style="display:block;border:0"></a></td>
<td align="right" style="{F}"><a href="{SITE}" style="text-decoration:none"><table role="presentation"><tr><td><img src="{img_base}brand/sahyog-logo.png" height="40" alt="Sahyog Setu" style="display:block;border:0"></td>
<td style="padding-left:8px;{F}"><div style="font-size:15px;font-weight:700;color:#33422F;letter-spacing:.5px">SAHYOG SETU</div><div style="font-size:11px;color:#4B5A51">An initiative of Uplift Live Foundation</div></td></tr></table></a></td></tr></table></td></tr>
<tr><td style="padding:28px 30px 6px;{F};font-size:16px;line-height:1.6;color:#1C2B21">
<p style="margin:0 0 14px">{e(t["hello"])}</p>{"".join(f'<p style="margin:0 0 14px">{e(p)}</p>' for p in t["intro"])}</td></tr>
<tr><td style="padding:6px 24px 4px;{F}"><div style="font-size:14px;font-weight:700;color:#33422F;padding:0 6px 6px">{c["nums"]}</div>
<table role="presentation" width="100%"><tr>{tiles}</tr></table></td></tr>
<tr><td style="padding:18px 30px 4px;{F}"><div style="font-size:19px;font-weight:700;color:#14301F;margin:0 0 4px">{e(t["with_title"])}</div>
<table role="presentation" width="100%">{items}</table></td></tr>
<tr><td style="padding:14px 30px 0"><a href="{t["poster_link"]}"><img src="{img_base}{t["poster"]}" width="580" alt="Sahyog Setu" style="display:block;width:100%;max-width:580px;height:auto;border:0;border-radius:12px"></a></td></tr>
<tr><td style="padding:18px 30px 0;{F};font-size:15px;line-height:1.6;color:#1C2B21">
<div style="font-weight:700;color:#14301F">{c["sectors"]}</div><ol style="margin:6px 0 0;padding-left:20px;color:#33422F">{sectors}</ol>
{f'<p style="margin:12px 0 0;color:#4B5A51;font-size:14px">{e(t["cred"])}</p>' if t["cred"] else ""}</td></tr>
<tr><td style="padding:20px 30px 0;{F};font-size:16px;line-height:1.6;color:#1C2B21"><p style="margin:0">{e(t["ask"])}</p></td></tr>
<tr><td style="padding:16px 30px 0"><table role="presentation"><tr>
<td style="background:#14301F;border-radius:26px"><a href="mailto:{CONTACT}?subject={_h.escape(t["subject"])}" style="display:inline-block;padding:13px 24px;{F};font-size:15px;font-weight:700;color:#FFD700;text-decoration:none">{e(t["btn"])}</a></td>
<td width="10"></td><td style="background:#FFD700;border-radius:26px"><a href="{t["poster_link"]}" style="display:inline-block;padding:13px 24px;{F};font-size:15px;font-weight:700;color:#14301F;text-decoration:none">{c["see"]}</a></td></tr></table></td></tr>
<tr><td style="padding:6px 30px 26px;{F};font-size:16px;line-height:1.6;color:#1C2B21">{sign}</td></tr>
<tr><td style="background:#14301F;padding:22px 30px;{F}"><table role="presentation" width="100%"><tr>
<td valign="middle"><div style="color:#E6EFE9;font-size:14px;margin:0 0 8px">{c["follow"]}</div>{social}</td>
<td align="right" valign="middle"><a href="{SITE}" style="display:inline-block;background:#FFD700;color:#14301F;font-weight:700;font-size:17px;text-decoration:none;padding:10px 20px;border-radius:24px">sahyogsetu.in</a></td></tr></table>
<div style="color:#b9c7bd;font-size:12px;line-height:1.5;margin-top:14px">Uplift Live Foundation &middot; <a href="mailto:{CONTACT}" style="color:#FFD700">{CONTACT}</a> &middot; <a href="{ULF_SITE}" style="color:#FFD700">upliftlivefoundation.org</a><br>{_h.escape(c["why"])}</div>
</td></tr></table></td></tr></table></body></html>'''
    text = "\n\n".join([e(t["hello"])] + [e(p) for p in t["intro"]] + [e(t["with_title"])] + [f"- {e(a)}: {e(b)}" for a, b in t["with"]] +
                       [c["sectors"]] + [f"{i + 1}. {s}" for i, s in enumerate(SECTORS[lang])] + ([e(t["cred"])] if t["cred"] else []) +
                       [e(t["ask"]), f"{c['see']}: {t['poster_link']}", c["regards"] + "\n" + (sender + "\n" if sender else "") + "Uplift Live Foundation\n" + CONTACT,
                        c["follow"] + ": " + " | ".join(u for _, u in SOCIAL)])
    return t["subject"], html, _h.unescape(text)

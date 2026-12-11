"""2026-12-11: SHG legal compliance guide (text) + the business eligibility check (rules).

Rules here only decide WHICH schemes to show and why; amounts and full conditions are read from each scheme's
own page (Schemes rows), so the bank / department rules stay the single source. Facts are kept to well-known,
stable rules; anything that varies by state says "ask your bank / block office"."""

LEGAL_URL = "/entrepreneurship/legal-registrations-viewer/?registration={}"
ENTITY_URL = "/entrepreneurship/organization-registrations-viewer/?registration={}"
SCHEME_URL = "/scheme-viewer/?scheme={}"

# ---------------------------------------------------------------- SHG legal compliance guide
# Each section: (id, {en: (title, [points]), hi: (...)}, [links (en, hi, url)])
SHG_SECTIONS = [
    ("what", {
        "en": ("What an SHG is and whether it must be registered", [
            "A Self Help Group (SHG) is an informal group, usually of 10 to 20 members from similar backgrounds, mostly women, who save together and lend to each other.",
            "Under the National Rural Livelihoods Mission (DAY-NRLM), smaller groups are allowed in difficult areas and for special groups such as persons with disabilities or the elderly.",
            "An SHG does not need registration under any Act to work. It joins the mission through the State Rural Livelihood Mission (SRLM) and the Village Organisation (VO) in your area, and gets an SHG code.",
            "One person should be a member of only one SHG under the mission.",
        ]),
        "hi": ("SHG क्या है और क्या इसका पंजीकरण ज़रूरी है", [
            "स्वयं सहायता समूह (SHG) एक अनौपचारिक समूह है, आमतौर पर एक जैसी पृष्ठभूमि के 10 से 20 सदस्य, ज़्यादातर महिलाएँ, जो मिलकर बचत करते हैं और एक-दूसरे को ऋण देते हैं।",
            "राष्ट्रीय ग्रामीण आजीविका मिशन (DAY-NRLM) में कठिन क्षेत्रों और दिव्यांग या बुज़ुर्ग जैसे विशेष समूहों के लिए छोटे समूह भी मान्य हैं।",
            "SHG को काम करने के लिए किसी क़ानून के तहत पंजीकरण की ज़रूरत नहीं है। यह आपके क्षेत्र के राज्य ग्रामीण आजीविका मिशन (SRLM) और ग्राम संगठन (VO) के ज़रिए मिशन से जुड़ता है और SHG कोड पाता है।",
            "मिशन में एक व्यक्ति सिर्फ़ एक SHG का सदस्य होना चाहिए।",
        ])}, [("SHG formation steps", "SHG बनाने के चरण", ENTITY_URL.format(1)), ("DAY-NRLM scheme", "DAY-NRLM योजना", SCHEME_URL.format(4370))]),
    ("rules", {
        "en": ("Group rules (bylaws) to write down in the first meeting", [
            "Name of the group, address, date of forming and the names of all members.",
            "Meeting day and time, the fixed saving amount per member and the fine for missing a meeting or saving.",
            "Interest rate on loans given to members, and how loans are approved and repaid.",
            "Leaders (president, secretary, treasurer), how they are chosen and when they change. Rotating leaders every one or two years is good practice.",
            "Who will operate the bank account (usually 2 or 3 leaders jointly) and how a member can leave or join.",
            "Write these rules in the minutes book and get every member's signature or thumb impression.",
        ]),
        "hi": ("पहली बैठक में लिखे जाने वाले समूह के नियम (उपनियम)", [
            "समूह का नाम, पता, बनने की तारीख और सभी सदस्यों के नाम।",
            "बैठक का दिन और समय, हर सदस्य की तय बचत राशि और बैठक या बचत छूटने पर जुर्माना।",
            "सदस्यों को दिए जाने वाले ऋण पर ब्याज दर, और ऋण कैसे मंज़ूर होगा और कैसे लौटेगा।",
            "पदाधिकारी (अध्यक्ष, सचिव, कोषाध्यक्ष), उन्हें कैसे चुना जाएगा और कब बदले जाएँगे। हर एक या दो साल में पदाधिकारी बदलना अच्छा तरीका है।",
            "बैंक खाता कौन चलाएगा (आमतौर पर 2 या 3 पदाधिकारी मिलकर) और कोई सदस्य कैसे जुड़ेगा या छोड़ेगा।",
            "ये नियम कार्यवाही रजिस्टर में लिखें और हर सदस्य के हस्ताक्षर या अंगूठा लगवाएँ।",
        ])}, []),
    ("panchasutra", {
        "en": ("The five must-follow rules (Panchasutra)", [
            "Regular meetings.", "Regular savings.", "Regular lending within the group.", "Timely repayment of loans.",
            "Up-to-date books of accounts.",
            "Banks check these five before giving a loan. An SHG that follows them for about six months can be graded for bank credit.",
        ]),
        "hi": ("पाँच ज़रूरी नियम (पंचसूत्र)", [
            "नियमित बैठक।", "नियमित बचत।", "समूह के अंदर नियमित लेन-देन (ऋण)।", "ऋण की समय पर वापसी।",
            "हिसाब-किताब की किताबें अद्यतन रखना।",
            "ऋण देने से पहले बैंक इन पाँचों को देखता है। लगभग छह महीने इनका पालन करने वाले SHG की बैंक ऋण के लिए ग्रेडिंग हो सकती है।",
        ])}, []),
    ("bank", {
        "en": ("Bank account and KYC", [
            "Open a savings account in the SHG's name with a resolution, signed by members, that names the leaders who will operate it.",
            "KYC (Aadhaar, photo and address proof) is taken of the leaders who operate the account; KYC of every member is not needed to open the SHG account.",
            "Put all group money in the bank. Avoid keeping cash with any one member.",
            "Update the account whenever leaders change, with a fresh resolution.",
        ]),
        "hi": ("बैंक खाता और KYC", [
            "SHG के नाम से बचत खाता खोलें, सदस्यों के हस्ताक्षर वाले प्रस्ताव के साथ जिसमें खाता चलाने वाले पदाधिकारियों के नाम हों।",
            "KYC (आधार, फ़ोटो और पते का प्रमाण) खाता चलाने वाले पदाधिकारियों की होती है; SHG खाता खोलने के लिए हर सदस्य की KYC ज़रूरी नहीं।",
            "समूह का सारा पैसा बैंक में रखें। किसी एक सदस्य के पास नकद न रखें।",
            "पदाधिकारी बदलने पर नए प्रस्ताव के साथ खाता अपडेट कराएँ।",
        ])}, []),
    ("books", {
        "en": ("Books and registers to keep", [
            "Minutes and attendance register (decisions of every meeting).",
            "Savings register and a passbook for each member.",
            "Loan register: who took how much, interest and repayments.",
            "Cash book and bank passbook, with receipts and bills in a file.",
            "Get the books checked by the VO or cluster bookkeeper every month, and read the balance aloud in meetings so every member knows.",
        ]),
        "hi": ("रखे जाने वाले रजिस्टर और किताबें", [
            "कार्यवाही और उपस्थिति रजिस्टर (हर बैठक के फ़ैसले)।",
            "बचत रजिस्टर और हर सदस्य की पासबुक।",
            "ऋण रजिस्टर: किसने कितना लिया, ब्याज और वापसी।",
            "कैश बुक और बैंक पासबुक, रसीदें और बिल एक फ़ाइल में।",
            "हर महीने VO या क्लस्टर बुककीपर से किताबें जँचवाएँ, और बैठक में बैलेंस पढ़कर सुनाएँ ताकि हर सदस्य जाने।",
        ])}, [("Bookkeeping quiz", "हिसाब-किताब क्विज़", "/quiz/bookkeeping/")]),
    ("credit", {
        "en": ("Getting funds and bank loans", [
            "Under DAY-NRLM, eligible SHGs can get a Revolving Fund and a Community Investment Fund through their VO or cluster federation.",
            "After grading, the bank can give a loan to the group (SHG-bank linkage). Repay on time to get a bigger loan the next time.",
            "Eligible women SHGs may get interest subvention on bank loans; ask your bank branch or block mission staff.",
            "Members can start their own enterprise with group loans or individual schemes such as Mudra. Use the eligibility check on this site.",
        ]),
        "hi": ("फ़ंड और बैंक ऋण पाना", [
            "DAY-NRLM में पात्र SHG को उनके VO या क्लस्टर संघ के ज़रिए रिवॉल्विंग फ़ंड और सामुदायिक निवेश निधि मिल सकती है।",
            "ग्रेडिंग के बाद बैंक समूह को ऋण दे सकता है (SHG-बैंक लिंकेज)। समय पर लौटाएँ ताकि अगली बार बड़ा ऋण मिले।",
            "पात्र महिला SHG को बैंक ऋण पर ब्याज छूट मिल सकती है; अपनी बैंक शाखा या ब्लॉक मिशन स्टाफ़ से पूछें।",
            "सदस्य समूह ऋण या मुद्रा जैसी व्यक्तिगत योजनाओं से अपना उद्यम शुरू कर सकते हैं। इस साइट पर पात्रता जाँच इस्तेमाल करें।",
        ])}, [("Check business eligibility", "व्यवसाय पात्रता जाँचें", "/entrepreneurship-viewer/check-eligibility/"), ("Mudra loan", "मुद्रा ऋण", SCHEME_URL.format(20))]),
    ("business", {
        "en": ("When the SHG starts selling a product", [
            "Udyam registration (free) for the enterprise. Units without PAN or GST can register on the Udyam Assist Platform with help from a bank or designated agency.",
            "FSSAI: every food business needs FSSAI basic registration (yearly turnover up to ₹12 lakh) or a licence (above that). Print the number on every packet.",
            "GST: needed when yearly sales cross the GST limit (₹40 lakh for goods and ₹20 lakh for services in most states, lower in a few states), or when selling goods to another state. Online marketplaces have their own rules; check gst.gov.in.",
            "Shop and Establishment registration if you run a shop or workplace, as per your state's law.",
            "Trademark registration (optional) to protect your brand name and logo.",
            "Some products need their own licence or standard, for example cosmetics (state drug controller), sanitary napkins (BIS IS 5405) and compost or vermicompost sold as manure (Fertiliser Control Order).",
        ]),
        "hi": ("जब SHG कोई उत्पाद बेचना शुरू करे", [
            "उद्यम के लिए उद्यम पंजीकरण (मुफ़्त)। बिना PAN या GST वाली यूनिट बैंक या नामित एजेंसी की मदद से उद्यम असिस्ट प्लेटफ़ॉर्म पर पंजीकरण कर सकती हैं।",
            "FSSAI: हर खाद्य व्यवसाय को FSSAI बेसिक पंजीकरण (सालाना बिक्री ₹12 लाख तक) या लाइसेंस (उससे ऊपर) चाहिए। हर पैकेट पर नंबर छापें।",
            "GST: तब ज़रूरी है जब सालाना बिक्री GST सीमा पार करे (ज़्यादातर राज्यों में सामान के लिए ₹40 लाख और सेवा के लिए ₹20 लाख, कुछ राज्यों में कम), या जब सामान दूसरे राज्य में बेचें। ऑनलाइन मार्केटप्लेस के अपने नियम हैं; gst.gov.in पर देखें।",
            "दुकान या कार्यस्थल चलाने पर राज्य के क़ानून के अनुसार दुकान और स्थापना पंजीकरण।",
            "अपने ब्रांड नाम और लोगो को बचाने के लिए ट्रेडमार्क पंजीकरण (वैकल्पिक)।",
            "कुछ उत्पादों के लिए अलग लाइसेंस या मानक ज़रूरी है, जैसे सौंदर्य प्रसाधन (राज्य ड्रग कंट्रोलर), सेनेटरी नैपकिन (BIS IS 5405) और खाद के रूप में बिकने वाला कम्पोस्ट या वर्मीकम्पोस्ट (उर्वरक नियंत्रण आदेश)।",
        ])}, [("Udyam registration", "उद्यम पंजीकरण", LEGAL_URL.format(5)), ("FSSAI registration", "FSSAI पंजीकरण", LEGAL_URL.format(6)),
              ("GST registration", "GST पंजीकरण", LEGAL_URL.format(2)), ("Shop registration", "दुकान पंजीकरण", LEGAL_URL.format(7)),
              ("Trademark", "ट्रेडमार्क", LEGAL_URL.format(9))]),
    ("money", {
        "en": ("Money, bills and tax", [
            "Give a bill for every sale and keep bills for every purchase. Take payments in the bank or by UPI to the group account where possible.",
            "Get a PAN for the group when the bank or a buyer asks for it, or when the group earns business income.",
            "If the group's business income grows, income tax rules may apply. Ask your bank, block office or a chartered accountant once a year.",
            "Share profit among members only as decided in a meeting and written in the minutes.",
        ]),
        "hi": ("पैसा, बिल और टैक्स", [
            "हर बिक्री पर बिल दें और हर खरीद का बिल रखें। जहाँ हो सके भुगतान बैंक या UPI से समूह के खाते में लें।",
            "जब बैंक या ख़रीदार माँगे, या समूह को व्यवसाय से आय हो, तब समूह का PAN बनवाएँ।",
            "समूह की व्यावसायिक आय बढ़ने पर आयकर नियम लागू हो सकते हैं। साल में एक बार अपने बैंक, ब्लॉक कार्यालय या चार्टर्ड अकाउंटेंट से पूछें।",
            "मुनाफ़ा सदस्यों में सिर्फ़ बैठक में तय और कार्यवाही में लिखे अनुसार बाँटें।",
        ])}, [("PAN", "PAN", LEGAL_URL.format(3))]),
    ("workers", {
        "en": ("If you hire workers", [
            "Pay at least the minimum wage fixed by your state, and keep an attendance and wage register.",
            "Provident Fund (EPF) applies when an establishment has 20 or more employees; ESI usually applies at 10 or more employees.",
            "Provide a safe workplace, drinking water and first aid. Do not employ children.",
        ]),
        "hi": ("अगर आप मज़दूर/कर्मचारी रखें", [
            "राज्य की तय न्यूनतम मज़दूरी से कम न दें, और उपस्थिति व मज़दूरी रजिस्टर रखें।",
            "भविष्य निधि (EPF) 20 या ज़्यादा कर्मचारियों पर लागू होती है; ESI आमतौर पर 10 या ज़्यादा कर्मचारियों पर लागू होता है।",
            "सुरक्षित कार्यस्थल, पीने का पानी और प्राथमिक चिकित्सा दें। बच्चों से काम न कराएँ।",
        ])}, []),
    ("grow", {
        "en": ("Growing bigger: the right legal form", [
            "Many SHGs join a Village Organisation and a Cluster Level Federation, which help with bulk buying and selling.",
            "For a larger joint business, members can form a Farmer Producer Organisation (as a producer company) or a cooperative society.",
            "A partnership firm or LLP suits a few members running a business together.",
        ]),
        "hi": ("बड़ा होना: सही क़ानूनी रूप", [
            "कई SHG ग्राम संगठन और क्लस्टर स्तरीय संघ से जुड़ते हैं, जो थोक खरीद और बिक्री में मदद करते हैं।",
            "बड़े साझा व्यवसाय के लिए सदस्य किसान उत्पादक संगठन (उत्पादक कंपनी के रूप में) या सहकारी समिति बना सकते हैं।",
            "कुछ सदस्य मिलकर व्यवसाय चलाएँ तो साझेदारी फ़र्म या LLP ठीक है।",
        ])}, [("FPO formation", "FPO गठन", ENTITY_URL.format(9)), ("Cooperative society", "सहकारी समिति", ENTITY_URL.format(6)),
              ("Partnership firm", "साझेदारी फ़र्म", ENTITY_URL.format(7)), ("LLP", "LLP", ENTITY_URL.format(8))]),
    ("insurance", {
        "en": ("Insurance and pension for members", [
            "Pradhan Mantri Jeevan Jyoti Bima Yojana: low-cost life insurance through the bank account.",
            "Pradhan Mantri Suraksha Bima Yojana: very low-cost accident insurance through the bank account.",
            "Atal Pension Yojana: a monthly pension in old age for small regular savings.",
            "Ask the bank to enrol every member; it takes one form and auto-debit.",
        ]),
        "hi": ("सदस्यों के लिए बीमा और पेंशन", [
            "प्रधानमंत्री जीवन ज्योति बीमा योजना: बैंक खाते से कम लागत का जीवन बीमा।",
            "प्रधानमंत्री सुरक्षा बीमा योजना: बैंक खाते से बहुत कम लागत का दुर्घटना बीमा।",
            "अटल पेंशन योजना: छोटी नियमित बचत पर बुढ़ापे में मासिक पेंशन।",
            "बैंक से हर सदस्य का नामांकन कराएँ; इसमें एक फ़ॉर्म और ऑटो-डेबिट लगता है।",
        ])}, [("PMJJBY", "PMJJBY", SCHEME_URL.format(2)), ("PMSBY", "PMSBY", SCHEME_URL.format(8)), ("Atal Pension", "अटल पेंशन", SCHEME_URL.format(9))]),
    ("yearly", {
        "en": ("Yearly checklist", [
            "Books closed and checked; savings and loan balances read out to members.",
            "Leaders changed or re-elected as per rules; bank account updated.",
            "FSSAI, Udyam and other registrations renewed or updated if anything changed.",
            "Insurance renewed for all members; new members enrolled.",
        ]),
        "hi": ("साल भर की जाँच-सूची", [
            "किताबें बंद और जँची हुई; बचत और ऋण का बैलेंस सदस्यों को सुनाया गया।",
            "नियम के अनुसार पदाधिकारी बदले या दोबारा चुने गए; बैंक खाता अपडेट।",
            "कुछ बदला हो तो FSSAI, उद्यम और दूसरे पंजीकरण नवीनीकृत या अपडेट।",
            "सभी सदस्यों का बीमा नवीनीकृत; नए सदस्यों का नामांकन।",
        ])}, []),
]

# ---------------------------------------------------------------- eligibility check
# Questions (name, choices). Kept to what changes the answer.
NONFARM = {"manufacturing", "service", "trading", "food", "artisan", "vendor", "weaver"}


def match_schemes(a):
    """a = dict of answers. Returns list of (scheme_id, level, reason_en, reason_hi); level 'good' or 'maybe'."""
    who, sex, cat, stage, work = a.get("who"), a.get("sex"), a.get("cat"), a.get("stage"), a.get("work")
    amt = a.get("amount") or 0          # rupees, upper bound of the chosen band
    age = a.get("age") or 0
    edu8 = a.get("edu8") == "yes"
    prior = a.get("prior") == "yes"     # govt loan or subsidy for business in the last 5 years
    out = []

    def add(i, lvl, en, hi):
        out.append((i, lvl, en, hi))

    adult = age >= 18
    if who == "shg":
        add(4370, "good", "For SHGs: revolving fund, community investment fund and bank linkage through the mission.",
            "SHG के लिए: मिशन के ज़रिए रिवॉल्विंग फ़ंड, सामुदायिक निवेश निधि और बैंक लिंकेज।")
    if who == "startup":
        add(4487, "maybe", "For DPIIT-recognised startups up to 2 years old that use technology.",
            "2 साल तक पुराने, तकनीक इस्तेमाल करने वाले DPIIT-मान्य स्टार्टअप के लिए।")
        add(4676, "maybe", "Credit guarantee on loans to DPIIT-recognised startups.",
            "DPIIT-मान्य स्टार्टअप के ऋण पर क्रेडिट गारंटी।")
    if adult and (work in NONFARM or work == "farmallied") and amt <= 2000000:
        add(20, "good", "Loans for small non-farm and allied businesses through banks, MFIs and NBFCs (Shishu, Kishore, Tarun).",
            "बैंक, MFI और NBFC से छोटे गैर-कृषि और संबद्ध व्यवसायों के लिए ऋण (शिशु, किशोर, तरुण)।")
    if adult and stage == "new" and work in {"manufacturing", "service", "food", "artisan", "weaver"} and not prior:
        need8 = (work in {"manufacturing", "food", "artisan", "weaver"} and amt > 1000000) or (work == "service" and amt > 500000)
        if need8 and not edu8:
            add(4669, "maybe", "Subsidy-linked loan for new units; for projects of this size you need at least Class 8 pass.",
                "नई यूनिट के लिए सब्सिडी वाला ऋण; इस आकार के प्रोजेक्ट के लिए कम से कम 8वीं पास होना ज़रूरी है।")
        else:
            add(4669, "good", "Subsidy-linked bank loan to set up a new manufacturing or service unit.",
                "नई निर्माण या सेवा यूनिट लगाने के लिए सब्सिडी वाला बैंक ऋण।")
    if adult and stage == "new" and (sex == "f" or cat == "scst") and amt >= 1000000:
        add(128, "good", "Bank loans from ₹10 lakh to ₹1 crore for a new enterprise by a woman or an SC/ST entrepreneur.",
            "महिला या SC/ST उद्यमी के नए उद्यम के लिए ₹10 लाख से ₹1 करोड़ तक बैंक ऋण।")
    elif adult and stage == "new" and (sex == "f" or cat == "scst"):
        add(128, "maybe", "For a new enterprise by a woman or SC/ST entrepreneur, if your project is ₹10 lakh or more.",
            "महिला या SC/ST उद्यमी के नए उद्यम के लिए, अगर प्रोजेक्ट ₹10 लाख या ज़्यादा है।")
    if adult and work in {"artisan", "weaver"} and not prior and who in {"individual", None, ""}:
        add(3581, "good", "For artisans in the 18 traditional trades: training, toolkit and low-interest loans.",
            "18 पारंपरिक व्यवसायों के कारीगरों के लिए: प्रशिक्षण, टूलकिट और कम ब्याज का ऋण।")
    if work == "weaver":
        add(4265, "good", "Concessional credit for handloom weavers and their groups.",
            "हथकरघा बुनकरों और उनके समूहों के लिए रियायती ऋण।")
    if work == "vendor":
        add(18, "good", "Working capital loans for street vendors with a vending certificate or recommendation letter from the urban local body.",
            "नगर निकाय के वेंडिंग सर्टिफ़िकेट या सिफ़ारिश पत्र वाले रेहड़ी-पटरी विक्रेताओं के लिए कार्यशील पूंजी ऋण।")
    if work == "food" and adult:
        add(62, "good" if (stage == "running" or who in {"shg", "group"}) else "maybe",
            "Credit-linked grant for micro food processing units, SHGs and FPOs (mainly existing units; Class 8 pass needed for individuals).",
            "सूक्ष्म खाद्य प्रसंस्करण यूनिट, SHG और FPO के लिए ऋण से जुड़ा अनुदान (मुख्यतः चल रही यूनिट; व्यक्ति के लिए 8वीं पास ज़रूरी)।")
    if work == "farmallied":
        add(892, "good", "Kisan Credit Card also covers animal husbandry and fisheries working capital.",
            "किसान क्रेडिट कार्ड पशुपालन और मत्स्य पालन की कार्यशील पूंजी भी देता है।")
        add(59, "maybe", "For poultry, goat, sheep, pig and fodder units by trained entrepreneurs or groups.",
            "प्रशिक्षित उद्यमियों या समूहों की मुर्गी, बकरी, भेड़, सुअर और चारा यूनिट के लिए।")
        add(57, "maybe", "Loans for farm-gate storage and processing infrastructure for farmers, FPOs, SHGs and agri-entrepreneurs.",
            "किसानों, FPO, SHG और कृषि उद्यमियों के लिए खेत पर भंडारण और प्रसंस्करण ढाँचे के ऋण।")
    if work == "coir":
        add(1557, "good", "Credit-linked subsidy for coir units.", "कॉयर यूनिट के लिए ऋण से जुड़ी सब्सिडी।")
    seen, uniq = set(), []
    for r in out:
        if r[0] not in seen:
            seen.add(r[0]); uniq.append(r)
    return uniq


def needed_registrations(a):
    """Which registrations to look at, from the same answers. Returns [(legal_reg_id, reason_en, reason_hi)]."""
    work, amt = a.get("work"), a.get("amount") or 0
    regs = [(5, "Free registration for every micro and small enterprise; many schemes ask for it.",
             "हर सूक्ष्म और लघु उद्यम के लिए मुफ़्त पंजीकरण; कई योजनाएँ इसे माँगती हैं।"),
            (3, "PAN is needed for bank loans and for the business.", "बैंक ऋण और व्यवसाय के लिए PAN चाहिए।")]
    if work in {"food", "vendor"} or a.get("food") == "yes":
        regs.append((6, "Every food business needs FSSAI registration or licence.", "हर खाद्य व्यवसाय को FSSAI पंजीकरण या लाइसेंस चाहिए।"))
    if work in {"trading", "service", "vendor"}:
        regs.append((7, "If you run a shop or workplace, register as per your state's Shop and Establishment law.",
                     "दुकान या कार्यस्थल चलाने पर राज्य के दुकान और स्थापना क़ानून के अनुसार पंजीकरण।"))
    if amt > 2000000 or a.get("online") == "yes":
        regs.append((2, "GST is needed above the turnover limit, for sales to other states, and often for online selling.",
                     "टर्नओवर सीमा से ऊपर, दूसरे राज्य में बिक्री और अक्सर ऑनलाइन बिक्री के लिए GST चाहिए।"))
    regs.append((9, "Optional: protect your brand name and logo.", "वैकल्पिक: अपने ब्रांड नाम और लोगो को सुरक्षित करें।"))
    return regs

"""2026-12-11 (user: "step by step ho jaise pehle tha: business plan - entity registration - legal compliance -
branding, packaging, bookkeeping - marketing"). Three step pages that did not exist yet; same section format as
SHG_SECTIONS (rendered by udyam/shg.html)."""
from .tools import BILLING, SAKHI

LEGAL = "/entrepreneurship/legal-registrations-viewer/?registration={}"
ORG = "/entrepreneurship/organization-registrations-viewer/?registration={}"
Q = "/quiz/{}/"

ENTITY = [
    ("choose", {
        "en": ("First choose the right legal form", [
            "The legal form decides who owns the business, who is responsible for its debts, how profit is shared and which papers you must file every year.",
            "Start simple. Most first businesses start as a sole proprietorship or inside a self-help group, and change the form later as they grow.",
            "Ask yourself: Am I alone or with partners? Do I need a big loan or investors? Are we a group of farmers or producers?"]),
        "hi": ("पहले सही क़ानूनी रूप चुनें", [
            "क़ानूनी रूप तय करता है कि व्यवसाय का मालिक कौन है, कर्ज़ की ज़िम्मेदारी किसकी है, मुनाफ़ा कैसे बँटेगा और हर साल कौन से काग़ज़ भरने होंगे।",
            "सरल से शुरू करें। ज़्यादातर पहले व्यवसाय एकल स्वामित्व या स्वयं सहायता समूह के अंदर शुरू होते हैं, और बढ़ने पर रूप बदलते हैं।",
            "ख़ुद से पूछें: मैं अकेला हूँ या साझेदार हैं? बड़ा ऋण या निवेशक चाहिए? क्या हम किसानों या उत्पादकों का समूह हैं?"])}, []),
    ("sole", {
        "en": ("Sole proprietorship (one owner)", [
            "Simplest and cheapest. There is no separate registration of the business itself; your PAN and bank account are the business's.",
            "Get Udyam registration, and the shop licence, FSSAI or GST that your work needs (see step 4).",
            "You alone take the profit and you alone are responsible for all debts."]),
        "hi": ("एकल स्वामित्व (एक मालिक)", [
            "सबसे आसान और सस्ता। व्यवसाय का अलग पंजीकरण नहीं होता; आपका PAN और बैंक खाता ही व्यवसाय का है।",
            "उद्यम पंजीकरण लें, और काम के हिसाब से दुकान लाइसेंस, FSSAI या GST (चरण 4 देखें)।",
            "मुनाफ़ा आपका, और सारे कर्ज़ की ज़िम्मेदारी भी अकेले आपकी।"])},
        [("Udyam registration", "उद्यम पंजीकरण", LEGAL.format(5))]),
    ("shg", {
        "en": ("Self-help group (SHG)", [
            "Usually 10 to 20 members, mostly women, who save together, lend to each other and can take bank loans as a group.",
            "An SHG is never registered under any Act. It is formed with the help of the rural or urban livelihoods mission and gets an SHG code.",
            "It needs written rules, regular meetings, books and a bank account in the group's name.",
            "Good for starting small group businesses; for bigger trade, SHGs come together in village organisations, federations or a producer company."]),
        "hi": ("स्वयं सहायता समूह (SHG)", [
            "आमतौर पर 10 से 20 सदस्य, ज़्यादातर महिलाएँ, जो साथ बचत करते हैं, आपस में उधार देते हैं और समूह के रूप में बैंक ऋण ले सकते हैं।",
            "SHG का किसी भी क़ानून के तहत पंजीकरण नहीं होता। यह ग्रामीण या शहरी आजीविका मिशन की मदद से बनता है और इसे SHG कोड मिलता है।",
            "लिखित नियम, नियमित बैठक, किताबें और समूह के नाम बैंक खाता ज़रूरी।",
            "छोटे समूह व्यवसाय शुरू करने के लिए अच्छा; बड़े व्यापार के लिए SHG ग्राम संगठन, संघ या उत्पादक कंपनी में जुड़ते हैं।"])},
        [("SHG formation", "SHG गठन", ORG.format(1)), ("SHG legal guide", "SHG क़ानूनी गाइड", "/entrepreneurship-viewer/shg-legal-guide/")]),
    ("partner", {
        "en": ("Partnership firm (2 or more owners)", [
            "Partners sign a partnership deed: capital, profit share, roles and what happens if someone leaves.",
            "Registering the firm with the Registrar of Firms is strongly advised; an unregistered firm cannot easily go to court over disputes.",
            "Every partner is personally responsible for the firm's debts."]),
        "hi": ("साझेदारी फ़र्म (2 या अधिक मालिक)", [
            "साझेदार साझेदारी विलेख (डीड) पर हस्ताक्षर करते हैं: पूँजी, मुनाफ़े का हिस्सा, काम और कोई छोड़े तो क्या होगा।",
            "फ़र्म को फ़र्म रजिस्ट्रार के पास पंजीकृत कराना बहुत ज़रूरी है; अपंजीकृत फ़र्म विवाद में आसानी से अदालत नहीं जा सकती।",
            "फ़र्म के कर्ज़ के लिए हर साझेदार ख़ुद ज़िम्मेदार है।"])},
        [("Partnership firm registration", "साझेदारी फ़र्म पंजीकरण", ORG.format(7))]),
    ("llp", {
        "en": ("LLP and company (for growing businesses)", [
            "LLP (Limited Liability Partnership): at least 2 partners, registered with the Ministry of Corporate Affairs; partners' personal property is protected, but yearly returns must be filed.",
            "Private limited company or One Person Company: best when you need investors or large bank loans; more rules, an auditor and yearly filings.",
            "Recognised startups can get tax and other benefits after DPIIT startup registration."]),
        "hi": ("LLP और कंपनी (बढ़ते व्यवसाय के लिए)", [
            "LLP (सीमित दायित्व साझेदारी): कम से कम 2 साझेदार, कॉर्पोरेट कार्य मंत्रालय में पंजीकृत; साझेदारों की निजी संपत्ति सुरक्षित, पर हर साल रिटर्न भरना ज़रूरी।",
            "प्राइवेट लिमिटेड कंपनी या वन पर्सन कंपनी: निवेशक या बड़ा बैंक ऋण चाहिए तो सबसे अच्छी; ज़्यादा नियम, ऑडिटर और सालाना फ़ाइलिंग।",
            "मान्यता प्राप्त स्टार्टअप DPIIT स्टार्टअप पंजीकरण के बाद टैक्स और दूसरे लाभ ले सकते हैं।"])},
        [("LLP registration", "LLP पंजीकरण", ORG.format(8)), ("Private limited company", "प्राइवेट लिमिटेड कंपनी", ORG.format(4)), ("Startup registration", "स्टार्टअप पंजीकरण", ORG.format(5))]),
    ("coop", {
        "en": ("Cooperative society and FPO (producers together)", [
            "A cooperative society is owned by its members, one member one vote, registered under the state cooperative law (or the multi-state law if members are in many states).",
            "A Farmer Producer Organisation (FPO), usually a producer company, lets farmers buy inputs and sell produce together and get better prices.",
            "Government schemes support new FPOs with handholding, equity grant and credit guarantee."]),
        "hi": ("सहकारी समिति और FPO (उत्पादक साथ में)", [
            "सहकारी समिति के मालिक उसके सदस्य होते हैं, एक सदस्य एक वोट; राज्य के सहकारी क़ानून (या कई राज्यों के सदस्य हों तो बहु-राज्य क़ानून) के तहत पंजीकृत।",
            "किसान उत्पादक संगठन (FPO), आमतौर पर उत्पादक कंपनी, से किसान मिलकर सामान ख़रीदते और उपज बेचते हैं और बेहतर दाम पाते हैं।",
            "सरकारी योजनाएँ नए FPO को मार्गदर्शन, इक्विटी अनुदान और ऋण गारंटी से मदद करती हैं।"])},
        [("FPO formation", "FPO गठन", ORG.format(9)), ("Multi-state cooperative", "बहु-राज्य सहकारी समिति", ORG.format(6))]),
    ("npo", {
        "en": ("Non-profit organisation", [
            "Trusts, societies and Section 8 companies work for social good and cannot share profit with members. Choose this only if the aim is service, not earning."]),
        "hi": ("गैर-लाभकारी संस्था", [
            "ट्रस्ट, सोसाइटी और सेक्शन 8 कंपनी सामाजिक भलाई के लिए काम करते हैं और सदस्यों में मुनाफ़ा नहीं बाँट सकते। यह तभी चुनें जब उद्देश्य कमाई नहीं, सेवा हो।"])},
        [("NPO formation", "NPO गठन", ORG.format(2))]),
]

COMPLIANCE = [
    ("basic", {
        "en": ("Registrations almost every business needs", [
            "PAN in the name of the business owner or entity, and a separate bank account for the business.",
            "Udyam registration: free, online, Aadhaar-based; makes you an MSME and opens up loans, schemes and the government buying preference.",
            "Shop and Establishment registration from your local body or labour department if you run a shop, office or workshop."]),
        "hi": ("लगभग हर व्यवसाय के लिए ज़रूरी पंजीकरण", [
            "व्यवसाय के मालिक या संस्था के नाम पर PAN, और व्यवसाय का अलग बैंक खाता।",
            "उद्यम पंजीकरण: मुफ़्त, ऑनलाइन, आधार से; आप MSME बनते हैं और ऋण, योजनाएँ और सरकारी ख़रीद में प्राथमिकता मिलती है।",
            "दुकान, दफ़्तर या वर्कशॉप चलाते हैं तो स्थानीय निकाय या श्रम विभाग से दुकान एवं स्थापना पंजीकरण।"])},
        [("PAN", "PAN", LEGAL.format(3)), ("Udyam registration", "उद्यम पंजीकरण", LEGAL.format(5)), ("Shop registration", "दुकान पंजीकरण", LEGAL.format(7))]),
    ("product", {
        "en": ("Licences that depend on what you make", [
            "Food of any kind (making, packing, selling, tiffin, catering): FSSAI registration for small businesses, or a licence when turnover is higher.",
            "Cosmetics, soaps and herbal products may need a drug and cosmetics licence; check before you sell.",
            "Export: Importer-Exporter Code (IEC). Brand name: trademark registration protects it."]),
        "hi": ("जो बनाते हैं उसके हिसाब से लाइसेंस", [
            "कोई भी खाना (बनाना, पैक करना, बेचना, टिफ़िन, कैटरिंग): छोटे व्यवसाय के लिए FSSAI पंजीकरण, ज़्यादा कारोबार पर लाइसेंस।",
            "कॉस्मेटिक, साबुन और हर्बल उत्पादों के लिए औषधि और प्रसाधन लाइसेंस लग सकता है; बेचने से पहले जाँचें।",
            "निर्यात: आयातक-निर्यातक कोड (IEC)। ब्रांड नाम: ट्रेडमार्क पंजीकरण से सुरक्षित होता है।"])},
        [("FSSAI", "FSSAI", LEGAL.format(6)), ("Cosmetic registration", "कॉस्मेटिक पंजीकरण", LEGAL.format(8)), ("Trademark", "ट्रेडमार्क", LEGAL.format(9)), ("IEC", "IEC", LEGAL.format(10))]),
    ("tax", {
        "en": ("Taxes and returns", [
            "GST registration is needed when turnover crosses the limit for your state and type of business, or for most online marketplace selling; below the limit it is optional.",
            "Once registered under GST, file GST returns on time even if there were no sales, or late fees add up.",
            "File the income tax return every year; TAN is needed only if you deduct TDS, for example on rent or contractor payments above the limits."]),
        "hi": ("टैक्स और रिटर्न", [
            "जब कारोबार आपके राज्य और व्यवसाय के प्रकार की सीमा से ऊपर जाए, या ज़्यादातर ऑनलाइन मार्केटप्लेस पर बेचने के लिए GST पंजीकरण ज़रूरी; सीमा से नीचे वैकल्पिक।",
            "GST में पंजीकरण के बाद बिक्री न हो तब भी रिटर्न समय पर भरें, वरना लेट फ़ीस बढ़ती जाती है।",
            "हर साल आयकर रिटर्न भरें; TAN तभी चाहिए जब आप TDS काटें, जैसे सीमा से ज़्यादा किराया या ठेकेदार भुगतान पर।"])},
        [("GST registration", "GST पंजीकरण", LEGAL.format(2)), ("TAN", "TAN", LEGAL.format(4))]),
    ("labels", {
        "en": ("Labels, weights and workers", [
            "Packed goods must show maker's name and address, net quantity, MRP, month and year of packing and a customer care contact; food also needs the FSSAI number and veg/non-veg mark.",
            "Use a stamped (verified) weighing scale.",
            "If you employ workers: pay at least the minimum wage, keep attendance and wage records, and follow PF and ESI rules once you cross their worker limits."]),
        "hi": ("लेबल, तौल और कर्मचारी", [
            "पैक सामान पर बनाने वाले का नाम-पता, शुद्ध मात्रा, MRP, पैकिंग का महीना-साल और ग्राहक सेवा संपर्क ज़रूरी; खाने पर FSSAI नंबर और शाकाहारी/मांसाहारी निशान भी।",
            "मुहर लगा (सत्यापित) तराज़ू इस्तेमाल करें।",
            "कर्मचारी रखें तो: कम से कम न्यूनतम मज़दूरी दें, हाज़िरी और वेतन का रिकॉर्ड रखें, और कर्मचारियों की सीमा पार होने पर PF और ESI के नियम मानें।"])},
        [("Selling guide: packaging rules", "बिक्री गाइड: पैकेजिंग नियम", "/entrepreneurship-viewer/selling-guide/#pack")]),
    ("shg", {
        "en": ("Self-help groups", [
            "SHGs have their own rules on meetings, books, bank linkage and when FSSAI or GST apply to group businesses."]),
        "hi": ("स्वयं सहायता समूह", [
            "SHG के लिए बैठक, किताबें, बैंक लिंकेज और समूह व्यवसाय पर FSSAI या GST कब लागू होते हैं, इसके अपने नियम हैं।"])},
        [("SHG legal guide", "SHG क़ानूनी गाइड", "/entrepreneurship-viewer/shg-legal-guide/")]),
]

BRAND = [
    ("brand", {
        "en": ("Branding: a name people remember and trust", [
            "Choose a short, easy name that is not already used; check the trademark search before printing anything.",
            "Use the same name, logo and colours everywhere: packet, shop board, visiting card, WhatsApp and bills.",
            "Your promise matters more than the logo: fixed quality, honest weight and on-time delivery build the brand."]),
        "hi": ("ब्रांडिंग: ऐसा नाम जो याद रहे और भरोसा दे", [
            "छोटा, आसान नाम चुनें जो पहले से इस्तेमाल न हो; कुछ भी छपवाने से पहले ट्रेडमार्क खोज देखें।",
            "हर जगह एक ही नाम, लोगो और रंग: पैकेट, दुकान का बोर्ड, विज़िटिंग कार्ड, WhatsApp और बिल।",
            "लोगो से ज़्यादा आपका वादा मायने रखता है: एक जैसी गुणवत्ता, सही तौल और समय पर डिलीवरी से ब्रांड बनता है।"])},
        [("Branding and marketing quiz", "ब्रांडिंग और मार्केटिंग क्विज़", Q.format("branding-and-marketing")), ("Trademark", "ट्रेडमार्क", LEGAL.format(9))]),
    ("pack", {
        "en": ("Packaging: protect, inform and sell", [
            "Packing must keep the product safe and fresh: food-grade material for food, sealed packets, strong boxes for transport.",
            "A clean, simple design with the brand name large and clear sells better than a crowded label.",
            "Print the details the law asks for (step 4). Buy packing material in bulk only after the design is final and tested with buyers."]),
        "hi": ("पैकेजिंग: सुरक्षा, जानकारी और बिक्री", [
            "पैकिंग से उत्पाद सुरक्षित और ताज़ा रहे: खाने के लिए फ़ूड-ग्रेड सामग्री, सील पैकेट, ढुलाई के लिए मज़बूत डिब्बे।",
            "बड़े, साफ़ ब्रांड नाम वाला सादा डिज़ाइन भरे हुए लेबल से ज़्यादा बिकता है।",
            "क़ानून के ज़रूरी विवरण छापें (चरण 4)। डिज़ाइन तय होने और ख़रीदारों से परखने के बाद ही थोक में पैकिंग सामान लें।"])},
        [("Pricing quiz", "मूल्य निर्धारण क्विज़", Q.format("pricing-strategies-and-standards"))]),
    ("books", {
        "en": ("Bookkeeping: know your profit every month", [
            "Keep business money separate from home money; one bank account and UPI for the business.",
            "Write every sale, purchase and expense daily in a cash book or a phone app; keep all bills.",
            "Shops can make GST bills and track stock and credit in Tejas Billing; SHGs can keep savings, loans and meetings in Sakhi MIS. Both are by Tejas Technology: 7-day free trial, then paid.",
            "Every month check: sales, costs, profit, money to receive (credit given) and money to pay. Banks ask for these records before a loan."]),
        "hi": ("हिसाब-किताब: हर महीने मुनाफ़ा जानें", [
            "व्यवसाय का पैसा घर के पैसे से अलग रखें; व्यवसाय का एक बैंक खाता और UPI।",
            "हर बिक्री, ख़रीद और खर्च रोज़ रोकड़ बही या फ़ोन ऐप में लिखें; सारे बिल संभालें।",
            "दुकानें तेजस बिलिंग में GST बिल, स्टॉक और उधार रख सकती हैं; SHG सखी MIS में बचत, ऋण और बैठक। दोनों तेजस टेक्नोलॉजी के हैं: 7 दिन मुफ़्त ट्रायल, फिर शुल्क।",
            "हर महीने देखें: बिक्री, खर्च, मुनाफ़ा, लेना बाकी (उधार दिया) और देना बाकी। ऋण से पहले बैंक यही रिकॉर्ड माँगते हैं।"])},
        [BILLING, SAKHI, ("Bookkeeping quiz", "हिसाब-किताब क्विज़", Q.format("bookkeeping")), ("Profit calculator", "मुनाफ़ा कैलकुलेटर", "/entrepreneurship-viewer/calculators/#profit")]),
    ("cert", {
        "en": ("Get the Udyami Ready certificate", [
            "Pass the four short quizzes on business plan, pricing, branding and bookkeeping and get one combined certificate."]),
        "hi": ("उद्यमी रेडी प्रमाण पत्र पाएँ", [
            "व्यवसाय योजना, मूल्य निर्धारण, ब्रांडिंग और हिसाब-किताब की चार छोटी क्विज़ पास करें और एक संयुक्त प्रमाण पत्र पाएँ।"])},
        [("Udyami Ready", "उद्यमी रेडी", "/entrepreneurship-viewer/udyami-ready/")]),
]

PAGES = {
    "entity": {"sections": ENTITY, "path": "entity-registration/",
               "eyebrow": ("Entity Registration", "संस्था पंजीकरण"),
               "title": ("Choose Your Business Entity: Proprietorship, SHG, Partnership, LLP, Company, Cooperative, FPO",
                         "व्यवसाय का क़ानूनी रूप चुनें: एकल स्वामित्व, SHG, साझेदारी, LLP, कंपनी, सहकारी, FPO"),
               "desc": ("Which legal form suits your business, who is responsible for debts, and how to register it. An SHG is never registered.",
                        "आपके व्यवसाय के लिए कौन सा क़ानूनी रूप सही है, कर्ज़ की ज़िम्मेदारी किसकी, और पंजीकरण कैसे करें। SHG का पंजीकरण नहीं होता।"),
               "note": ("Rules and fees change; confirm on the official portal or with a chartered accountant before registering.",
                        "नियम और फ़ीस बदलते रहते हैं; पंजीकरण से पहले आधिकारिक पोर्टल या चार्टर्ड अकाउंटेंट से पुष्टि करें।")},
    "legal": {"sections": COMPLIANCE, "path": "legal-compliance/",
              "eyebrow": ("Legal Compliance", "क़ानूनी अनुपालन"),
              "title": ("Legal Compliance for Small Businesses: Udyam, FSSAI, GST, Shop Licence, Labels and Workers",
                        "छोटे व्यवसायों का क़ानूनी अनुपालन: उद्यम, FSSAI, GST, दुकान लाइसेंस, लेबल और कर्मचारी"),
              "desc": ("The registrations, licences, tax returns and rules a small business must follow, with links to apply.",
                       "छोटे व्यवसाय के लिए ज़रूरी पंजीकरण, लाइसेंस, टैक्स रिटर्न और नियम, आवेदन के लिंक के साथ।"),
              "note": ("Limits for GST, PF, ESI and licences differ by state and business; confirm the current rules before you apply.",
                       "GST, PF, ESI और लाइसेंस की सीमाएँ राज्य और व्यवसाय के हिसाब से अलग हैं; आवेदन से पहले मौजूदा नियम देखें।")},
    "brand": {"sections": BRAND, "path": "branding-packaging-bookkeeping/",
              "eyebrow": ("Branding, Packaging and Bookkeeping", "ब्रांडिंग, पैकेजिंग और हिसाब-किताब"),
              "title": ("Branding, Packaging and Bookkeeping for Small Businesses and SHGs",
                        "छोटे व्यवसाय और SHG के लिए ब्रांडिंग, पैकेजिंग और हिसाब-किताब"),
              "desc": ("Build a name people trust, pack your product well and keep simple books so you know your profit every month.",
                       "भरोसेमंद नाम बनाएँ, उत्पाद अच्छी तरह पैक करें और आसान हिसाब रखें ताकि हर महीने मुनाफ़ा पता रहे।"),
              "note": ("Free quizzes on each topic give a certificate.", "हर विषय पर मुफ़्त क्विज़ से प्रमाण पत्र मिलता है।")},
}

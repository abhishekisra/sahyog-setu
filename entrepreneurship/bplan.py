"""Fillable Business Plan (2026-12-11, user pasted a trilingual trainee format as an EXAMPLE:
"khud se bhare; idea ke liye already business plan hai, plan dekho fir khud se banao").
Our own form in English / Hindi / Marathi. Everything is filled and kept in the browser (localStorage);
nothing is sent to the server. Totals, monthly profit and break-even are worked out on the page."""
import json

from django.http import Http404
from django.shortcuts import render

from .udyam_data import BUSINESSES, BY_SLUG

LANGS = ("en", "hi", "mr")

# key: (English, Hindi, Marathi)
T = {
    "eyebrow": ("Business Plan", "व्यवसाय योजना", "व्यवसाय आराखडा"),
    "title": ("Business Plan Format: Fill Your Own Plan", "व्यवसाय योजना प्रारूप: अपनी योजना ख़ुद भरें", "व्यवसाय आराखडा नमुना: तुमचा आराखडा स्वतः भरा"),
    "title_b": ("Business Plan for {b}: Fill Your Own Plan", "{b} की व्यवसाय योजना: ख़ुद भरें", "{b} व्यवसाय आराखडा: स्वतः भरा"),
    "desc": ("A simple, fillable business plan: your idea, customers, selling, running the business, money, break-even, SWOT, risks and goals. Print it or save it as a PDF.",
             "आसान, भरने योग्य व्यवसाय योजना: आपका विचार, ग्राहक, बिक्री, संचालन, पैसा, ब्रेक-ईवन, SWOT, जोखिम और लक्ष्य। प्रिंट करें या PDF में सेव करें।",
             "सोपा, भरता येणारा व्यवसाय आराखडा: तुमची कल्पना, ग्राहक, विक्री, कामकाज, पैसा, ना नफा ना तोटा, SWOT, जोखीम आणि ध्येय. प्रिंट करा किंवा PDF मध्ये जतन करा."),
    "how": ("Fill every box in simple words. If you are not sure, write an estimate and add \"(estimate)\". What you type stays only on this phone or computer.",
            "हर खाने में सरल शब्दों में लिखें। पक्का पता न हो तो अनुमान लिखें और \"(अनुमान)\" जोड़ दें। आपकी भरी जानकारी केवल इसी फ़ोन या कंप्यूटर में रहती है।",
            "प्रत्येक रकान्यात सोप्या शब्दांत लिहा. नक्की माहीत नसल्यास अंदाज लिहा आणि \"(अंदाज)\" जोडा. तुम्ही भरलेली माहिती फक्त याच फोन किंवा संगणकात राहते."),
    "look_first": ("First look at ready plans for ideas:", "पहले विचार के लिए तैयार योजनाएँ देखें:", "आधी कल्पनांसाठी तयार आराखडे पाहा:"),
    "guides": ("30 business guides", "30 व्यवसाय गाइड", "30 व्यवसाय मार्गदर्शिका"),
    "pdfs": ("Ready project report PDFs", "तैयार प्रोजेक्ट रिपोर्ट PDF", "तयार प्रकल्प अहवाल PDF"),
    "start_from": ("Start from a business (fills ideas you can change)", "किसी व्यवसाय से शुरू करें (विचार भर देगा, आप बदल सकते हैं)", "एखाद्या व्यवसायापासून सुरू करा (कल्पना भरल्या जातील, तुम्ही बदलू शकता)"),
    "choose": ("Choose a business", "व्यवसाय चुनें", "व्यवसाय निवडा"),
    "sample": ("See a filled sample", "भरा हुआ नमूना देखें", "भरलेला नमुना पाहा"),
    "print": ("Print / Save as PDF", "प्रिंट / PDF में सेव करें", "प्रिंट / PDF मध्ये जतन करा"),
    "clear": ("Clear all", "सब मिटाएँ", "सर्व पुसा"),
    "confirm": ("This will replace what you have typed. Continue?", "इससे आपकी भरी जानकारी बदल जाएगी। आगे बढ़ें?", "यामुळे तुम्ही भरलेली माहिती बदलेल. पुढे जायचे?"),
    "saved": ("Saved on this device", "इस डिवाइस पर सेव है", "या डिव्हाइसवर जतन झाले"),
    "report_cta": ("Need a bank loan? Make the bank-format project report", "बैंक ऋण चाहिए? बैंक प्रारूप की प्रोजेक्ट रिपोर्ट बनाएँ", "बँक कर्ज हवे? बँक नमुन्यातील प्रकल्प अहवाल बनवा"),
    # 1
    "s1": ("1. Your details", "1. आपका विवरण", "1. तुमची माहिती"),
    "name": ("Name", "नाम", "नाव"), "place": ("Village, block / taluka, district", "गाँव, ब्लॉक / तहसील, ज़िला", "गाव, तालुका, जिल्हा"),
    "mobile": ("Mobile", "मोबाइल", "मोबाईल"), "edu": ("Education", "शिक्षा", "शिक्षण"),
    "exp": ("Experience and skills", "अनुभव और हुनर", "अनुभव व कौशल्य"), "batch": ("Training batch (if any)", "प्रशिक्षण बैच (अगर हो)", "प्रशिक्षण बॅच (असल्यास)"),
    "date": ("Date", "दिनांक", "तारीख"),
    # 2
    "s2": ("2. Your business idea", "2. आपका व्यवसाय विचार", "2. तुमची व्यवसाय कल्पना"),
    "h2": ("Write clearly what you will sell, to whom and why. Example: \"Home-style tiffin at ₹80 for hostel students.\"",
           "साफ़ लिखें कि क्या बेचेंगे, किसे और क्यों। जैसे: \"हॉस्टल के छात्रों के लिए ₹80 में घर जैसा टिफ़िन।\"",
           "काय विकणार, कोणाला आणि का ते स्पष्ट लिहा. उदा. \"हॉस्टेलमधील विद्यार्थ्यांसाठी ₹80 मध्ये घरगुती डबा.\""),
    "bname": ("Business name", "व्यवसाय का नाम", "व्यवसायाचे नाव"),
    "btype": ("Type of business", "व्यवसाय का प्रकार", "व्यवसायाचा प्रकार"),
    "t_mfg": ("Making a product", "उत्पादन बनाना", "उत्पादन"), "t_svc": ("Service", "सेवा", "सेवा"), "t_trd": ("Buying and selling (trading)", "ख़रीद-बिक्री (व्यापार)", "खरेदी-विक्री (व्यापार)"),
    "owner": ("Who owns it", "मालिक कौन", "मालकी कोणाची"),
    "o_self": ("Myself", "स्वयं", "स्वतः"), "o_shg": ("Self-help group", "स्वयं सहायता समूह", "बचत गट"), "o_part": ("Partnership", "साझेदारी", "भागीदारी"), "o_fpo": ("FPO / cooperative", "FPO / सहकारी", "FPO / सहकारी संस्था"),
    "loc": ("Where will the business run?", "व्यवसाय कहाँ चलेगा?", "व्यवसाय कुठे चालेल?"),
    "problem": ("What need or problem of customers does it solve?", "ग्राहकों की कौन सी ज़रूरत या परेशानी दूर करेगा?", "ग्राहकांची कोणती गरज किंवा अडचण सोडवेल?"),
    "product": ("Product or service (what exactly)", "उत्पाद या सेवा (ठीक-ठीक क्या)", "उत्पादन किंवा सेवा (नेमके काय)"),
    "diff": ("What makes yours different or better?", "आपका दूसरों से अलग या बेहतर क्या है?", "तुमचे इतरांपेक्षा वेगळे किंवा चांगले काय?"),
    # 3
    "s3": ("3. Customers and market", "3. ग्राहक और बाज़ार", "3. ग्राहक व बाजारपेठ"),
    "h3": ("Talk to at least 10 possible customers before you start, not only relatives and friends.",
           "शुरू करने से पहले कम से कम 10 संभावित ग्राहकों से बात करें, सिर्फ़ रिश्तेदारों और दोस्तों से नहीं।",
           "सुरू करण्यापूर्वी किमान 10 संभाव्य ग्राहकांशी बोला, फक्त नातेवाईक व मित्रांशी नाही."),
    "who": ("Who are your customers?", "आपके ग्राहक कौन हैं?", "तुमचे ग्राहक कोण?"),
    "where": ("Where are they?", "वे कहाँ हैं?", "ते कुठे आहेत?"),
    "cpm": ("Expected customers in a month", "महीने में अनुमानित ग्राहक", "महिन्याला अंदाजे ग्राहक"),
    "learn": ("How many people did you ask, and what did you learn?", "कितने लोगों से पूछा और क्या पता चला?", "किती लोकांना विचारले आणि काय समजले?"),
    "comp": ("Compare with others selling the same", "वही बेचने वालों से तुलना", "तेच विकणाऱ्यांशी तुलना"),
    "point": ("Point", "बिंदु", "मुद्दा"), "mine": ("Mine", "मेरा", "माझा"), "c1": ("Competitor 1", "प्रतियोगी 1", "स्पर्धक 1"), "c2": ("Competitor 2", "प्रतियोगी 2", "स्पर्धक 2"),
    "price": ("Price", "कीमत", "किंमत"), "quality": ("Quality", "गुणवत्ता", "गुणवत्ता"), "service": ("Service", "सेवा", "सेवा"), "weak": ("Weakness", "कमी", "कमतरता"),
    "survey": ("Customer survey", "ग्राहक सर्वे", "ग्राहक सर्वेक्षण"),
    "sv_name": ("Name", "नाम", "नाव"), "sv_from": ("Buys from now", "अभी कहाँ से लेते हैं", "सध्या कुठून घेतात"), "sv_pay": ("Pays (₹)", "कितना देते हैं (₹)", "किती देतात (₹)"),
    "sv_prob": ("Problem", "परेशानी", "अडचण"), "sv_buy": ("Will buy from us?", "हमसे लेंगे?", "आमच्याकडून घेणार?"),
    "yes": ("Yes", "हाँ", "हो"), "no": ("No", "नहीं", "नाही"), "maybe": ("Maybe", "शायद", "कदाचित"),
    "add_row": ("Add a row", "पंक्ति जोड़ें", "ओळ जोडा"),
    # 4
    "s4": ("4. Selling and promotion", "4. बिक्री और प्रचार", "4. विक्री व प्रचार"),
    "h4": ("Price = cost per unit + your profit. Check what others charge.", "कीमत = प्रति इकाई लागत + आपका मुनाफ़ा। दूसरे कितना लेते हैं, देखें।", "किंमत = एका नगाचा खर्च + तुमचा नफा. इतर किती घेतात ते पाहा."),
    "unit": ("Unit you sell (plate, kg, packet, piece…)", "बिक्री की इकाई (प्लेट, किलो, पैकेट, पीस…)", "विक्रीचे एकक (डबा, किलो, पाकीट, नग…)"),
    "P": ("Selling price per unit (₹)", "प्रति इकाई बिक्री कीमत (₹)", "एका नगाची विक्री किंमत (₹)"),
    "pricewhy": ("How did you fix this price?", "यह कीमत कैसे तय की?", "ही किंमत कशी ठरवली?"),
    "sellwhere": ("Where will you sell?", "कहाँ बेचेंगे?", "कुठे विकणार?"),
    "promo": ("How will people come to know? (promotion)", "लोगों को कैसे पता चलेगा? (प्रचार)", "लोकांना कसे कळेल? (प्रचार)"),
    "credit": ("Will you sell on credit? On what terms?", "उधार देंगे? किन शर्तों पर?", "उधार देणार? कोणत्या अटींवर?"),
    # 5
    "s5": ("5. Running the business and team", "5. संचालन और टीम", "5. कामकाज व टीम"),
    "premises": ("Place: own or rented?", "जगह: अपनी या किराये की?", "जागा: स्वतःची की भाड्याची?"),
    "machines": ("Machines and equipment", "मशीन और सामान", "यंत्रे व साहित्य"),
    "raw": ("Raw material and where you will buy it", "कच्चा माल और कहाँ से ख़रीदेंगे", "कच्चा माल व कुठून घेणार"),
    "workers": ("Who will work, and who does what?", "कौन काम करेगा, कौन क्या करेगा?", "कोण काम करेल, कोण काय करेल?"),
    "regs": ("Registrations and licences you need", "ज़रूरी पंजीकरण और लाइसेंस", "आवश्यक नोंदणी व परवाने"),
    "sched": ("Daily work schedule", "रोज़ का काम", "रोजचे कामाचे वेळापत्रक"),
    "time": ("Time", "समय", "वेळ"), "task": ("Work", "काम", "काम"), "who_does": ("Who", "कौन", "कोण"),
    "docs": ("Documents checklist (tick what you have)", "दस्तावेज़ सूची (जो हैं उन पर निशान लगाएँ)", "कागदपत्रे यादी (जी आहेत त्यावर खूण करा)"),
    "d_aadhaar": ("Aadhaar", "आधार", "आधार"), "d_pan": ("PAN", "पैन", "पॅन"), "d_bank": ("Bank passbook", "बैंक पासबुक", "बँक पासबुक"),
    "d_addr": ("Address proof", "पते का प्रमाण", "पत्ता पुरावा"), "d_udyam": ("Udyam registration", "उद्यम पंजीकरण", "उद्यम नोंदणी"),
    "d_shop": ("Shop and Establishment registration", "दुकान एवं स्थापना पंजीकरण", "दुकान अधिनियम नोंदणी"), "d_fssai": ("FSSAI (food business)", "FSSAI (खाद्य व्यवसाय)", "FSSAI (अन्न व्यवसाय)"),
    "d_gst": ("GST", "GST", "GST"), "d_quote": ("Machine quotations", "मशीन के कोटेशन", "यंत्रांचे कोटेशन"),
    # 6
    "s6": ("6. Money plan", "6. पैसे की योजना", "6. आर्थिक आराखडा"),
    "startup": ("Start-up cost", "शुरुआती लागत", "सुरुवातीचा खर्च"), "item": ("Item", "मद", "बाब"), "amount": ("Amount (₹)", "राशि (₹)", "रक्कम (₹)"),
    "su_place": ("Place and repairs", "जगह और मरम्मत", "जागा व दुरुस्ती"), "su_mach": ("Machines and equipment", "मशीन और सामान", "यंत्रे व साहित्य"),
    "su_stock": ("First stock of raw material", "पहला कच्चा माल", "पहिला कच्चा माल"), "su_reg": ("Registrations and licences", "पंजीकरण और लाइसेंस", "नोंदणी व परवाने"),
    "su_promo": ("Promotion", "प्रचार", "प्रचार"), "su_res": ("Reserve for emergencies", "आपात राशि", "राखीव रक्कम"),
    "total_a": ("Total (A)", "कुल (A)", "एकूण (A)"),
    "funds": ("Where will the money come from?", "पैसा कहाँ से आएगा?", "पैसा कुठून येणार?"),
    "f_own": ("Own money", "अपना पैसा", "स्वतःचे पैसे"), "f_loan": ("Loan", "ऋण", "कर्ज"), "f_grant": ("Grant or other", "अनुदान या अन्य", "अनुदान किंवा इतर"),
    "total": ("Total", "कुल", "एकूण"),
    "f_ok": ("Matches the start-up cost.", "शुरुआती लागत के बराबर है।", "सुरुवातीच्या खर्चाइतके आहे."),
    "f_short": ("Short by ₹{n}. Arrange this money too.", "₹{n} कम है। यह पैसा भी जुटाएँ।", "₹{n} कमी आहेत. हे पैसेही जमवा."),
    "f_extra": ("₹{n} more than needed.", "ज़रूरत से ₹{n} ज़्यादा।", "गरजेपेक्षा ₹{n} जास्त."),
    "unitcost": ("Cost of one unit", "प्रति इकाई लागत", "एका नगाचा खर्च"),
    "uc_raw": ("Raw material", "कच्चा माल", "कच्चा माल"), "uc_pack": ("Packing", "पैकिंग", "पॅकिंग"), "uc_fuel": ("Gas, power and other", "गैस, बिजली और अन्य", "गॅस, वीज व इतर"),
    "uc_del": ("Delivery", "ढुलाई", "वाहतूक"), "total_v": ("Total (V)", "कुल (V)", "एकूण (V)"),
    "fixed": ("Monthly fixed cost", "मासिक स्थिर खर्च", "मासिक स्थिर खर्च"),
    "fx_rent": ("Rent", "किराया", "भाडे"), "fx_sal": ("Salaries (include your own)", "वेतन (अपना भी जोड़ें)", "पगार (स्वतःचाही धरा)"),
    "fx_util": ("Electricity, water, phone", "बिजली, पानी, फ़ोन", "वीज, पाणी, फोन"), "fx_emi": ("Loan instalment", "ऋण किस्त", "कर्ज हप्ता"),
    "fx_other": ("Other", "अन्य", "इतर"), "total_f": ("Total (F)", "कुल (F)", "एकूण (F)"),
    "pl": ("Monthly profit and loss", "महीने का लाभ-हानि", "मासिक नफा-तोटा"),
    "m1": ("Month 1", "महीना 1", "महिना 1"), "m2": ("Month 2", "महीना 2", "महिना 2"), "m3": ("Month 3", "महीना 3", "महिना 3"),
    "units": ("Units sold", "बिकी इकाइयाँ", "विकलेले नग"), "sales": ("Sales (B) = units × P", "बिक्री (B) = इकाई × P", "विक्री (B) = नग × P"),
    "varc": ("Variable cost (C) = units × V", "बदलता खर्च (C) = इकाई × V", "बदलता खर्च (C) = नग × V"),
    "fixc": ("Fixed cost (D) = F", "स्थिर खर्च (D) = F", "स्थिर खर्च (D) = F"),
    "profit": ("Profit = B − C − D", "लाभ = B − C − D", "नफा = B − C − D"),
    "bep": ("Break-even", "ब्रेक-ईवन", "ना नफा ना तोटा"),
    "bep_line": ("You must sell {u} {unit} a month (about {d} a day) to cover all costs.",
                 "सारे खर्च निकालने के लिए महीने में {u} {unit} बेचनी होंगी (रोज़ लगभग {d})।",
                 "सर्व खर्च भरून निघण्यासाठी महिन्याला {u} {unit} विकावे लागतील (रोज सुमारे {d})."),
    "bep_need": ("Fill the price (P), cost per unit (V) and monthly fixed cost (F) to see this.",
                 "यह देखने के लिए कीमत (P), प्रति इकाई लागत (V) और मासिक स्थिर खर्च (F) भरें।",
                 "हे पाहण्यासाठी किंमत (P), एका नगाचा खर्च (V) आणि मासिक स्थिर खर्च (F) भरा."),
    "bep_loss": ("Your price is not more than the cost per unit, so every sale is a loss. Raise the price or cut the cost.",
                 "आपकी कीमत प्रति इकाई लागत से ज़्यादा नहीं है, इसलिए हर बिक्री पर घाटा है। कीमत बढ़ाएँ या लागत घटाएँ।",
                 "तुमची किंमत एका नगाच्या खर्चापेक्षा जास्त नाही, म्हणून प्रत्येक विक्रीत तोटा आहे. किंमत वाढवा किंवा खर्च कमी करा."),
    "bep_formula": ("Units = F ÷ (P − V)", "इकाइयाँ = F ÷ (P − V)", "नग = F ÷ (P − V)"),
    # 7-10
    "s7": ("7. SWOT: strengths, weaknesses, opportunities, threats", "7. SWOT: ताकत, कमज़ोरी, अवसर, ख़तरे", "7. SWOT: बलस्थाने, कमकुवत बाजू, संधी, धोके"),
    "h7": ("Strengths and weaknesses are inside you and your business; opportunities and threats come from outside.",
           "ताकत और कमज़ोरी आपके और व्यवसाय के अंदर की हैं; अवसर और ख़तरे बाहर से आते हैं।",
           "बलस्थाने व कमकुवत बाजू तुमच्या व व्यवसायाच्या आतल्या; संधी व धोके बाहेरून येतात."),
    "sw_s": ("Strengths", "ताकत", "बलस्थाने"), "sw_w": ("Weaknesses", "कमज़ोरी", "कमकुवत बाजू"), "sw_o": ("Opportunities", "अवसर", "संधी"), "sw_t": ("Threats", "ख़तरे", "धोके"),
    "s8": ("8. Risks and what you will do", "8. जोखिम और समाधान", "8. जोखीम व उपाय"),
    "risk": ("Risk", "जोखिम", "जोखीम"), "sol": ("What you will do", "क्या करेंगे", "काय करणार"),
    "s9": ("9. Goals and 12-month plan", "9. लक्ष्य और 12 महीने की योजना", "9. ध्येय व 12 महिन्यांचा आराखडा"),
    "g3m": ("In 3 months", "3 महीने में", "3 महिन्यांत"), "g1y": ("In 1 year", "1 साल में", "1 वर्षात"), "g3y": ("In 3 years", "3 साल में", "3 वर्षांत"),
    "goal_hint": ("Write goals in numbers, e.g. \"40 tiffins a day\".", "लक्ष्य संख्या में लिखें, जैसे \"रोज़ 40 टिफ़िन\"।", "ध्येय संख्येत लिहा, उदा. \"रोज 40 डबे\"."),
    "period": ("Period", "समय", "कालावधी"), "actions": ("What you will do", "क्या करेंगे", "काय करणार"), "target": ("Target", "लक्ष्य", "लक्ष्य"), "done": ("Done?", "हुआ?", "झाले?"),
    "p1": ("Month 1", "महीना 1", "महिना 1"), "p2": ("Months 2–3", "महीने 2–3", "महिने 2–3"), "p3": ("Months 4–6", "महीने 4–6", "महिने 4–6"),
    "p4": ("Months 7–9", "महीने 7–9", "महिने 7–9"), "p5": ("Months 10–12", "महीने 10–12", "महिने 10–12"),
    "s10": ("10. Summary", "10. सारांश", "10. सारांश"),
    "h10": ("Fill this last: describe your business in 4–5 lines.", "यह आख़िर में भरें: अपना व्यवसाय 4–5 पंक्तियों में बताएँ।", "हे शेवटी भरा: तुमचा व्यवसाय 4–5 ओळींत सांगा."),
    "s11": ("11. Declaration", "11. घोषणा", "11. घोषणा"),
    "decl": ("The information above is true to the best of my knowledge.", "ऊपर दी गई जानकारी मेरी जानकारी के अनुसार सही है।", "वरील माहिती माझ्या माहितीनुसार खरी आहे."),
    "sign": ("Signature", "हस्ताक्षर", "सही"),
    "trainer": ("For the trainer (optional)", "प्रशिक्षक के लिए (वैकल्पिक)", "प्रशिक्षकासाठी (ऐच्छिक)"),
    "criterion": ("Criterion", "मापदंड", "निकष"), "max": ("Max", "अधिकतम", "कमाल"), "score": ("Score", "मिले", "मिळाले"),
    "tc1": ("Clarity of idea", "विचार की स्पष्टता", "कल्पनेची स्पष्टता"), "tc2": ("Market research", "बाज़ार शोध", "बाजार संशोधन"),
    "tc3": ("Selling and operations", "बिक्री और संचालन", "विक्री व कामकाज"), "tc4": ("Money plan", "पैसे की योजना", "आर्थिक आराखडा"),
    "tc5": ("Risks and goals", "जोखिम और लक्ष्य", "जोखीम व ध्येय"), "tcomment": ("Trainer's comments", "प्रशिक्षक की टिप्पणी", "प्रशिक्षकाचा अभिप्राय"),
    "tsign": ("Trainer's signature", "प्रशिक्षक के हस्ताक्षर", "प्रशिक्षकाची सही"),
    "gate_t": ("First read the business plan guide", "पहले व्यवसाय योजना गाइड पढ़ें", "आधी व्यवसाय आराखडा मार्गदर्शिका वाचा"),
    "gate_p": ("It takes about 10 minutes: the 7 steps, market research, break-even with examples and the common mistakes. Your plan will be much better after it.",
               "लगभग 10 मिनट लगेंगे: 7 चरण, बाज़ार शोध, उदाहरण के साथ ब्रेक-ईवन और आम गलतियाँ। इसके बाद आपकी योजना बहुत बेहतर बनेगी।",
               "सुमारे 10 मिनिटे लागतील: 7 टप्पे, बाजार संशोधन, उदाहरणांसह ना नफा ना तोटा आणि नेहमीच्या चुका. त्यानंतर तुमचा आराखडा खूप चांगला होईल."),
    "gate_btn": ("Read the guide", "गाइड पढ़ें", "मार्गदर्शिका वाचा"),
    "reread": ("Business plan guide", "व्यवसाय योजना गाइड", "व्यवसाय आराखडा मार्गदर्शिका"),
    "lang_en": ("English", "English", "English"), "lang_hi": ("हिन्दी", "हिन्दी", "हिन्दी"), "lang_mr": ("मराठी", "मराठी", "मराठी"),
}

# Made-up filled sample (tiffin), per language
SAMPLE = {
    "en": {"bname": "Annapurna Tiffin Service", "btype": "svc", "owner": "self", "loc": "Rented room near the college hostels",
           "problem": "Students and office workers do not get clean, home-style food at a fair price.",
           "product": "Lunch and dinner tiffin: 4 rotis, dal, sabzi, rice and salad", "diff": "Home taste, fixed menu for each day, delivery on time",
           "who": "Hostel students and employees", "where": "Within 3 km of the college", "cpm": "40 regular customers",
           "learn": "Asked 12 people; 9 said they would pay ₹70–90 if food is clean and on time.",
           "unit": "tiffin", "P": "80", "pricewhy": "Cost ₹50 + profit ₹30; dhabas charge ₹90–100",
           "sellwhere": "Delivery to hostels and offices; monthly plans", "promo": "WhatsApp group, leaflets at the hostel gate, free tasting on day 1",
           "credit": "Monthly plan paid in advance; no credit", "premises": "Rented kitchen", "machines": "Gas stove, big utensils, tiffin boxes, fridge",
           "raw": "Wholesale vegetable market, local kirana", "workers": "Me: cooking; one helper: cutting and washing; one delivery person",
           "regs": "FSSAI registration, Udyam, shop registration",
           "su_place": "10000", "su_mach": "35000", "su_stock": "8000", "su_reg": "2000", "su_promo": "2000", "su_res": "10000",
           "f_own": "17000", "f_loan": "50000", "f_grant": "0",
           "uc_raw": "38", "uc_pack": "5", "uc_fuel": "4", "uc_del": "3",
           "fx_rent": "8000", "fx_sal": "18000", "fx_util": "2500", "fx_emi": "0", "fx_other": "1500",
           "u1": "600", "u2": "900", "u3": "1200",
           "sw_s": "Good cook; know the area", "sw_w": "No delivery vehicle yet", "sw_o": "New hostel opening next year", "sw_t": "Vegetable prices go up",
           "r1": "Vegetables become costly", "s1": "Seasonal menu; buy in bulk from the mandi", "r2": "Helper leaves", "s2": "Train a second helper",
           "g3m": "25 tiffins a day", "g1y": "50 tiffins a day", "g3y": "Second kitchen, 120 tiffins a day",
           "summary": "Annapurna Tiffin Service gives clean, home-style lunch and dinner at ₹80 to hostel students and employees near the college. Break-even is about 1,000 tiffins a month; the goal is 1,500 a month within 6 months."},
    "hi": {"bname": "अन्नपूर्णा टिफ़िन सेवा", "btype": "svc", "owner": "self", "loc": "कॉलेज हॉस्टल के पास किराये का कमरा",
           "problem": "छात्रों और नौकरीपेशा लोगों को सही दाम में साफ़, घर जैसा खाना नहीं मिलता।",
           "product": "दोपहर और रात का टिफ़िन: 4 रोटी, दाल, सब्ज़ी, चावल और सलाद", "diff": "घर का स्वाद, हर दिन का तय मेन्यू, समय पर डिलीवरी",
           "who": "हॉस्टल के छात्र और नौकरीपेशा", "where": "कॉलेज से 3 किमी के अंदर", "cpm": "40 पक्के ग्राहक",
           "learn": "12 लोगों से पूछा; 9 ने कहा साफ़ और समय पर खाना मिले तो ₹70–90 देंगे।",
           "unit": "टिफ़िन", "P": "80", "pricewhy": "लागत ₹50 + मुनाफ़ा ₹30; ढाबे ₹90–100 लेते हैं",
           "sellwhere": "हॉस्टल और दफ़्तरों में डिलीवरी; मासिक प्लान", "promo": "WhatsApp ग्रुप, हॉस्टल गेट पर पर्चे, पहले दिन मुफ़्त चखाना",
           "credit": "मासिक प्लान का पैसा पहले; उधार नहीं", "premises": "किराये की रसोई", "machines": "गैस चूल्हा, बड़े बर्तन, टिफ़िन डिब्बे, फ़्रिज",
           "raw": "थोक सब्ज़ी मंडी, स्थानीय किराना", "workers": "मैं: खाना बनाना; एक सहायक: काटना-धोना; एक डिलीवरी वाला",
           "regs": "FSSAI पंजीकरण, उद्यम, दुकान पंजीकरण",
           "sw_s": "अच्छा खाना बनाती हूँ; इलाक़ा जानती हूँ", "sw_w": "अभी डिलीवरी वाहन नहीं", "sw_o": "अगले साल नया हॉस्टल खुलेगा", "sw_t": "सब्ज़ी के दाम बढ़ना",
           "r1": "सब्ज़ी महँगी होना", "s1": "मौसमी मेन्यू; मंडी से थोक में ख़रीद", "r2": "सहायक का छोड़ना", "s2": "दूसरा सहायक भी तैयार रखना",
           "g3m": "रोज़ 25 टिफ़िन", "g1y": "रोज़ 50 टिफ़िन", "g3y": "दूसरी रसोई, रोज़ 120 टिफ़िन",
           "summary": "अन्नपूर्णा टिफ़िन सेवा कॉलेज के पास हॉस्टल के छात्रों और नौकरीपेशा लोगों को ₹80 में साफ़, घर जैसा दोपहर और रात का खाना देती है। ब्रेक-ईवन लगभग 1,000 टिफ़िन प्रति माह है; लक्ष्य 6 महीने में हर महीने 1,500 टिफ़िन है।"},
    "mr": {"bname": "अन्नपूर्णा डबा सेवा", "btype": "svc", "owner": "self", "loc": "कॉलेज हॉस्टेलजवळ भाड्याची खोली",
           "problem": "विद्यार्थी व नोकरदारांना योग्य किमतीत स्वच्छ, घरगुती जेवण मिळत नाही.",
           "product": "दुपारचा व रात्रीचा डबा: 4 पोळ्या, वरण, भाजी, भात व कोशिंबीर", "diff": "घरची चव, प्रत्येक दिवसाचा ठरलेला मेनू, वेळेवर पोहोच",
           "who": "हॉस्टेलचे विद्यार्थी व नोकरदार", "where": "कॉलेजपासून 3 किमीच्या आत", "cpm": "40 नियमित ग्राहक",
           "learn": "12 लोकांना विचारले; 9 जण म्हणाले स्वच्छ व वेळेवर जेवण मिळाल्यास ₹70–90 देऊ.",
           "unit": "डबा", "P": "80", "pricewhy": "खर्च ₹50 + नफा ₹30; खानावळी ₹90–100 घेतात",
           "sellwhere": "हॉस्टेल व कार्यालयांत पोहोच; मासिक योजना", "promo": "WhatsApp गट, हॉस्टेलच्या गेटवर पत्रके, पहिल्या दिवशी मोफत चव",
           "credit": "मासिक योजनेचे पैसे आगाऊ; उधार नाही", "premises": "भाड्याचे स्वयंपाकघर", "machines": "गॅस शेगडी, मोठी भांडी, डबे, फ्रिज",
           "raw": "घाऊक भाजी मंडई, स्थानिक किराणा", "workers": "मी: स्वयंपाक; एक मदतनीस: चिरणे-धुणे; एक पोहोचवणारा",
           "regs": "FSSAI नोंदणी, उद्यम, दुकान नोंदणी",
           "sw_s": "चांगला स्वयंपाक; परिसराची माहिती", "sw_w": "अजून पोहोचवण्यासाठी वाहन नाही", "sw_o": "पुढच्या वर्षी नवे हॉस्टेल सुरू होणार", "sw_t": "भाज्यांचे भाव वाढणे",
           "r1": "भाजी महाग होणे", "s1": "हंगामी मेनू; मंडईतून घाऊक खरेदी", "r2": "मदतनीस सोडून जाणे", "s2": "दुसरा मदतनीस तयार ठेवणे",
           "g3m": "रोज 25 डबे", "g1y": "रोज 50 डबे", "g3y": "दुसरे स्वयंपाकघर, रोज 120 डबे",
           "summary": "अन्नपूर्णा डबा सेवा कॉलेजजवळील हॉस्टेलचे विद्यार्थी व नोकरदारांना ₹80 मध्ये स्वच्छ, घरगुती दुपारचे व रात्रीचे जेवण देते. ना नफा ना तोटा सुमारे महिन्याला 1,000 डबे; 6 महिन्यांत महिन्याला 1,500 डबे हे ध्येय."},
}
for _k in ("su_place", "su_mach", "su_stock", "su_reg", "su_promo", "su_res", "f_own", "f_loan", "f_grant", "uc_raw", "uc_pack", "uc_fuel", "uc_del",
           "fx_rent", "fx_sal", "fx_util", "fx_emi", "fx_other", "u1", "u2", "u3"):
    for _l in ("hi", "mr"):
        SAMPLE[_l][_k] = SAMPLE["en"][_k]


def _lang(request):
    l = (request.GET.get("lang") or "en").strip().lower()
    return l if l in LANGS else "en"


def _from_business(b, lang):
    """Ideas from one of the 30 guides (Marathi uses the Hindi text, the closest we have)."""
    t = b["hi" if lang in ("hi", "mr") else "en"]
    return {"bname": t["name"], "product": t["summary"], "machines": "; ".join(t["machines"]), "raw": "; ".join(t["raw"]),
            "sellwhere": "; ".join(t["sell"]), "diff": "", "btype": {"service": "svc", "foodservice": "svc"}.get(b["cat"], "mfg")}


def business_plan(request, slug=None):
    from .udyam_views import ROOT, _ctx, _stepbar
    b = BY_SLUG.get(slug) if slug else None
    if slug and not b:
        raise Http404
    lang = _lang(request)
    i = LANGS.index(lang)
    tx = {k: v[i] for k, v in T.items()}
    base_lang = "hi" if lang == "mr" else lang
    path = ROOT + "business-plan/" + (f"{slug}/" if slug else "")
    bname = b[base_lang]["name"] if b else ""
    title = tx["title_b"].format(b=bname) if b else tx["title"]
    ctx = _ctx(request, base_lang, path, title, tx["desc"], [(tx["eyebrow"], ROOT + "business-plan/")] + ([(bname, path)] if b else []))
    q = "" if lang == "en" else f"?lang={lang}"
    ctx.update({
        "lang": lang, "canonical": "https://sahyogsetu.in" + path + q, "T": tx, "title": title, "desc": tx["desc"],
        "lang_links": [{"code": c, "label": T["lang_" + c][0] if c == "en" else T["lang_" + c][1], "url": path + ("" if c == "en" else f"?lang={c}"), "on": c == lang} for c in LANGS],
        "businesses": [{"slug": x["slug"], "name": x[base_lang]["name"]} for x in BUSINESSES],
        "slug": slug or "", "sb": _stepbar(base_lang, "plan"),
        "preset": json.dumps(_from_business(b, lang) if b else {}, ensure_ascii=False),
        "presets_all": json.dumps({x["slug"]: _from_business(x, lang) for x in BUSINESSES}, ensure_ascii=False),
        "sample": json.dumps(SAMPLE[lang], ensure_ascii=False),
        "guides_url": ROOT + "business-guides/" + ("?lang=hi" if base_lang == "hi" else ""),
        "pdfs_url": "/entrepreneurship/business-plans-viewer/",
        "guide_url": ROOT + "business-plan-guide/" + q + ((("&" if q else "?") + "b=" + slug) if slug else ""),
        "report_url": ROOT + "project-report/" + (f"{slug}/" if slug else "") + ("?lang=hi" if base_lang == "hi" else ""),
        "rows_survey": range(1, 11), "rows_sched": range(1, 5), "rows_risk": range(1, 4),
        "periods": [tx["p1"], tx["p2"], tx["p3"], tx["p4"], tx["p5"]],
    })
    return render(request, "custom_admin/entrepreneurship/udyam/business_plan.html", ctx)


def business_plan_guide(request):
    """Must be read before the form (the form stays locked until "I have read the guide" sets ss_bp_guide_read)."""
    from .bplan_guide import G, UI
    from .udyam_views import ROOT, _ctx, _stepbar
    lang = _lang(request)
    i = LANGS.index(lang)
    ui = {k: v[i] for k, v in UI.items()}
    base_lang = "hi" if lang == "mr" else lang
    nxt = (request.GET.get("b") or "").strip()
    nxt = nxt if nxt in BY_SLUG else ""
    q = "" if lang == "en" else f"?lang={lang}"
    path = ROOT + "business-plan-guide/"
    secs = [{"id": sid, "title": d[lang][0], "intro": d[lang][1], "points": d[lang][2], "table": (t[lang] if t else None)} for sid, d, t in G]
    faq = {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": s["title"], "acceptedAnswer": {"@type": "Answer",
            "text": " ".join([s["intro"]] + s["points"]).strip()}} for s in secs if s["intro"] or s["points"]][:8]}
    ctx = _ctx(request, base_lang, path, ui["title"], ui["desc"], [(T["eyebrow"][i], ROOT + "business-plan/"), (ui["eyebrow"], path)], [faq])
    ctx.update({"lang": lang, "canonical": "https://sahyogsetu.in" + path + q, "U": ui, "title": ui["title"], "desc": ui["desc"], "secs": secs,
                "lang_links": [{"code": c, "label": ("English" if c == "en" else T["lang_" + c][1]), "url": path + ("" if c == "en" else f"?lang={c}") + (("&" if c != "en" else "?") + "b=" + nxt if nxt else ""), "on": c == lang} for c in LANGS],
                "form_url": ROOT + "business-plan/" + (f"{nxt}/" if nxt else "") + q, "sb": _stepbar(base_lang, "plan")})
    return render(request, "custom_admin/entrepreneurship/udyam/business_plan_guide.html", ctx)

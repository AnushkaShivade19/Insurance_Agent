"""Fixed sentences that must work even when the language model does not.

Have a native speaker check these before launch.
"""

GREETING = {
    "en": "Namaste! I am BimaSakhi. I can suggest a policy, answer questions, or help you make a claim. How can I help?",
    "hi": "नमस्ते! मैं बीमासखी हूँ। मैं पॉलिसी सुझा सकती हूँ, सवालों के जवाब दे सकती हूँ या क्लेम करने में मदद कर सकती हूँ। बताइए, क्या मदद चाहिए?",
    "mr": "नमस्ते! मी बीमासखी आहे. मी पॉलिसी सुचवू शकते, प्रश्नांची उत्तरे देऊ शकते किंवा क्लेम करण्यास मदत करू शकते. सांगा, काय मदत हवी?",
    "gu": "નમસ્તે! હું બીમાસખી છું. હું પોલિસી સૂચવી શકું, પ્રશ્નોના જવાબ આપી શકું અથવા ક્લેમમાં મદદ કરી શકું. કહો, શું મદદ કરું?",
    "bn": "নমস্কার! আমি বীমাসখী। আমি পলিসি বেছে দিতে, প্রশ্নের উত্তর দিতে বা ক্লেম করতে সাহায্য করতে পারি। বলুন, কী সাহায্য চান?",
    "ta": "வணக்கம்! நான் பீமாசகி. பாலிசி பரிந்துரைக்க, கேள்விகளுக்கு பதில் சொல்ல, கிளைம் செய்ய உதவுவேன். என்ன உதவி வேண்டும்?",
    "te": "నమస్తే! నేను బీమాసఖిని. పాలసీ సూచించగలను, ప్రశ్నలకు జవాబు చెప్పగలను, క్లెయిమ్ చేయడంలో సహాయం చేయగలను. ఏమి సహాయం కావాలి?",
    "kn": "ನಮಸ್ತೆ! ನಾನು ಬೀಮಾಸಖಿ. ಪಾಲಿಸಿ ಸೂಚಿಸಲು, ಪ್ರಶ್ನೆಗಳಿಗೆ ಉತ್ತರಿಸಲು ಅಥವಾ ಕ್ಲೈಮ್ ಮಾಡಲು ಸಹಾಯ ಮಾಡುತ್ತೇನೆ. ಏನು ಸಹಾಯ ಬೇಕು?",
    "ml": "നമസ്തേ! ഞാൻ ബീമാസഖി. പോളിസി നിർദേശിക്കാനും ചോദ്യങ്ങൾക്ക് ഉത്തരം നൽകാനും ക്ലെയിം ചെയ്യാനും സഹായിക്കാം. എന്ത് സഹായമാണ് വേണ്ടത്?",
    "pa": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ! ਮੈਂ ਬੀਮਾਸਖੀ ਹਾਂ। ਮੈਂ ਪਾਲਿਸੀ ਸੁਝਾ ਸਕਦੀ ਹਾਂ, ਸਵਾਲਾਂ ਦੇ ਜਵਾਬ ਦੇ ਸਕਦੀ ਹਾਂ ਜਾਂ ਕਲੇਮ ਵਿੱਚ ਮਦਦ ਕਰ ਸਕਦੀ ਹਾਂ। ਦੱਸੋ, ਕੀ ਮਦਦ ਚਾਹੀਦੀ ਹੈ?",
    "od": "ନମସ୍କାର! ମୁଁ ବୀମାସଖୀ। ମୁଁ ପଲିସି ବାଛିବା, ପ୍ରଶ୍ନର ଉତ୍ତର ଦେବା କିମ୍ବା କ୍ଲେମ କରିବାରେ ସାହାଯ୍ୟ କରିପାରିବି। କୁହନ୍ତୁ, କି ସାହାଯ୍ୟ ଦରକାର?",
}

OUT_OF_SCOPE = {
    "en": "I can only help with insurance. Ask me about a policy, a claim or a local agent.",
    "hi": "मैं केवल बीमा में मदद कर सकती हूँ। पॉलिसी, क्लेम या एजेंट के बारे में पूछिए।",
    "mr": "मी फक्त विम्याबाबत मदत करू शकते. पॉलिसी, क्लेम किंवा एजंटबद्दल विचारा.",
    "gu": "હું ફક્ત વીમામાં મદદ કરી શકું છું. પોલિસી, ક્લેમ કે એજન્ટ વિશે પૂછો.",
    "bn": "আমি শুধু বীমা নিয়ে সাহায্য করতে পারি। পলিসি, ক্লেম বা এজেন্ট সম্পর্কে জিজ্ঞাসা করুন।",
    "ta": "காப்பீடு பற்றி மட்டுமே என்னால் உதவ முடியும். பாலிசி, கிளைம் அல்லது முகவர் பற்றி கேளுங்கள்.",
    "te": "నేను బీమా విషయంలో మాత్రమే సహాయం చేయగలను. పాలసీ, క్లెయిమ్ లేదా ఏజెంట్ గురించి అడగండి.",
    "kn": "ನಾನು ವಿಮೆಯ ಬಗ್ಗೆ ಮಾತ್ರ ಸಹಾಯ ಮಾಡಬಲ್ಲೆ. ಪಾಲಿಸಿ, ಕ್ಲೈಮ್ ಅಥವಾ ಏಜೆಂಟ್ ಬಗ್ಗೆ ಕೇಳಿ.",
    "ml": "ഇൻഷുറൻസ് കാര്യങ്ങളിൽ മാത്രമേ എനിക്ക് സഹായിക്കാനാകൂ. പോളിസി, ക്ലെയിം അല്ലെങ്കിൽ ഏജന്റിനെ കുറിച്ച് ചോദിക്കൂ.",
    "pa": "ਮੈਂ ਸਿਰਫ਼ ਬੀਮੇ ਵਿੱਚ ਮਦਦ ਕਰ ਸਕਦੀ ਹਾਂ। ਪਾਲਿਸੀ, ਕਲੇਮ ਜਾਂ ਏਜੰਟ ਬਾਰੇ ਪੁੱਛੋ।",
    "od": "ମୁଁ କେବଳ ବୀମା ବିଷୟରେ ସାହାଯ୍ୟ କରିପାରିବି। ପଲିସି, କ୍ଲେମ କିମ୍ବା ଏଜେଣ୍ଟ ବିଷୟରେ ପଚାରନ୍ତୁ।",
}

BUSY = {
    "en": "I am having trouble answering fully right now. Here is what I can show you. Please try again in a minute.",
    "hi": "अभी मुझे पूरा जवाब देने में दिक्कत हो रही है। जो जानकारी मिली, वह नीचे है। एक मिनट बाद फिर कोशिश कीजिए।",
    "mr": "सध्या पूर्ण उत्तर देण्यात अडचण येत आहे. मिळालेली माहिती खाली आहे. एका मिनिटाने पुन्हा प्रयत्न करा.",
    "gu": "અત્યારે પૂરો જવાબ આપવામાં મુશ્કેલી છે. એક મિનિટ પછી ફરી પ્રયત્ન કરો.",
    "bn": "এখন পুরো উত্তর দিতে সমস্যা হচ্ছে। এক মিনিট পরে আবার চেষ্টা করুন।",
    "ta": "இப்போது முழு பதில் தர முடியவில்லை. ஒரு நிமிடம் கழித்து மீண்டும் முயற்சிக்கவும்.",
    "te": "ప్రస్తుతం పూర్తి జవాబు ఇవ్వలేకపోతున్నాను. ఒక నిమిషం తర్వాత మళ్లీ ప్రయత్నించండి.",
    "kn": "ಈಗ ಪೂರ್ಣ ಉತ್ತರ ನೀಡಲು ಆಗುತ್ತಿಲ್ಲ. ಒಂದು ನಿಮಿಷದ ನಂತರ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.",
    "ml": "ഇപ്പോൾ പൂർണ്ണമായി ഉത്തരം നൽകാനാകുന്നില്ല. ഒരു മിനിറ്റിനു ശേഷം വീണ്ടും ശ്രമിക്കുക.",
    "pa": "ਇਸ ਵੇਲੇ ਪੂਰਾ ਜਵਾਬ ਦੇਣ ਵਿੱਚ ਦਿੱਕਤ ਹੈ। ਇੱਕ ਮਿੰਟ ਬਾਅਦ ਫਿਰ ਕੋਸ਼ਿਸ਼ ਕਰੋ।",
    "od": "ବର୍ତ୍ତମାନ ପୂରା ଉତ୍ତର ଦେବାରେ ଅସୁବିଧା ହେଉଛି। ଏକ ମିନିଟ ପରେ ପୁଣି ଚେଷ୍ଟା କରନ୍ତୁ।",
}

# Said when a message tries to change Sakhi's rules or read hidden instructions (guardrails.check_input).
GUARDED = {
    "en": "I can't do that. I am here to help with insurance: ask me about a policy, a claim or a scheme.",
    "hi": "मैं ऐसा नहीं कर सकती। मैं बीमा में मदद के लिए हूँ: पॉलिसी, क्लेम या योजना के बारे में पूछिए।",
    "mr": "मला हे करता येणार नाही. मी विम्याबाबत मदतीसाठी आहे: पॉलिसी, क्लेम किंवा योजनेबद्दल विचारा.",
}

# Added to an answer when the message held an Aadhaar, PAN, card or bank number, which was removed before anything saw it.
PII_NOTE = {
    "en": "For your safety I removed the Aadhaar, PAN, card or bank number you typed. Please never share it in chat.",
    "hi": "आपकी सुरक्षा के लिए मैंने आपका आधार, पैन, कार्ड या बैंक नंबर हटा दिया। कृपया इसे चैट में कभी न लिखें।",
    "mr": "तुमच्या सुरक्षिततेसाठी मी तुमचा आधार, पॅन, कार्ड किंवा बँक क्रमांक काढून टाकला. कृपया तो चॅटमध्ये कधीही लिहू नका.",
}

SUGGESTIONS = {
    "en": ["Find a policy for me", "I want to make a claim", "Check my claim", "Talk to an agent"],
    "hi": ["मेरे लिए पॉलिसी बताइए", "मुझे क्लेम करना है", "मेरे क्लेम की स्थिति", "एजेंट से बात करनी है"],
    "mr": ["माझ्यासाठी पॉलिसी सुचवा", "मला क्लेम करायचा आहे", "माझ्या क्लेमची स्थिती", "एजंटशी बोलायचे आहे"],
}


def say(table, language):
    return table.get(language) or table["en"]


# Next questions to tap, by what was just discussed.
FOLLOW_UPS = {
    "en": {
        "INFO": ["What is not covered?", "How do I make a claim?", "Which plan suits me?"],
        "RECOMMEND": ["Why this plan?", "What is not covered?", "Talk to an agent"],
        "POLICY": ["When does my policy end?", "How do I make a claim?", "What is not covered?"],
        "CLAIM": ["What documents do I need?", "Can my claim be paid?", "How long does it take?"],
        "CLAIM_STATUS": ["What happens next?", "Talk to an agent"],
        "GENERAL": ["Which plan suits me?", "How do I make a claim?"],
    },
    "hi": {
        "INFO": ["क्या शामिल नहीं है?", "क्लेम कैसे करें?", "मेरे लिए कौन सी पॉलिसी ठीक है?"],
        "RECOMMEND": ["यही पॉलिसी क्यों?", "क्या शामिल नहीं है?", "एजेंट से बात करनी है"],
        "POLICY": ["मेरी पॉलिसी कब खत्म होगी?", "क्लेम कैसे करें?", "क्या शामिल नहीं है?"],
        "CLAIM": ["कौन से कागज़ चाहिए?", "क्या मेरा क्लेम मिल सकता है?", "कितना समय लगेगा?"],
        "CLAIM_STATUS": ["अब आगे क्या होगा?", "एजेंट से बात करनी है"],
        "GENERAL": ["मेरे लिए कौन सी पॉलिसी ठीक है?", "क्लेम कैसे करें?"],
    },
    "mr": {
        "INFO": ["काय समाविष्ट नाही?", "क्लेम कसा करायचा?", "माझ्यासाठी कोणती पॉलिसी योग्य?"],
        "RECOMMEND": ["हीच पॉलिसी का?", "काय समाविष्ट नाही?", "एजंटशी बोलायचे आहे"],
        "POLICY": ["माझी पॉलिसी कधी संपते?", "क्लेम कसा करायचा?", "काय समाविष्ट नाही?"],
        "CLAIM": ["कोणती कागदपत्रे लागतील?", "माझा क्लेम मिळू शकतो का?", "किती वेळ लागेल?"],
        "CLAIM_STATUS": ["आता पुढे काय होईल?", "एजंटशी बोलायचे आहे"],
        "GENERAL": ["माझ्यासाठी कोणती पॉलिसी योग्य?", "क्लेम कसा करायचा?"],
    },
}


def _add_translations():
    """Machine translations fill the languages the tables above leave out."""
    from core import locales
    from core.languages import LANGUAGES

    for code in LANGUAGES:
        found = locales.chat(code)
        for name, table in (("GREETING", GREETING), ("OUT_OF_SCOPE", OUT_OF_SCOPE), ("BUSY", BUSY),
                            ("GUARDED", GUARDED), ("PII_NOTE", PII_NOTE),
                            ("SUGGESTIONS", SUGGESTIONS), ("FOLLOW_UPS", FOLLOW_UPS)):
            if found.get(name):
                table.setdefault(code, found[name])


_add_translations()


def next_questions(intent, language):
    if intent in ("GREETING", "OUT_OF_SCOPE", ""):
        return SUGGESTIONS.get(language, SUGGESTIONS["en"])
    return FOLLOW_UPS.get(language, {}).get(intent, [])

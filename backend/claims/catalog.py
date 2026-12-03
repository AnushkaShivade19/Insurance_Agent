"""Starting claim process and document lists. Staff edit the live copy in the admin.

General guidance only: have the insurer confirm each list before launch.
Each document: (code, name, help, mandatory, Hindi, Marathi)
"""

ID_PROOF = ("id-proof", "Identity proof", "Aadhaar, voter ID or driving licence", True, "पहचान पत्र", "ओळखपत्र")
BANK = ("bank-details", "Bank passbook or cancelled cheque", "First page showing name and account number", True,
        "बैंक पासबुक या रद्द चेक", "बँक पासबुक किंवा रद्द केलेला चेक")

CLAIM_CATALOG = {
    "HEALTH": {
        "steps": [
            "Tell us about the hospital stay as soon as you can, ideally within 24 hours of admission.",
            "For cashless treatment, show your policy at the hospital insurance desk and ask for pre-approval.",
            "If you paid yourself, collect the discharge summary, final bill, reports and receipts.",
            "Upload the documents here and submit the claim.",
            "We check the papers and may ask for more. Then we tell you the decision and the amount.",
        ],
        "documents": [
            ID_PROOF,
            ("discharge-summary", "Hospital discharge summary", "Signed by the hospital", True,
             "अस्पताल का डिस्चार्ज सारांश", "रुग्णालयाचा डिस्चार्ज सारांश"),
            ("hospital-bills", "Hospital bills and receipts", "Final bill and payment receipts", True,
             "अस्पताल के बिल और रसीदें", "रुग्णालयाची बिले आणि पावत्या"),
            ("medical-reports", "Test reports and prescriptions", "If you have them", False,
             "जांच रिपोर्ट और पर्चे", "तपासणी अहवाल आणि प्रिस्क्रिप्शन"),
            BANK,
        ],
    },
    "LIFE": {
        "steps": [
            "The nominee informs us about the death and keeps the policy number ready.",
            "Get the death certificate from the local authority.",
            "Upload the nominee's identity proof, bank details and the death certificate.",
            "Submit the claim. For an accident we may also need police and post-mortem papers.",
            "We verify the documents and pay the nominee's bank account after approval.",
        ],
        "documents": [
            ("death-certificate", "Death certificate", "Issued by the municipality or gram panchayat", True,
             "मृत्यु प्रमाण पत्र", "मृत्यू प्रमाणपत्र"),
            ("nominee-id", "Nominee identity proof", "Aadhaar, voter ID or driving licence", True,
             "नामांकित व्यक्ति का पहचान पत्र", "नामनिर्देशित व्यक्तीचे ओळखपत्र"),
            BANK,
            ("police-report", "FIR and post-mortem report", "Only for accidental or unnatural death", False,
             "एफआईआर और पोस्टमार्टम रिपोर्ट", "एफआयआर आणि शवविच्छेदन अहवाल"),
        ],
    },
    "VEHICLE": {
        "steps": [
            "Make sure everyone is safe. Take photos of the vehicle and the place.",
            "For theft, injury or damage to others, file an FIR at the nearest police station.",
            "Tell us quickly, and do not repair the vehicle before it is inspected.",
            "Upload the RC, driving licence, photos and repair estimate, then submit the claim.",
            "A surveyor inspects the damage. We tell you the approved amount.",
        ],
        "documents": [
            ID_PROOF,
            ("rc-book", "Vehicle RC", "Registration certificate", True, "वाहन आरसी", "वाहनाचे आरसी"),
            ("driving-licence", "Driving licence", "Of the person who was driving", True,
             "ड्राइविंग लाइसेंस", "वाहन चालक परवाना"),
            ("damage-photos", "Photos of the damage", "Clear photos showing the number plate", True,
             "नुकसान की तस्वीरें", "नुकसानीचे फोटो"),
            ("repair-estimate", "Repair estimate or bill", "From the garage", False,
             "मरम्मत का अनुमान या बिल", "दुरुस्तीचा अंदाज किंवा बिल"),
            ("fir", "FIR copy", "Needed for theft, injury or damage to others", False, "एफआईआर की प्रति", "एफआयआरची प्रत"),
            BANK,
        ],
    },
    "CROP": {
        "steps": [
            "Report the loss within 72 hours, with the survey number, crop and cause of loss.",
            "Take photos of the damaged field, with nearby landmarks if possible.",
            "Keep your land record, sowing certificate and bank passbook ready.",
            "Upload the documents here and submit the claim.",
            "An officer may visit the field. After the loss is assessed, the money goes to your bank account.",
        ],
        "documents": [
            ID_PROOF,
            ("land-record", "Land record", "7/12 extract, khasra or tenancy agreement", True,
             "भूमि अभिलेख (7/12, खसरा)", "जमीन नोंद (७/१२ उतारा)"),
            ("sowing-certificate", "Sowing certificate", "From the talathi, patwari or gram panchayat", True,
             "बुवाई प्रमाण पत्र", "पेरणी प्रमाणपत्र"),
            ("crop-photos", "Photos of the damaged crop", "Taken in the field, as soon as possible", True,
             "खराब फसल की तस्वीरें", "खराब झालेल्या पिकाचे फोटो"),
            BANK,
        ],
    },
    "LIVESTOCK": {
        "steps": [
            "Tell us at once, and do not remove the ear tag.",
            "Call a government or registered vet to examine the animal.",
            "Take photos of the animal that show the ear tag.",
            "Upload the vet's certificate, photos and your papers, then submit the claim.",
            "We verify the ear tag and report, then tell you the decision.",
        ],
        "documents": [
            ID_PROOF,
            ("vet-certificate", "Vet's death or treatment certificate", "From a government or registered vet", True,
             "पशु चिकित्सक का प्रमाण पत्र", "पशुवैद्यकाचे प्रमाणपत्र"),
            ("ear-tag-photo", "Photo showing the ear tag", "The tag number must be readable", True,
             "कान के टैग की तस्वीर", "कानातील टॅगचा फोटो"),
            ("post-mortem", "Post-mortem report", "If the vet made one", False, "पोस्टमार्टम रिपोर्ट", "शवविच्छेदन अहवाल"),
            BANK,
        ],
    },
    "PROPERTY": {
        "steps": [
            "Keep people safe first, then take photos or a video of the damage.",
            "For fire or theft, inform the fire brigade or police and get a report.",
            "Tell us quickly and keep damaged items for inspection.",
            "Upload photos, ownership proof and the repair estimate, then submit the claim.",
            "A surveyor may visit. We tell you the approved amount after that.",
        ],
        "documents": [
            ID_PROOF,
            ("ownership-proof", "Proof of ownership or tenancy", "Property tax receipt, deed or rent agreement", True,
             "स्वामित्व या किराये का प्रमाण", "मालकी किंवा भाड्याचा पुरावा"),
            ("damage-photos", "Photos of the damage", "Wide and close photos", True,
             "नुकसान की तस्वीरें", "नुकसानीचे फोटो"),
            ("authority-report", "Fire brigade or police report", "Needed for fire or theft", False,
             "अग्निशमन या पुलिस रिपोर्ट", "अग्निशमन किंवा पोलीस अहवाल"),
            ("repair-estimate", "Repair estimate", "From a contractor", False, "मरम्मत का अनुमान", "दुरुस्तीचा अंदाज"),
            BANK,
        ],
    },
}

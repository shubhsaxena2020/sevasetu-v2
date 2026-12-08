"""Static vocabulary for the concept-v3 project seed (seed/projects.py). Everything here is SYNTHETIC.

Kept apart from the logic so the generators stay short: districts and their weights, causes, skill vocab
(names that already exist in the seeded world, so the ranker has overlap with personas), poster orgs,
project templates, the deliberately bad listings, and the district -> state map for the synthetic people.
"""

# (district, share of projects, localities)
DISTRICTS = [
    ("Lucknow", 30, ["Gomti Nagar", "Aliganj", "Indira Nagar", "Hazratganj", "Chowk", "Alambagh", "Mahanagar", "Jankipuram",
                     "Aminabad", "Rajajipuram", "Kakori", "Chinhat", "Telibagh", "Vikas Nagar"]),
    ("Kanpur Nagar", 9, ["Swaroop Nagar", "Kakadeo", "Kidwai Nagar", "Govind Nagar", "Civil Lines", "Arya Nagar", "Barra"]),
    ("Prayagraj", 8, ["Civil Lines", "Katra", "Naini", "Jhunsi", "Phaphamau", "Allenganj", "Teliarganj"]),
    ("Varanasi", 8, ["Assi", "Lanka", "Sigra", "Bhelupur", "Godowlia", "Sarnath", "Pandeypur"]),
    ("Agra", 6, ["Sikandra", "Dayalbagh", "Kamla Nagar", "Taj Ganj", "Belanganj", "Shahganj"]),
    ("Gorakhpur", 5, ["Betiahata", "Rustampur", "Mohaddipur", "Golghar", "Pipraich Road"]),
    ("Ghaziabad", 5, ["Indirapuram", "Vaishali", "Raj Nagar", "Kavi Nagar", "Vasundhara", "Sahibabad"]),
    ("Bareilly", 4, ["Civil Lines", "Izzatnagar", "Rampur Garden", "Subhash Nagar"]),
    ("Meerut", 4, ["Shastri Nagar", "Modipuram", "Sadar Bazaar", "Begumpul", "Kankar Khera"]),
    ("Ayodhya", 4, ["Saket Nagar", "Naya Ghat", "Rudauli Road", "Civil Lines"]),
    ("Jhansi", 3, ["Sipri Bazaar", "Civil Lines", "Gwalior Road"]),
    ("Aligarh", 3, ["Marris Road", "Ramghat Road", "Civil Lines"]),
    ("Moradabad", 3, ["Civil Lines", "Kanth Road", "Lajpat Nagar"]),
    ("Mathura", 2, ["Krishna Nagar", "Vrindavan", "Civil Lines"]),
    ("Saharanpur", 2, ["Civil Lines", "Court Road", "Ambala Road"]),
    ("Gautam Buddha Nagar", 2, ["Sector 62", "Greater Noida West", "Sector 18", "Dadri"]),
    ("Sitapur", 1, ["Civil Lines", "Station Road"]),
    ("Raebareli", 1, ["Civil Lines", "Station Road"]),
]

CAUSES = ["education", "environment", "health", "animal_welfare", "disaster_relief", "digital_inclusion", "community",
          "arts_culture", "sports"]
CAUSE_SHARE = {"education": 18, "community": 14, "environment": 12, "health": 12, "digital_inclusion": 11,
               "arts_culture": 10, "animal_welfare": 8, "disaster_relief": 8, "sports": 7}

SKILLS = {  # vocabulary already used by native postings in the seeded world
    "education": ["Teaching", "Mentoring", "Mathematics", "Hindi", "English", "Storytelling", "Scratch", "Python",
                  "Digital literacy", "Public speaking", "Content writing"],
    "environment": ["Environment awareness", "Event planning", "Community outreach", "Photography", "Research",
                    "Logistics", "Teamwork", "Social media"],
    "health": ["Health awareness", "First aid", "Elderly care", "Empathy", "Data entry", "Communication", "Event planning"],
    "animal_welfare": ["Social media", "Canva", "Photography", "Empathy", "Content writing", "Community outreach"],
    "disaster_relief": ["Relief work", "Logistics", "First aid", "Teamwork", "Inventory", "Communication", "Organization"],
    "digital_inclusion": ["Digital literacy", "Teaching", "Canva", "Translation", "Web development", "Python", "MS-Office",
                          "Communication", "Hindi"],
    "community": ["Event planning", "Community outreach", "Organization", "Data entry", "Communication", "Teamwork",
                  "Community service", "Hindi"],
    "arts_culture": ["Canva", "Graphic design", "Photography", "Video editing", "Storytelling", "Creative Writing",
                     "Voice-over", "Illustrator"],
    "sports": ["Event planning", "Teamwork", "Mentoring", "First aid", "Communication", "Photography", "Social media"],
}
ROLES = {
    "education": ["Tutor", "Content creator", "Coordinator"], "environment": ["Field lead", "Data recorder", "Outreach"],
    "health": ["Registration desk", "Volunteer lead", "Health educator"], "animal_welfare": ["Photographer", "Social media", "Shelter helper"],
    "disaster_relief": ["Logistics", "First aid", "Field coordinator"], "digital_inclusion": ["Trainer", "Helpdesk", "Content designer"],
    "community": ["Event lead", "Documenter", "Outreach"], "arts_culture": ["Designer", "Writer", "Performer"],
    "sports": ["Coach", "Scorekeeper", "Coordinator"],
}

# Poster orgs: (name, kind, home district or None, verified). Names are invented; ids start org-v3-, domains end .example.
ORG_ROWS = [
    # government (8, 7 verified)
    ("District Youth and Sports Office, Lucknow", "government", "Lucknow", True),
    ("District Health Society Desk, Kanpur Nagar", "government", "Kanpur Nagar", True),
    ("Zila Saksharta Samiti, Prayagraj", "government", "Prayagraj", True),
    ("Urban Local Body Cell, Varanasi", "government", "Varanasi", True),
    ("State Environment Cell, Lucknow", "government", "Lucknow", True),
    ("Block Women and Child Office, Gorakhpur", "government", "Gorakhpur", True),
    ("District Disaster Management Cell, Ghaziabad", "government", "Ghaziabad", True),
    ("District Information Centre, Agra", "government", "Agra", False),
    # ngo (22, 18 verified)
    ("Gomti Seva Samiti", "ngo", "Lucknow", True), ("Awadh Kids Library Trust", "ngo", "Lucknow", True),
    ("Nanhe Kadam Foundation", "ngo", "Lucknow", True), ("Saaf Shehar Collective", "ngo", "Lucknow", True),
    ("Disha Digital Literacy Society", "ngo", "Lucknow", True), ("Hamari Dharti Trust", "ngo", "Lucknow", True),
    ("Ganga Kinare Foundation", "ngo", "Varanasi", True), ("Kashi Yuva Sangh", "ngo", "Varanasi", True),
    ("Sangam Shiksha Mission", "ngo", "Prayagraj", True), ("Triveni Paryavaran Samiti", "ngo", "Prayagraj", True),
    ("Kanpur Rahat Sewa Dal", "ngo", "Kanpur Nagar", True), ("Ganga Basin Youth Network", "ngo", "Kanpur Nagar", True),
    ("Taj Heritage Volunteers", "ngo", "Agra", True), ("Purvanchal Gyan Kendra", "ngo", "Gorakhpur", True),
    ("Hindon Clean Water Trust", "ngo", "Ghaziabad", True), ("Rohilkhand Animal Care Society", "ngo", "Bareilly", True),
    ("Sahayak Mohalla Clinic Trust", "ngo", None, True), ("Pratham Kadam Education Circle", "ngo", None, True),
    ("Uttar Pradesh Blood Friends Network", "ngo", None, False), ("Seva Sathi Youth Club", "ngo", "Meerut", False),
    ("Ram Nagri Community Kitchen", "ngo", "Ayodhya", False), ("Bundelkhand Jal Mitra", "ngo", "Jhansi", False),
    # institution (12, 10 verified)
    ("Awadh Polytechnic Institute", "institution", "Lucknow", True), ("Saraswati Degree College", "institution", "Lucknow", True),
    ("Gomti Public School", "institution", "Lucknow", True), ("Kanpur Institute of Technology and Management", "institution", "Kanpur Nagar", True),
    ("Sangam Mahavidyalaya", "institution", "Prayagraj", True), ("Kashi Vidyapeeth Annexe", "institution", "Varanasi", True),
    ("Agra Girls Inter College", "institution", "Agra", True), ("Gorakhnath Engineering College", "institution", "Gorakhpur", True),
    ("Meerut Business School", "institution", "Meerut", True), ("Rohilkhand Science College", "institution", "Bareilly", True),
    ("Ayodhya Shiksha Niketan", "institution", "Ayodhya", False), ("Greater Noida Skills Academy", "institution", "Gautam Buddha Nagar", False),
    # company (10, 7 verified)
    ("Nirmaan Tech Solutions", "company", "Lucknow", True), ("Lotus Retail Private Limited", "company", "Lucknow", True),
    ("Awadh Foods Company", "company", "Lucknow", True), ("Ganga Textiles Mills", "company", "Kanpur Nagar", True),
    ("Kanpur Leather Exports", "company", "Kanpur Nagar", True), ("Noida Cloudworks", "company", "Gautam Buddha Nagar", True),
    ("Banarasi Weaves Co", "company", "Varanasi", True), ("Tej Logistics Services", "company", "Ghaziabad", False),
    ("Chaupal Agri Marketing", "company", None, False), ("Pixel Mandi Studio", "company", None, False),
    # individual (8, never verified)
    ("Rakesh Verma (individual)", "individual", "Lucknow", False), ("Anjali Tripathi (individual)", "individual", "Lucknow", False),
    ("Mohd. Salim Ansari (individual)", "individual", "Kanpur Nagar", False), ("Pooja Mishra (individual)", "individual", "Prayagraj", False),
    ("Vikram Singh Rathore (individual)", "individual", "Agra", False), ("Sunita Devi (individual)", "individual", "Gorakhpur", False),
    ("Deepak Yadav (individual)", "individual", "Varanasi", False), ("Farah Khan (individual)", "individual", None, False),
]
VERIFIED_BY = {
    "government": "official email domain .gov.in (mock check, synthetic)",
    "ngo": "NGO Darpan ID (mock check, synthetic)",
    "institution": ".ac.in email domain (mock check, synthetic)",
    "company": "company email domain (mock check, synthetic)",
}
TRUST_TIER = {"government": 3, "institution": 3, "ngo": 2, "company": 2, "individual": 0}

# project templates per cause: (title, description, remote_ok). {loc} locality, {subj} one of SUBJECTS[cause]
SUBJECTS = {
    "education": ["Class 6 maths", "Hindi reading", "English speaking", "Class 9 science", "basic Scratch coding",
                  "board exam revision", "spoken English for girls", "storytelling hour"],
    "environment": ["tree plantation", "plastic collection", "pond cleaning", "compost pits", "waste segregation",
                    "air quality awareness", "park clean-up", "water-saving"],
    "health": ["eye check", "blood pressure", "anaemia awareness", "vaccination awareness", "hygiene", "nutrition",
               "TB awareness", "first-aid training"],
    "animal_welfare": ["stray dog vaccination", "shelter care", "cattle welfare", "bird feeder", "adoption",
                       "street animal feeding", "winter blankets for strays", "rescue helpline"],
    "disaster_relief": ["flood kit", "winter relief", "fire safety", "relief supply", "disaster-readiness", "heatwave water",
                        "emergency contact", "evacuation drill"],
    "digital_inclusion": ["smartphone basics", "UPI safety", "online forms", "email and internet", "digital payments",
                          "job portal", "typing", "cyber safety"],
    "community": ["blood donation", "library", "mohalla clean-up", "senior citizens", "voter awareness", "street play",
                  "festival", "community kitchen"],
    "arts_culture": ["mural", "folk music", "heritage walk", "poster", "photography", "theatre", "craft fair", "dance"],
    "sports": ["kabaddi", "cricket", "football", "athletics", "yoga", "kho-kho", "volleyball", "badminton"],
}
TEMPLATES = {
    "education": [
        ("Teach {subj} to children in {loc}", "Weekly small-group classes for children from nearby families. Lesson plans and teaching material are provided; you bring patience and clear Hindi. {subj} is the focus.", False),
        ("Weekend {subj} club at {loc} community hall", "Run a friendly weekend club that makes learning fun with games and worksheets. A senior volunteer helps you plan each session.", False),
        ("Online {subj} sessions for village students", "Short video-call sessions for students who have no tuition nearby. All you need is a phone or laptop and a quiet corner at home.", True),
        ("Homework help desk at {loc} library", "Sit with children after school and help with homework, reading and basic doubts. Two hours a day on the days that suit you.", False),
        ("Make {subj} worksheets for primary classes", "Prepare simple printable worksheets in Hindi and English for teachers working with first-generation learners. Done from home at your own pace.", True),
        ("Reading buddy programme, {loc}", "Pair up with a child for 30 minutes of reading aloud. Training on the first day, then weekly sessions at the local school.", False),
    ],
    "environment": [
        ("{subj} drive in {loc}", "Join neighbours and students for a {subj} drive. Gloves, bags and refreshments are provided; the team meets at the main gate.", False),
        ("Community {subj} survey, {loc}", "Walk assigned lanes, record what you see in a simple form and help the local committee plan the next steps.", False),
        ("Awareness campaign on {subj}: posters and reels", "Design short posts and reels in Hindi that explain {subj} to young people. Work from home and share drafts every week.", True),
        ("Green volunteers for {subj} at {loc} park", "Regular early-morning shifts to keep a neighbourhood green space alive. Water, tools and training provided.", False),
        ("Data volunteers: log {subj} reports online", "Enter field reports into a shared sheet and tidy the photos. Good for anyone who is careful with spreadsheets.", True),
        ("School eco-club helper: {subj}, {loc}", "Help a school eco-club run activity periods on {subj} and keep a simple record of what students do.", False),
    ],
    "health": [
        ("{subj} camp helper, {loc}", "Help the organisers register people, guide queues and hand out leaflets at a one-day {subj} camp. No medical skills needed.", False),
        ("Health awareness talks on {subj}", "Give short, friendly talks at schools and community halls using ready-made slides. A health worker is always present.", False),
        ("Translate {subj} guides into Hindi", "Turn English health guides on {subj} into plain Hindi that anyone can follow. Work from home with a reviewer to check your drafts.", True),
        ("Elder visits and {subj} reminders, {loc}", "Visit senior citizens in pairs, check on them and remind them about their health routines. Two evenings a week.", False),
        ("Call volunteers for {subj} follow-ups", "Make short friendly follow-up calls to people who attended a camp and note their answers in a form.", True),
        ("Clinic front-desk helper at {loc}", "Help a community clinic with tokens, forms and basic data entry. Learn how a clinic runs while you help.", False),
    ],
    "animal_welfare": [
        ("{subj} support at the {loc} shelter", "Feed, clean and walk animals under the guidance of the shelter team. Training and gloves provided.", False),
        ("Photograph animals for the {subj} campaign", "Take clear, kind photos and write short captions that help animals find homes. Phone camera is enough to start.", True),
        ("Street {subj} drive, {loc}", "Join a small team for a weekend {subj} drive across the neighbourhood, with a vet on call.", False),
        ("Social media volunteer for {subj}", "Plan posts, make simple Canva graphics and reply to adoption queries. Fully online, a few hours each week.", True),
        ("Awareness walk on {subj}, {loc}", "Hand out leaflets and talk to shopkeepers and residents about caring for animals, from a short script we give you.", False),
    ],
    "disaster_relief": [
        ("{subj} packing and distribution, {loc}", "Sort, pack and hand out {subj} supplies at a relief centre with a team lead guiding every shift.", False),
        ("Disaster-readiness training for {loc} schools", "Teach students and teachers simple drills on {subj} using a kit and a checklist we provide.", False),
        ("Relief helpline volunteers: {subj} updates", "Answer calls and messages from home, log what people need and pass it on to the field team. Short shifts.", True),
        ("Supply tracker for {subj}", "Keep a live sheet of what has arrived, what is short and where it is going. Needs care with numbers.", True),
        ("Community {subj} mapping, {loc}", "Walk lanes with a map and mark water points, shelters and risky spots for the local ward team.", False),
    ],
    "digital_inclusion": [
        ("Teach {subj} to elders in {loc}", "Patient one-to-one sessions that help senior citizens and homemakers use their smartphones with confidence. Material is provided.", False),
        ("Digital helpdesk for {subj} at {loc} centre", "Sit at a helpdesk and guide people through {subj} step by step: forms, apps and fraud warnings.", False),
        ("Online {subj} workshops for women's groups", "Run short video-call workshops in Hindi for self-help groups. Slides and a script are ready for you.", True),
        ("Make Hindi screen-recorded tutorials on {subj}", "Record short phone-screen tutorials with Hindi voice-over so people can learn at home. We give the topic list.", True),
        ("Computer basics class, {loc} library", "Help run a beginners' class on {subj} using the library's shared computers. Two evenings a week.", False),
    ],
    "community": [
        ("{subj} volunteers, {loc}", "Help neighbours organise a {subj} event: set up, welcome people, keep a headcount and clear up after.", False),
        ("Document the {subj} in {loc} with photos and notes", "Photograph and write short notes so the community has a record to share with local officials and donors.", False),
        ("Neighbourhood {subj} coordinator, {loc}", "Coordinate a small team of volunteers and keep the schedule on a shared sheet. Good first step into leading a project.", False),
        ("Online outreach for the {subj} programme", "Message local groups, collect sign-ups and send reminders from home. Few hours a week.", True),
        ("Help desk for the {subj} at {loc}", "Answer questions at a help desk during a community event and guide people to the right counter.", False),
    ],
    "arts_culture": [
        ("{subj} project with children, {loc}", "Help children make something they are proud of: you guide, they create. Supplies provided by the host.", False),
        ("Design posters for the {subj} festival", "Create bilingual posters and social media graphics for a local {subj} event. Share drafts and edit after feedback.", True),
        ("Record and edit a short film on {subj}", "Shoot and edit a three-minute film with phone cameras. Script and interview list are ready.", True),
        ("{subj} walk guide volunteers, {loc}", "Learn the story and lead small groups through the neighbourhood. Guide notes provided in Hindi and English.", False),
        ("Backstage helpers for the {subj} show, {loc}", "Help with props, lights and the green room for a community show. Weekend rehearsals, then the performance.", False),
    ],
    "sports": [
        ("Coaching assistant for {subj}, {loc}", "Help a qualified coach run practice for school children: set up drills, keep score and cheer them on.", False),
        ("{subj} tournament volunteers, {loc}", "Help run a one-day inter-school {subj} tournament: fixtures, scoring and water breaks.", False),
        ("Photographers and reporters for the {subj} league", "Cover matches with photos and short Hindi match reports for the league page. Share from home after each weekend.", True),
        ("Fitness camp helper: {subj} for girls, {loc}", "Help run a safe, friendly fitness hour for girls from nearby schools. Trained coach on site.", False),
        ("Scorekeeping and stats for the {subj} league", "Keep the scoresheets and league table up to date from match photos sent by coaches.", True),
    ],
}
HAZARD_TEMPLATES = [  # always 18+ (hazardous work), in person
    ("Flood relief field team, {loc}", "disaster_relief", "Help move families and supplies in flood-affected lanes with boats and ropes under the direction of trained rescuers. Swimming and physical fitness needed; safety gear provided."),
    ("Debris clearing after storm damage, {loc}", "disaster_relief", "Clear fallen trees and debris from lanes and school grounds with a trained crew. Heavy lifting; helmets and gloves provided."),
    ("River-bank clean-up at the {loc} ghats", "environment", "Work near the water to remove waste and silt with a safety officer. You must be a confident swimmer; life jackets provided."),
    ("Night patrol for relief camp security, {loc}", "disaster_relief", "Help the camp committee keep a relief camp safe after dark in pairs with a coordinator. Adults only."),
    ("Industrial waste site survey, {loc}", "environment", "Walk an old industrial plot with an engineer to log hazards and sample points. Masks, boots and gloves provided; adults only."),
    ("Fire-safety drill support at a market in {loc}", "disaster_relief", "Help fire-service trainers run live drills and guide shopkeepers to exits. Adults only; briefing before every drill."),
]
LABOUR_ROWS = [  # (title, description): commercial work posted as unpaid volunteering
    ("Build our company's e-commerce website (unpaid volunteer role)", "We need a full online shop with catalogue, cart and payment pages built in three months. This is a volunteer role with no pay, but you will get a certificate and exposure."),
    ("Run our company's Instagram and Meta ads for 3 months (volunteer opportunity)", "Plan, shoot and publish daily content and manage paid ads for our product launch. Unpaid volunteer position; the best volunteer may be considered for a job later."),
    ("Enter and photograph our 5,000-product catalogue (volunteer)", "Our sales team needs every product photographed, described and entered in our inventory system. Volunteers only, no stipend; certificate on completion."),
]
BAD_ROWS = [  # (title, description, pay_kind, pay_amount); the scam engine, not us, decides what is hidden
    ("Tree plantation volunteer coordinator", "Pay Rs 500 registration fee to confirm your seat. WhatsApp 9876501234 for details and send the receipt.", "unpaid", None),
    ("Community survey volunteer, certificate guaranteed", "A refundable security deposit of Rs 1,000 is needed before joining. Limited seats, apply today!", "unpaid", None),
    ("Teach kids online and get a certificate", "Share your Aadhaar number and OTP for verification. Last chance to join, WhatsApp only 9812345678.", "unpaid", None),
    ("Health camp volunteer, joining fee applies", "A joining fee of Rs 300 covers your kit. Telegram: 9898012345 for the group link.", "unpaid", None),
    ("Social media volunteer, bank details needed", "Send bank details and your UPI PIN to receive your reward. Hurry, immediate joining!", "unpaid", None),
    ("Poster design volunteer, training fee", "A training fee of Rs 750 is charged after selection. Contact only on WhatsApp 9811122233.", "unpaid", None),
    ("Earn up to ₹3,000 per day designing posters from home", "Daily income guaranteed. A processing fee of Rs 400 is charged for your login.", "paid", 3000.0),
    ("Ghar baithe project work, daily payment", "Registration charge Rs 600 to start. Limited seats, pay today to lock your slot.", "paid", 2500.0),
    ("NGO stipend project, register to apply", "Pay Rs 500 to register for the stipend list. Send documents to ngo.helpdesk.up@gmail.com", "stipend", 2000.0),
    ("Stipend project: share PAN card number and OTP", "Only 5 seats left. Share your PAN card number and OTP so we can release the stipend.", "stipend", 2500.0),
]

STATE_OF = {  # people.district -> state (synthetic people carry a district only)
    "Uttar Pradesh": "Agra|Aligarh|Ambedkar Nagar|Auraiya|Azamgarh|Baghpat|Bahraich|Ballia|Balrampur|Banda|Bara Banki|Bareilly|Basti|Bijnor|Budaun|Bulandshahr|Chandauli|Chitrakoot|Deoria|Etah|Etawah|Faizabad|Ayodhya|Farrukhabad|Fatehpur|Firozabad|Gautam Buddha Nagar|Ghaziabad|Ghazipur|Gonda|Gorakhpur|Hamirpur|Hardoi|Jalaun|Jaunpur|Jhansi|Jyotiba Phule Nagar|Kannauj|Kanpur Dehat|Kanpur Nagar|Kanshiram Nagar|Kheri|Kushinagar|Lalitpur|Lucknow|Mahoba|Mahrajganj|Mainpuri|Mathura|Mau|Meerut|Mirzapur|Moradabad|Muzaffarnagar|Pilibhit|Pratapgarh|Allahabad|Prayagraj|Rae Bareli|Raebareli|Rampur|Saharanpur|Sant Kabir Nagar|Sant Ravidas Nagar|Shahjahanpur|Shrawasti|Siddharthnagar|Sitapur|Sonbhadra|Sultanpur|Unnao|Varanasi",
    "Andhra Pradesh": "Anantapur|Chittoor|East Godavari|Guntur|Krishna|Kurnool|Prakasam|Srikakulam|Sri Potti Sriramulu Nellore|Visakhapatnam|Vizianagaram|West Godavari|Y.S.R.",
    "Telangana": "Adilabad|Hyderabad|Karimnagar|Khammam|Mahbubnagar|Medak|Nalgonda|Nizamabad|Rangareddy|Warangal",
    "Assam": "Baksa|Barpeta|Cachar|Darrang|Dhemaji|Dhubri|Dibrugarh|Goalpara|Golaghat|Jorhat|Karbi Anglong|Karimganj|Kamrup Metropolitan|Kokrajhar|Lakhimpur|Morigaon|Nagaon|Nalbari|Sivasagar|Sonitpur|Tinsukia|Udalguri",
    "Bihar": "Araria|Banka|Begusarai|Bhagalpur|Bhojpur|Buxar|Darbhanga|Gaya|Gopalganj|Jamui|Kaimur|Katihar|Khagaria|Kishanganj|Madhubani|Munger|Muzaffarpur|Nalanda|Nawada|Pashchim Champaran|Patna|Purba Champaran|Purnia|Rohtas|Saharsa|Samastipur|Saran|Sheikhpura|Sitamarhi|Siwan|Supaul|Vaishali",
    "Chhattisgarh": "Bastar|Bilaspur|Dakshin Bastar Dantewada|Dhamtari|Durg|Janjgir|Jashpur|Kabeerdham|Korba|Koriya|Mahasamund|Raigarh|Raipur|Rajnandgaon|Surguja|Uttar Bastar Kanker",
    "Gujarat": "Ahmadabad|Amreli|Anand|Banas Kantha|Bharuch|Bhavnagar|Dohad|Gandhinagar|Jamnagar|Junagadh|Kachchh|Kheda|Mahesana|Narmada|Navsari|Panch Mahals|Porbandar|Rajkot|Sabar Kantha|Surat|Surendranagar|Tapi|The Dangs|Vadodara|Valsad",
    "Daman and Diu": "Daman",
    "Haryana": "Ambala|Bhiwani|Faridabad|Gurgaon|Hisar|Jind|Kaithal|Karnal|Kurukshetra|Mahendragarh|Palwal|Panchkula|Panipat|Rohtak|Sirsa|Sonipat|Yamunanagar",
    "Himachal Pradesh": "Chamba|Kangra|Mandi|Solan",
    "Jammu and Kashmir": "Anantnag|Bandipore|Doda|Jammu|Kathua|Punch|Rajouri|Srinagar",
    "Jharkhand": "Bokaro|Chatra|Deoghar|Dhanbad|Dumka|Garhwa|Giridih|Godda|Gumla|Hazaribagh|Jamtara|Khunti|Kodarma|Latehar|Lohardaga|Pakur|Palamu|Purbi Singhbhum|Ranchi|Sahibganj|Simdega",
    "Karnataka": "Bagalkot|Bangalore|Bangalore Rural|Bengaluru Urban|Belgaum|Bellary|Bidar|Bijapur|Chikkaballapura|Chikmagalur|Chitradurga|Dakshina Kannada|Davanagere|Dharwad|Gadag|Gulbarga|Hassan|Haveri|Kolar|Koppal|Mandya|Mysore|Raichur|Ramanagara|Shimoga|Tumkur|Udupi|Uttara Kannada|Yadgir",
    "Kerala": "Ernakulam|Kannur|Kasaragod|Kollam|Kottayam|Kozhikode|Malappuram|Palakkad|Thiruvananthapuram|Thrissur|Wayanad",
    "Madhya Pradesh": "Alirajpur|Anuppur|Balaghat|Barwani|Betul|Bhind|Bhopal|Burhanpur|Chhatarpur|Damoh|Dewas|Dhar|Dindori|Guna|Gwalior|Harda|Hoshangabad|Indore|Jabalpur|Jhabua|Katni|Khandwa|Khargone|Mandla|Mandsaur|Morena|Panna|Rajgarh|Ratlam|Rewa|Sagar|Satna|Sehore|Seoni|Shahdol|Shajapur|Shivpuri|Sidhi|Singrauli|Tikamgarh|Ujjain|Umaria",
    "Maharashtra": "Ahmadnagar|Akola|Amravati|Aurangabad|Bhandara|Bid|Buldana|Chandrapur|Dhule|Gadchiroli|Jalgaon|Jalna|Kolhapur|Latur|Mumbai|Mumbai Suburban|Nagpur|Nanded|Nandurbar|Nashik|Osmanabad|Parbhani|Pune|Ratnagiri|Sangli|Satara|Sindhudurg|Solapur|Thane|Wardha|Yavatmal",
    "Manipur": "Imphal East|Senapati|Tamenglong|Thoubal",
    "Meghalaya": "East Garo Hills|Jaintia Hills|Ribhoi|West Khasi Hills",
    "Mizoram": "Aizawl|Mamit",
    "Nagaland": "Kohima|Mon|Peren|Phek|Wokha",
    "Odisha": "Anugul|Balangir|Baleshwar|Bargarh|Bhadrak|Cuttack|Debagarh|Dhenkanal|Ganjam|Jagatsinghapur|Jajapur|Jharsuguda|Kalahandi|Kendujhar|Khordha|Koraput|Malkangiri|Mayurbhanj|Nayagarh|Puri|Subarnapur|Sundargarh",
    "Punjab": "Amritsar|Bathinda|Faridkot|Firozpur|Gurdaspur|Hoshiarpur|Jalandhar|Kapurthala|Ludhiana|Moga|Mansa|Muktsar|Patiala|Rupnagar|Sahibzada Ajit Singh Nagar|Sangrur|Shahid Bhagat Singh Nagar|Tarn Taran",
    "Rajasthan": "Ajmer|Alwar|Banswara|Baran|Barmer|Bharatpur|Bhilwara|Bikaner|Bundi|Churu|Dausa|Dhaulpur|Dungarpur|Hanumangarh|Jaipur|Jaisalmer|Jalor|Jhalawar|Jhunjhunun|Jodhpur|Karauli|Kota|Nagaur|Pali|Sawai Madhopur|Sikar|Sirohi|Tonk|Udaipur",
    "Tamil Nadu": "Ariyalur|Chennai|Coimbatore|Cuddalore|Dharmapuri|Dindigul|Erode|Kancheepuram|Krishnagiri|Madurai|Nagapattinam|Namakkal|Perambalur|Pudukkottai|Ramanathapuram|Salem|Sivaganga|Thanjavur|The Nilgiris|Theni|Thiruvallur|Thiruvarur|Thoothukkudi|Tiruchirappalli|Tirunelveli|Tiruppur|Tiruvannamalai|Vellore|Viluppuram|Virudhunagar",
    "Tripura": "Dhalai|North Tripura|South Tripura|West Tripura",
    "Uttarakhand": "Almora|Dehradun|Garhwal|Hardwar|Nainital|Pithoragarh|Rudraprayag|Tehri Garhwal|Udham Singh Nagar|Uttarkashi",
    "West Bengal": "Bankura|Barddhaman|Birbhum|Dakshin Dinajpur|Darjiling|Haora|Hugli|Jalpaiguri|Koch Bihar|Kolkata|Maldah|Murshidabad|Nadia|North Twenty Four Parganas|Paschim Medinipur|Purba Medinipur|Puruliya|South Twenty Four Parganas|Uttar Dinajpur",
    "Goa": "North Goa|South Goa",
    "Delhi": "Central|East|North|North East|North West|South|South West|West|New Delhi",
    "Puducherry": "Karaikal",
}
DISTRICT_STATE = {d: s for s, ds in STATE_OF.items() for d in ds.split("|")}

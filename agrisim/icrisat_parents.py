"""Which ICRISAT district (old, larger boundaries) each Census 2011 district belongs to.

ICRISAT District Level Data reports 311 districts on 1960s boundaries. Many Census 2011 districts were
carved out of them later. Giving each new district the whole old district's crop area counts the same
fields several times, so the build shares each ICRISAT area among the districts listed here.

Only names that differ are listed; a district with the same name in both sources maps to itself.
Two parents joined by "+" mean the new district took land from both; it is split equally between them.
Compiled by hand from district formation history. Small transfers between districts are ignored.
"""

from __future__ import annotations

# state (2011) -> {ICRISAT district: "2011 district, 2011 district, ..."}
_CHILDREN: dict[str, dict[str, str]] = {
    "Andhra Pradesh": {
        "Ananthapur": "Anantapur", "S.P.S. Nellore": "Sri Potti Sriramulu Nellore", "Kadapa YSR": "Y.s.r.",
        "Guntur+S.P.S. Nellore+Kurnool": "Prakasam", "Srikakulam+Visakhapatnam": "Vizianagaram",
        "Telangana/Adilabad": "Adilabad", "Telangana/Hyderabad": "Hyderabad, Rangareddy",
        "Telangana/Karimnagar": "Karimnagar", "Telangana/Khammam": "Khammam",
        "Telangana/Mahabubnagar": "Mahbubnagar", "Telangana/Medak": "Medak", "Telangana/Nalgonda": "Nalgonda",
        "Telangana/Nizamabad": "Nizamabad", "Telangana/Warangal": "Warangal",
    },
    "Assam": {
        "Kamrup": "Baksa, Barpeta, Kamrup Metropolitan, Nalbari",
        "Goalpara": "Bongaigaon, Chirang, Dhubri, Kokrajhar", "Lakhimpur": "Dhemaji",
        "North Cachar Hil / Dima hasao": "Dima Hasao", "Sibsagar": "Golaghat, Jorhat, Sivasagar",
        "Cachar": "Hailakandi, Karimganj", "Nagaon": "Marigaon", "Darrang": "Sonitpur, Udalguri",
        "Dibrugarh": "Tinsukia",
    },
    "Bihar": {
        "Purnea": "Araria, Katihar, Kishanganj, Purnia", "Gaya": "Arwal, Aurangabad, Jehanabad, Nawada",
        "Bhagalpur": "Banka", "Mungair": "Begusarai, Jamui, Khagaria, Lakhisarai, Munger, Sheikhpura",
        "Shahabad (now part of Bhojpur district)": "Bhojpur, Buxar, Kaimur (bhabua), Rohtas",
        "Saran": "Gopalganj, Saran (chhapra), Siwan", "Saharsa": "Madhepura, Supaul",
        "Darbhanga": "Madhubani, Samastipur", "Patna": "Nalanda",
        "Champaran": "Pashchim Champaran, Purba Champaran", "Muzaffarpur": "Sheohar, Sitamarhi, Vaishali",
    },
    "Chhattisgarh": {
        "Bastar": "Bijapur, Dakshin Bastar Dantewada, Narayanpur, Uttar Bastar Kanker",
        "Raipur": "Dhamtari, Mahasamund", "Bilaspur": "Janjgir-champa, Korba", "Raigarh": "Jashpur",
        "Durg+Bilaspur": "Kabeerdham", "Surguja": "Koriya", "Durg": "Rajnandgaon",
    },
    "Gujarat": {
        "Ahmedabad": "Ahmadabad", "Kheda": "Anand", "Banaskantha": "Banas Kantha",
        "Panchmahal": "Dohad, Panch Mahals", "Ahmedabad+Mehsana": "Gandhinagar", "Kutch": "Kachchh",
        "Mehsana": "Mahesana", "Bharuch": "Narmada", "Valsad": "Navsari", "Mehsana+Banaskantha": "Patan",
        "Junagadh": "Porbandar", "Sabarkantha": "Sabar Kantha", "Surat": "Tapi", "Dangs": "The Dangs",
        "Vadodara / Baroda": "Vadodara",
    },
    "Haryana": {
        "Hissar+Mahendragarh / Narnaul": "Bhiwani", "Gurgaon": "Faridabad, Mewat, Palwal",
        "Hissar": "Fatehabad, Hisar, Sirsa", "Rohtak": "Jhajjar, Sonipat",
        "Karnal": "Kaithal, Kurukshetra, Panipat", "Mahendragarh / Narnaul": "Mahendragarh, Rewari",
        "Ambala": "Panchkula, Yamunanagar",
    },
    "Himachal Pradesh": {"Bilashpur": "Bilaspur", "Kangra": "Hamirpur, Una"},
    "Jharkhand": {
        "Dhanbad+Hazaribagh": "Bokaro", "Hazaribagh": "Chatra, Giridih, Kodarma, Ramgarh",
        "Santhal Paragana / Dumka": "Deoghar, Dumka, Godda, Jamtara, Pakur, Sahibganj",
        "Palamau": "Garhwa, Latehar, Palamu", "Ranchi": "Gumla, Khunti, Lohardaga, Simdega",
        "Singhbhum": "Pashchimi Singhbhum, Purbi Singhbhum, Saraikela-kharsawan",
    },
    "Karnataka": {
        "Bijapur / Vijayapura": "Bagalkot, Bijapur", "Bangalore": "Bangalore Rural, Ramanagara",
        "Mysore": "Chamrajnagar", "Kolar": "Chikkaballapura", "Chickmagalur": "Chikmagalur",
        "Chitradurga+Shimoge": "Davanagere", "Dharwad": "Gadag, Haveri",
        "Gulbarga / Kalaburagi": "Gulbarga, Yadgir", "Kodagu / Coorg": "Kodagu", "Raichur": "Koppal",
        "Shimoge": "Shimoga", "Dakshina Kannada": "Udupi",
    },
    "Kerala": {
        "Eranakulam": "Ernakulam", "Kottayam+Eranakulam": "Idukki", "Kannur": "Kasaragod",
        "Kollam+Alappuzha": "Pathanamthitta", "Kozhikode+Kannur": "Wayanad",
    },
    "Madhya Pradesh": {
        "Jhabua": "Alirajpur", "Shahdol": "Anuppur, Umaria", "Guna": "Ashoknagar",
        "Khargone / West Nimar": "Barwani, West Nimar", "Sehore": "Bhopal",
        "Khandwa / East Nimar": "Burhanpur, East Nimar", "Mandla": "Dindori", "Hoshangabad": "Harda",
        "Jabalpur": "Katni", "Narsinghpur": "Narsimhapur", "Mandsaur": "Neemuch",
        "Seoni / Shivani": "Seoni", "Morena": "Sheopur", "Sidhi": "Singrauli",
    },
    "Maharashtra": {
        "Ahmednagar": "Ahmadnagar", "Amarawati": "Amravati", "Beed": "Bid", "Buldhana": "Buldana",
        "Chandrapur": "Garhchiroli", "Bhandara": "Gondiya", "Parbhani": "Hingoli", "Aurangabad": "Jalna",
        "Osmanabad": "Latur", "Bombay": "Mumbai, Mumbai Suburban", "Dhule": "Nandurbar", "Nasik": "Nashik",
        "Raigad": "Raigarh", "Ratnagiri": "Sindhudurg", "Akola": "Washim", "Yeotmal": "Yavatmal",
    },
    "Odisha": {
        "Dhenkanal": "Anugul", "Bolangir": "Balangir, Subarnapur", "Balasore": "Baleshwar, Bhadrak",
        "Sambalpur": "Bargarh, Debagarh, Jharsuguda", "Phulbani ( Kandhamal )": "Bauda, Kandhamal",
        "Ganjam": "Gajapati", "Cuttack": "Jagatsinghapur, Jajapur, Kendrapara", "Keonjhar": "Kendujhar",
        "Puri": "Khordha, Nayagarh", "Koraput": "Malkangiri, Nabarangapur, Rayagada",
        "Mayurbhanja": "Mayurbhanj", "Kalahandi": "Nuapada",
    },
    "Punjab": {
        "Sangrur": "Barnala", "Bhatinda": "Bathinda, Faridkot, Mansa", "Patiala": "Fatehgarh Sahib",
        "Ferozpur": "Firozpur, Moga, Muktsar", "Roopnagar / Ropar": "Rupnagar",
        "Roopnagar / Ropar+Patiala": "Sahibzada Ajit Singh Nagar",
        "Jalandhar+Hoshiarpur": "Shahid Bhagat Singh Nagar", "Amritsar": "Tarn Taran",
    },
    "Rajasthan": {
        "Kota": "Baran", "Chittorgarh": "Chittaurgarh, Pratapgarh", "Jaipur": "Dausa", "Bharatpur": "Dhaulpur",
        "Ganganagar": "Hanumangarh", "Jalore": "Jalor", "Jhunjhunu": "Jhunjhunun",
        "Swami Madhopur": "Karauli, Sawai Madhopur", "Udaipur": "Rajsamand",
    },
    "Tamil Nadu": {
        "Tiruchirapalli / Trichy": "Ariyalur, Karur, Perambalur, Tiruchirappalli",
        "Tiruchirapalli / Trichy+Thanjavur": "Pudukkottai",
        "Chengalpattu MGR / Kanchipuram": "Chennai, Kancheepuram, Thiruvallur",
        "South Arcot / Cuddalore": "Cuddalore, Viluppuram", "Salem": "Dharmapuri, Krishnagiri, Namakkal",
        "Madurai": "Dindigul, Theni", "Coimbatore": "Erode, Tiruppur", "Kanyakumari": "Kanniyakumari",
        "Thanjavur": "Nagappattinam, Thiruvarur",
        "Ramananthapuram": "Ramanathapuram, Sivaganga, Virudunagar",
        "Thirunelveli": "Thoothukkudi, Tirunelveli", "North Arcot / Vellore": "Tiruvannamalai, Vellore",
    },
    "Uttar Pradesh": {
        "Faizabad": "Ambedkar Nagar", "Etawah": "Auraiya", "Meerut": "Baghpat", "Gonda": "Balrampur",
        "Barabanki": "Bara Banki", "Buland Shahar": "Bulandshahr", "Varanasi": "Chandauli, Sant Ravi Das Nagar(bhadohi)",
        "Banda": "Chitrakoot", "Agra+Mainpuri": "Firozabad", "Meerut+Buland Shahar": "Gautam Buddha Nagar, Ghaziabad",
        "Moradabad": "Jyotiba Phule Nagar", "Farrukhabad": "Kannauj", "Kanpur": "Kanpur Dehat, Kanpur Nagar",
        "Etah": "Kansiram Nagar", "Allahabad": "Kaushambi", "Deoria": "Kushinagar", "Jhansi": "Lalitpur",
        "Aligarh": "Mahamaya Nagar", "Gorakhpur": "Maharajganj", "Hamirpur": "Mahoba", "Azamgarh": "Mau",
        "Mirzpur": "Mirzapur, Sonbhadra", "Rae-Bareily": "Rae Bareli", "Basti": "Sant Kabir Nagar, Siddharth Nagar",
        "Bahraich": "Shrawasti",
    },
    "Uttarakhand": {
        "Almorah": "Almora, Bageshwar", "Pithorgarh": "Champawat, Pithoragarh",
        "Uttar Pradesh/Saharanpur": "Hardwar", "Chamoli": "Rudraprayag", "Nainital": "Udham Singh Nagar",
        "Uttar Kashi": "Uttarkashi",
    },
    "West Bengal": {
        "Burdwan": "Barddhaman", "West Dinajpur": "Dakshin Dinajpur, Uttar Dinajpur", "Darjeeling": "Darjiling",
        "Howrah": "Haora", "Hooghly": "Hugli", "Cooch Behar": "Koch Bihar",
        "24 Parganas": "Kolkata, North 24 Parganas, South 24 Parganas", "Malda": "Maldah",
        "Midnapur": "Pashchim Medinipur, Purba Medinipur", "Purulia": "Puruliya",
    },
}


def parent_table() -> dict[tuple[str, str], list[tuple[str, str]]]:
    """(2011 state, 2011 district) -> [(ICRISAT state, ICRISAT district), ...], raw spellings."""
    out: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for state, groups in _CHILDREN.items():
        for parents, children in groups.items():
            plist = []
            for p in parents.split("+"):
                st, _, name = p.partition("/") if p.startswith(("Telangana/", "Uttar Pradesh/")) else (state, "", p)
                plist.append((st, name))
            for child in children.split(", "):
                assert (state, child) not in out, (state, child)
                out[(state, child)] = plist
    return out

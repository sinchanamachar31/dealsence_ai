import json
import random
import os
from typing import List, Dict, Any

# Reproducible seed
random.seed(42)

NICHES = [
    {
        "niche": "Technology & Gadgets",
        "keywords": ["smartphones", "laptops", "smartwatch", "gadgets", "ai", "coding", "unboxing", "tech review", "wearables", "headphones"],
        "brands": ["OnePlus", "boAt", "Samsung India", "Noise", "Xiaomi", "Nothing Tech", "Lenovo", "Logitech", "Realme", "Asus ROG"],
        "bios": [
            "Tech enthusiast & gadget reviewer. Unboxing the future of smart tech.",
            "Exploring the latest in consumer electronics, smartphones, and wearable tech.",
            "Software engineer by day, consumer tech reviewer by night. Brutally honest specs.",
            "Gadget geek! Daily tips, smartphone camera comparisons, and tech deals.",
            "Cutting through the tech noise. Helping you spend your gadget budget wisely."
        ]
    },
    {
        "niche": "Fashion & Lifestyle",
        "keywords": ["streetwear", "sustainable fashion", "ethnic wear", "menswear", "ootd", "styling tips", "handbags", "wardrobe essentials", "accessories", "couture"],
        "brands": ["Myntra", "Zara India", "H&M India", "FabIndia", "Ajio", "Snitch", "Bewakoof", "Westside", "Urbanic", "Lenskart"],
        "bios": [
            "Curating minimalist Indian wardrobes & timeless streetwear looks.",
            "Daily fashion inspiration, OOTD styling, and budget-friendly thrift finds.",
            "Ethnic modern fusion | Elevating your everyday personal style with effortless chic.",
            "Men's grooming, contemporary fashion, and lifestyle aesthetics.",
            "Slow fashion advocate. Styling one garment 5 different ways."
        ]
    },
    {
        "niche": "Fitness & Health",
        "keywords": ["workout routines", "whey protein", "gym motivation", "home workout", "nutrition", "weight loss", "yoga", "calisthenics", "sports", "wellness"],
        "brands": ["MuscleBlaze", "Cult.fit", "Fast&Up", "Decathlon India", "MyProtein", "Puma India", "HealthKart", "Boldfit", "Kapiva", "Oziva"],
        "bios": [
            "Certified fitness coach & nutritionist. Helping you build sustainable habits.",
            "Home workout routines, strength training, and science-backed nutrition.",
            "Yoga practitioner & holistic wellness advocate. Mind, breath, body.",
            "Calisthenics & bodyweight athlete. Transforming lives without fancy gym gear.",
            "Healthy meal prep, high-protein recipes, and realistic fitness tips."
        ]
    },
    {
        "niche": "Food & Culinary",
        "keywords": ["street food", "easy recipes", "baking", "vegan recipes", "cafe reviews", "regional cuisine", "spices", "kitchen gadgets", "desserts", "food photography"],
        "brands": ["Zomato", "Swiggy", "Amul", "ITC Master Chef", "Nestle India", "Veeba", "Tata Sampann", "Mother Dairy", "Haldiram's", "Bakehouse"],
        "bios": [
            "Exploring hidden street food gems across India. Authentic flavors only.",
            "15-minute quick recipes for busy people. Wholesome home cooking made easy.",
            "Pastry chef sharing baking secrets, artisanal sourdough, and decadent desserts.",
            "Plant-based Indian cooking! Healthy, vibrant, and packed with traditional spices.",
            "Food hunter & culinary explorer testing regional street delicacies."
        ]
    },
    {
        "niche": "Beauty & Skincare",
        "keywords": ["skincare routine", "sunscreen", "serums", "makeup tutorials", "clean beauty", "dermatology tips", "haircare", "lipstick swatches", "glow up", "anti-aging"],
        "brands": ["Mamaearth", "Nykaa", "Minimalist", "The Derma Co", "Plum Goodness", "Sugar Cosmetics", "Dot & Key", "Maybelline India", "Lakme", "mCaffeine"],
        "bios": [
            "Skincare science simplified. Active ingredients, sunscreen reviews, and derm advice.",
            "Glam on a budget! Drugstore makeup tutorials and honest product breakdowns.",
            "Clean beauty advocate testing cruelty-free, organic skincare and hair remedies.",
            "Makeup artist sharing bridal aesthetics, daily contouring, and shade swatches.",
            "Healthy glass skin journey: decoding peptides, ceramides, and SPF filters."
        ]
    },
    {
        "niche": "Travel & Adventure",
        "keywords": ["backpacking", "solo travel", "himalayas", "staycations", "budget travel", "itineraries", "travel photography", "heritage walks", "camping", "road trips"],
        "brands": ["MakeMyTrip", "EaseMyTrip", "Tripoto", "Wildcraft", "Goibibo", "Airbnb India", "Royal Enfield", "Gopro India", "Trawoc", "Cleartrip"],
        "bios": [
            "Solo female traveler exploring untouched mountain villages and coastlines.",
            "Weekend getaways, road trips, and scenic homestays across South India.",
            "Budget backpacking tips! How to travel across India under ₹15,000.",
            "Drone filmmaker & adventure enthusiast scaling Himalayan passes.",
            "Documenting cultural heritage, street architecture, and hidden valleys."
        ]
    },
    {
        "niche": "Finance & Investing",
        "keywords": ["stock market", "mutual funds", "personal finance", "crypto", "tax saving", "budgeting", "sip", "financial freedom", "credit cards", "real estate"],
        "brands": ["Zerodha", "Groww", "CRED", "INDmoney", "Angel One", "Upstox", "Scripbox", "CoinDCX", "Fi Money", "Jupiter Money"],
        "bios": [
            "Simplifying personal finance, index funds, and tax planning for millennials.",
            "Stock market fundamentals, swing trading setups, and risk management.",
            "Smart money moves: credit card points maximization, savings hacks, and FIRE.",
            "Crypto and fintech analyst breaking down economic trends in plain English.",
            "Teaching Indian youth how to start compounding early with disciplined SIPs."
        ]
    },
    {
        "niche": "Gaming & Esports",
        "keywords": ["bgmi", "valorant", "pc build", "esports", "gaming headset", "live streaming", "playstation", "gameplay highlights", "mobile gaming", "rgb setup"],
        "brands": ["Razer India", "Asus ROG", "HyperX", "Corsair", "Red Bull India", "SteelSeries", "MSI India", "Acer Predator", "JBL Quantum", "Garena"],
        "bios": [
            "Esports caster & competitive FPS streamer. Valorant clutch highlights daily.",
            "Mobile gaming enthusiast dominating BGMI tournaments with custom tactics.",
            "Custom PC builder, benchmarking the latest GPUs and mechanical keyboards.",
            "Casual gamer exploring indie titles, story games, and immersive RPGs.",
            "Streamer sharing high-energy gameplay, hilarious fails, and gaming gear setups."
        ]
    },
    {
        "niche": "Parenting & Family",
        "keywords": ["toddler activities", "positive parenting", "baby food", "kids learning", "family vlogs", "maternity care", "montessori", "kids toys", "healthy snacks", "schooling"],
        "brands": ["FirstCry", "Pampers India", "Johnson's Baby", "Mothercare", "SuperBottoms", "Slurrp Farm", "Lego India", "Fisher-Price", "Hopscotch", "Himalaya Baby"],
        "bios": [
            "Mom of two sharing Montessori toddler activities and positive discipline.",
            "Nutritious finger foods, baby led weaning, and stress-free school lunches.",
            "Relatable motherhood vlogs, postpartum recovery, and self-care for moms.",
            "Hands-on dad documenting outdoor weekend science experiments with kids.",
            "Pediatric insights, child psychology tips, and conscious parenting guidance."
        ]
    },
    {
        "niche": "Home & Interior",
        "keywords": ["home decor", "diy room makeover", "indoor plants", "space saving furniture", "kitchen organization", "aesthetic room", "lighting", "minimalist living", "renovation", "artisan pottery"],
        "brands": ["IKEA India", "Urban Ladder", "Pepperfry", "Asian Paints", "Wakefit", "Home Centre", "Godrej Interio", "SleepyCat", "Chumbak", "Nestasia"],
        "bios": [
            "Transforming compact Indian apartments into warm, aesthetic functional homes.",
            "Budget DIY room makeovers, thrift decor styling, and balcony garden hacks.",
            "Architect sharing interior design principles, color theory, and lighting tips.",
            "Urban plant parent: caring for 100+ indoor houseplants in high-rise balconies.",
            "Minimalist storage solutions, pantry organization, and sustainable woodcraft."
        ]
    }
]

LOCATIONS = [
    "Bengaluru, Karnataka, India",
    "Mumbai, Maharashtra, India",
    "Delhi NCR, India",
    "Hyderabad, Telangana, India",
    "Chennai, Tamil Nadu, India",
    "Pune, Maharashtra, India",
    "Kolkata, West Bengal, India",
    "Ahmedabad, Gujarat, India",
    "Jaipur, Rajasthan, India",
    "Chandigarh, India",
    "Kochi, Kerala, India",
    "Indore, Madhya Pradesh, India"
]

FIRST_NAMES = [
    "Aarav", "Aditi", "Rohan", "Ananya", "Vikram", "Pooja", "Arjun", "Neha",
    "Kabir", "Sneha", "Rahul", "Priya", "Dev", "Meera", "Sameer", "Tanvi",
    "Ishaan", "Riya", "Karan", "Kavya", "Nikhil", "Divya", "Siddharth", "Shreya"
]

LAST_NAMES = [
    "Sharma", "Verma", "Mehta", "Patel", "Reddy", "Nair", "Iyer", "Rao",
    "Kapoor", "Joshi", "Bose", "Chopra", "Gupta", "Malhotra", "Kulkarni", "Deshmukh"
]


def generate_influencer_record(index: int) -> Dict[str, Any]:
    niche_obj = random.choice(NICHES)
    niche = niche_obj["niche"]
    
    first = random.choice(FIRST_NAMES)
    last = random.choice(LAST_NAMES)
    name = f"{first} {last}"
    
    handle_styles = [
        f"@{first.lower()}_{last.lower()}",
        f"@{first.lower()}.{niche.split()[0].lower()}",
        f"@{first.lower()}chronicles",
        f"@{first.lower()}_{random.randint(10, 99)}",
        f"@{first.lower()}.vibe"
    ]
    instagram_handle = random.choice(handle_styles) + f"_{index}"
    
    # Tier distribution:
    # 50% Micro (10k - 100k)
    # 25% Nano (1k - 10k)
    # 20% Macro (100k - 1M)
    # 5% Mega (>1M)
    tier_rand = random.random()
    if tier_rand < 0.25:
        tier = "nano"
        followers = random.randint(1_500, 9_999)
        base_er = random.uniform(3.5, 7.5)
    elif tier_rand < 0.75:
        tier = "micro"
        followers = random.randint(10_000, 99_999)
        base_er = random.uniform(2.5, 5.5)
    elif tier_rand < 0.95:
        tier = "macro"
        followers = random.randint(100_000, 850_000)
        base_er = random.uniform(1.5, 3.8)
    else:
        tier = "mega"
        followers = random.randint(1_000_000, 3_500_000)
        base_er = random.uniform(0.8, 2.2)
        
    # Anomaly / Fake follower modeling
    # 10% chance of high bot / suspicious activity
    is_suspicious = random.random() < 0.10
    if is_suspicious:
        fake_followers_pct = round(random.uniform(18.0, 38.0), 1)
        engagement_rate = round(max(0.3, base_er * 0.4), 2)
    else:
        fake_followers_pct = round(random.uniform(1.5, 8.5), 1)
        engagement_rate = round(base_er, 2)
        
    avg_likes = int(followers * (engagement_rate / 100.0) * random.uniform(0.85, 0.95))
    avg_comments = int(avg_likes * random.uniform(0.02, 0.08))
    
    # 15% chance of missing average_views to test robustness
    has_views = random.random() > 0.15
    avg_views = int(followers * (engagement_rate / 100.0) * random.uniform(1.8, 3.5)) if has_views else None

    # Audience age distribution
    # 10% chance of missing demographic info to test missing-data handling
    has_demographics = random.random() > 0.10
    if has_demographics:
        audience_age = {
            "13-17": round(random.uniform(0.02, 0.08), 2),
            "18-24": round(random.uniform(0.35, 0.55), 2),
            "25-34": round(random.uniform(0.25, 0.40), 2),
            "35-44": round(random.uniform(0.05, 0.15), 2),
            "45+": round(random.uniform(0.01, 0.05), 2)
        }
        # Normalize to sum 1.0
        total_age = sum(audience_age.values())
        audience_age = {k: round(v / total_age, 2) for k, v in audience_age.items()}
        
        fem_pct = round(random.uniform(0.30, 0.70), 2)
        audience_gender = {
            "female": fem_pct,
            "male": round(1.0 - fem_pct, 2)
        }
    else:
        audience_age = None
        audience_gender = None

    # Select 3-6 audience interests from niche keywords + general lifestyle
    niche_interests = random.sample(niche_obj["keywords"], k=random.randint(3, min(6, len(niche_obj["keywords"]))))
    
    # Collaborations
    past_brands_pool = niche_obj["brands"]
    num_collabs = random.randint(1, 5) if random.random() > 0.12 else 0
    previous_collabs = random.sample(past_brands_pool, k=min(num_collabs, len(past_brands_pool)))
    
    # Estimated collaboration price in INR
    # Typical Indian market pricing:
    # Nano: ₹2,000 - ₹8,000
    # Micro: ₹8,000 - ₹45,000
    # Macro: ₹50,000 - ₹2,50,000
    # Mega: ₹3,00,000 - ₹12,00,000
    # Adjusted by engagement rate
    er_multiplier = max(0.7, engagement_rate / 3.0)
    if tier == "nano":
        base_price = followers * 0.50
    elif tier == "micro":
        base_price = followers * 0.35
    elif tier == "macro":
        base_price = followers * 0.22
    else:
        base_price = followers * 0.15
        
    estimated_price = round((base_price * er_multiplier) / 500) * 500
    
    # Missing price simulation: 10% don't have publicly listed rate cards
    if random.random() < 0.10:
        estimated_price = None

    # Location
    location = random.choice(LOCATIONS)
    if random.random() < 0.05:
        location = None # Missing location test

    # Verification status
    verified = (tier in ["macro", "mega"] and random.random() < 0.75) or (tier == "micro" and random.random() < 0.15)

    # Performance Score Ground Truth Calculation (0 - 100)
    # Target variable for ML training:
    # High score comes from:
    # 1. High genuine engagement relative to tier (35 pts)
    # 2. Low fake followers penalty (25 pts)
    # 3. Verified credibility & track record of brand collaborations (20 pts)
    # 4. Consistency in bio/profile metrics completeness (20 pts)
    er_score = min(35.0, (engagement_rate / 5.0) * 35.0)
    authenticity_score = max(0.0, 25.0 - (fake_followers_pct * 0.75))
    collab_score = min(20.0, len(previous_collabs) * 4.0 + (5.0 if verified else 0.0))
    completeness_score = 0.0
    if avg_likes and avg_comments: completeness_score += 5.0
    if avg_views: completeness_score += 5.0
    if audience_age and audience_gender: completeness_score += 5.0
    if location: completeness_score += 5.0
    
    noise = random.gauss(0, 2.5)
    raw_perf_score = er_score + authenticity_score + collab_score + completeness_score + noise
    performance_score = round(max(15.0, min(98.5, raw_perf_score)), 2)

    return {
        "influencer_id": f"inf_{1000 + index}",
        "instagram_handle": instagram_handle,
        "name": name,
        "platform": "Instagram",
        "content_niche": niche,
        "bio": random.choice(niche_obj["bios"]),
        "followers": followers,
        "follower_tier": tier,
        "engagement_rate": engagement_rate,
        "average_likes": avg_likes,
        "average_comments": avg_comments,
        "average_views": avg_views,
        "audience_age": audience_age,
        "audience_gender_distribution": audience_gender,
        "audience_interests": niche_interests,
        "audience_location": location,
        "previous_brand_collaborations": previous_collabs,
        "estimated_collaboration_price": estimated_price,
        "verified": verified,
        "fake_followers_pct": fake_followers_pct,
        "influencer_performance_score": performance_score
    }


def generate_dataset(num_records: int = 1200, output_path: str = "data/raw/influencer_training_data_backend_format.json") -> List[Dict[str, Any]]:
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    dataset = [generate_influencer_record(i) for i in range(1, num_records + 1)]
    
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(dataset, f, indent=2, ensure_ascii=False)
        
    print(f"Generated {len(dataset)} schema-aligned influencer records at {output_path}")
    return dataset


if __name__ == "__main__":
    generate_dataset(1200)

import re
import os
import joblib
from typing import List, Dict, Any, Optional
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


STOPWORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are", "aren't",
    "as", "at", "be", "because", "been", "before", "being", "below", "between", "both", "but", "by",
    "can't", "cannot", "could", "couldn't", "did", "didn't", "do", "does", "doesn't", "doing", "don't",
    "down", "during", "each", "few", "for", "from", "further", "had", "hadn't", "has", "hasn't", "have",
    "haven't", "having", "he", "he'd", "he'll", "he's", "her", "here", "here's", "hers", "herself", "him",
    "himself", "his", "how", "how's", "i", "i'd", "i'll", "i'm", "i've", "if", "in", "into", "is", "isn't",
    "it", "it's", "its", "itself", "let's", "me", "more", "most", "mustn't", "my", "myself", "no", "nor",
    "not", "of", "off", "on", "once", "only", "or", "other", "ought", "our", "ours", "ourselves", "out",
    "over", "own", "same", "shan't", "she", "she'd", "she'll", "she's", "should", "shouldn't", "so", "some",
    "such", "than", "that", "that's", "the", "their", "theirs", "them", "themselves", "then", "there",
    "there's", "these", "they", "they'd", "they'll", "they're", "they've", "this", "those", "through", "to",
    "too", "under", "until", "up", "very", "was", "wasn't", "we", "we'd", "we'll", "we're", "we've", "were",
    "weren't", "what", "what's", "when", "when's", "where", "where's", "which", "while", "who", "who's",
    "whom", "why", "why's", "with", "won't", "would", "wouldn't", "you", "you'd", "you'll", "you're", "you've",
    "your", "yours", "yourself", "yourselves", "with", "for", "our", "best", "great", "sleek", "designed",
    "offering", "features", "perfect"
}


def clean_text(text: str) -> str:
    text = str(text).lower()
    text = re.sub(r"[^a-zA-Z0-9\s]", " ", text)
    tokens = [t for t in text.split() if t not in STOPWORDS and len(t) > 2]
    return " ".join(tokens)


def extract_keywords(text: str, top_k: int = 8) -> List[str]:
    cleaned = clean_text(text)
    words = cleaned.split()
    freq: Dict[str, int] = {}
    for w in words:
        freq[w] = freq.get(w, 0) + 1
    sorted_words = sorted(freq.items(), key=lambda x: x[1], reverse=True)
    return [w[0] for w in sorted_words[:top_k]]


class NLPMatcher:
    def __init__(self, model_path: str = "models/artifacts/nlp_vectorizer.joblib"):
        self.model_path = model_path
        self.vectorizer: Optional[TfidfVectorizer] = None
        self.corpus_matrix = None
        self.creator_ids: List[str] = []

    def fit(self, influencer_records: List[Dict[str, Any]]) -> None:
        """Fits TF-IDF vectorizer across creator content signatures."""
        corpus = []
        self.creator_ids = []
        for rec in influencer_records:
            text = rec.get("content_text", "")
            corpus.append(clean_text(text))
            self.creator_ids.append(rec["influencer_id"])

        self.vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            max_features=5000,
            sublinear_tf=True
        )
        self.corpus_matrix = self.vectorizer.fit_transform(corpus)
        
        model_dir = os.path.dirname(self.model_path)
        if model_dir:
            os.makedirs(model_dir, exist_ok=True)
        joblib.dump({"vectorizer": self.vectorizer, "creator_ids": self.creator_ids}, self.model_path)
        print(f"NLPMatcher fitted on {len(corpus)} creator documents and saved to {self.model_path}")

    def load(self) -> bool:
        if os.path.exists(self.model_path):
            data = joblib.load(self.model_path)
            self.vectorizer = data["vectorizer"]
            self.creator_ids = data["creator_ids"]
            return True
        return False

    def build_product_query(self, product_data: Dict[str, Any]) -> str:
        name = product_data.get("product_name", "")
        category = product_data.get("product_category", "")
        desc = product_data.get("product_description", "")
        brand = product_data.get("brand_name", "")
        interests = " ".join(product_data.get("target_customer_interests", []))
        
        combined = f"{category} {category} {name} {brand} {desc} {interests}"
        return clean_text(combined)

    def compute_similarity(self, product_data: Dict[str, Any], influencer_records: List[Dict[str, Any]]) -> Dict[str, float]:
        """
        Computes cosine similarity between product profile and all influencer profiles.
        Returns a dictionary mapping influencer_id -> similarity_score (0.0 to 100.0).
        """
        if self.vectorizer is None:
            if not self.load():
                self.fit(influencer_records)

        query = self.build_product_query(product_data)
        query_vec = self.vectorizer.transform([query])

        # Influencer corpus matrix
        corpus = [clean_text(rec.get("content_text", "")) for rec in influencer_records]
        influencer_matrix = self.vectorizer.transform(corpus)

        sims = cosine_similarity(query_vec, influencer_matrix)[0]

        # Explicit niche categorical bonus
        # If product category exactly matches influencer content niche, give a guaranteed alignment floor
        target_category = (product_data.get("product_category") or "").strip().lower()

        scores = {}
        for idx, rec in enumerate(influencer_records):
            raw_sim = float(sims[idx]) # 0.0 to 1.0
            inf_niche = (rec.get("content_niche") or "").strip().lower()

            # Base score from cosine similarity: 0 - 80 pts
            sim_score = raw_sim * 80.0

            # Direct niche / category alignment bonus: up to 20 pts
            niche_bonus = 0.0
            if target_category and (target_category in inf_niche or inf_niche in target_category):
                niche_bonus = 20.0
            elif any(cat_word in inf_niche for cat_word in target_category.split() if len(cat_word) > 3):
                niche_bonus = 10.0

            final_score = min(100.0, max(5.0, sim_score + niche_bonus))
            scores[rec["influencer_id"]] = round(final_score, 2)

        return scores

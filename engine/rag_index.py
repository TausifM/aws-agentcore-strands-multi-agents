# faiss_index.py
import faiss
import numpy as np
from typing import Optional
from sentence_transformers import SentenceTransformer

print("✅ FAISS:", faiss.__version__)
print("✅ NUMPY:", np.__version__)
print("✅ SENTENCE-TRANSFORMERS LOADED")

class FaissRagIndex:
    def __init__(self):
        self.model = SentenceTransformer("all-MiniLM-L6-v2")
        self.docs = []
        self.index: Optional[faiss.Index] = None

    def build(self, docs: list):
        self.docs = docs

        embeddings = self.model.encode(
            [d["text"] for d in docs],
            normalize_embeddings=True
        )

        embeddings = np.asarray(embeddings, dtype=np.float32)

        dim = embeddings.shape[1]
        self.index = faiss.IndexFlatIP(dim)
        self.index.add(embeddings)  # type: ignore[arg-type]

    def search(self, query: str, top_k: int = 10):
        if self.index is None:
            raise RuntimeError("FAISS index not built. Call build() first.")

        q_emb = self.model.encode([query], normalize_embeddings=True)
        q_emb = np.asarray(q_emb, dtype=np.float32)

        # ✅ This line is CORRECT at runtime
        flat_index = faiss.downcast_index(self.index)
        scores, ids = flat_index.search(q_emb, top_k)

        results = []
        for idx, score in zip(ids[0], scores[0]):
            if idx != -1:
                results.append((self.docs[idx], float(score)))

        return results
    

FSM_SCORE_THRESHOLD = 0.90

def accept_fsm_hit(doc, score, message: str) -> bool:
    if score < FSM_SCORE_THRESHOLD:
        return False

    msg_tokens = set(message.lower().split())
    alias_tokens = set(doc["text"].lower().split())

    return len(msg_tokens & alias_tokens) > 0

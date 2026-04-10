import time
from engine.faq_cache import load_faq_data
from engine.faq_search import search_faq

TEST_QUERIES = [
    "How do I pay my bill?",
    "Are medical bills tax deductible?",
    "How do I check my claims?",
    "How do I update insurance?",
    "How to contact support?"
]

def benchmark():
    print("🔄 Loading FAQ cache...")
    start = time.perf_counter()
    load_faq_data()
    load_time = time.perf_counter() - start
    print(f"Cold load time: {load_time:.6f} sec\n")

    # Warm benchmark
    print("🚀 Running 1000 searches...")
    start = time.perf_counter()

    for _ in range(200):
        for query in TEST_QUERIES:
            search_faq(query)

    total_time = time.perf_counter() - start

    print(f"Total time: {total_time:.6f} sec")
    print(f"Average per search: {total_time / 1000:.6f} sec")

if __name__ == "__main__":
    benchmark()

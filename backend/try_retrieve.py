import sys
from rag.retrieve import Retriever

r = Retriever.from_config()

def show(q, k=5):
    print(f"\n=== {q}")
    for h in r.retrieve(q, top_k=k):
        print(f"{h['rank']}. GR {h['gr_id']}  page {h['page']}  "
              f"cos={h['dense_score']:.3f}  dense#{h['dense_rank']}  bm25#{h['bm25_rank']}")
        print("   " + h["text"][:250].replace("\n", " "))

if len(sys.argv) > 1:
    for q in sys.argv[1:]:
        show(q)
else:
    while True:
        q = input("\nquestion (blank to quit): ").strip()
        if not q:
            break
        show(q)

# app_startup.py

from engine.faq_cache import FAQS
from engine.excel_kb import load_excel_kb
from db.conversation_nodes import load_all_fsm_nodes

from engine.rag_index import FaissRagIndex
from engine.rag_types import (
    build_fsm_rag_docs,
    build_faq_rag_docs,
    build_excel_rag_docs,
)

# Load data from existing sources
fsm_nodes = load_all_fsm_nodes()

nodes = load_all_fsm_nodes()
print(len(nodes))
print(nodes[0].keys())
# DynamoDB
faq_docs = build_faq_rag_docs(FAQS)  # S3
excel_docs = build_excel_rag_docs(load_excel_kb())  # S3

fsm_docs = build_fsm_rag_docs(fsm_nodes)

# Build FAISS index ONCE
faiss_index = FaissRagIndex()
faiss_index.build(fsm_docs + faq_docs + excel_docs)

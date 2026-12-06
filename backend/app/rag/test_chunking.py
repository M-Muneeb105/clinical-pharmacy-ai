from backend.app.rag.chunking import split_text_into_chunks

text = """
Paracetamol is used to relieve pain and reduce fever.
It is commonly used for headaches and body aches.
Ibuprofen is a nonsteroidal anti-inflammatory drug.
It helps reduce pain, inflammation and fever.
""" * 50

chunks = split_text_into_chunks(text)

print("Total chunks:", len(chunks))

for i, chunk in enumerate(chunks):
    print(f"\nChunk {i + 1}:")
    print(chunk[:100])
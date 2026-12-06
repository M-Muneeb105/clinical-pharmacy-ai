from sentence_transformers import SentenceTransformer

model = SentenceTransformer("intfloat/multilingual-e5-small")

english = "query: What is paracetamol used for?"
urdu = "query: پیراسیٹامول کس لیے استعمال ہوتی ہے؟"

embeddings = model.encode([english, urdu])

print("English embedding:", embeddings[0].shape)
print("Urdu embedding:", embeddings[1].shape)

print("Multilingual test completed!")
import os
import asyncio
import re
from langchain_community.document_loaders import PyMuPDFLoader
from langchain_openai import OpenAIEmbeddings
import asyncpg
from dotenv import load_dotenv

load_dotenv()

# Configuration
PDF_FILE = "polity_batch_1.pdf"
DEFAULT_YEAR = 0  # Use 0 if we can't find a year in the text
SUBJECT_TAG = "Polity"

async def main():
    print(f"📄 Processing {PDF_FILE}...")
    
    # 1. Load PDF
    if not os.path.exists(PDF_FILE):
        print(f"❌ Error: {PDF_FILE} not found in backend folder!")
        return

    loader = PyMuPDFLoader(PDF_FILE)
    pages = loader.load()
    full_text = "\n".join([p.page_content for p in pages])
    full_text = full_text.replace('\u200b', '')
    
    # 2. Smart Splitting (Regex)
    # Looks for "1. ", "2. " at the start of lines to split questions
    print("✂️  Splitting into questions...")
    raw_questions = re.split(r'\n\s*\d+\.\s+', full_text)
    
    # Skip the first chunk (header/intro)
    if len(raw_questions) > 0:
        raw_questions = raw_questions[1:]
        
    print(f"   Found {len(raw_questions)} items.")

    # 3. Connect to DB
    print("🔌 Connecting to Database...")
    conn = await asyncpg.connect(os.getenv("DATABASE_URL"))
    
    # Initialize DB (Create Table & Extension)
    await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS questions (
            id SERIAL PRIMARY KEY,
            exam_year INT,
            question_text TEXT,
            model_answer TEXT,
            difficulty TEXT,
            embedding vector(1536)
        )
    """)
    print("✅ Database initialized (Table 'questions' is ready).")

    # Setup Embeddings (Check API Key)
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key or api_key.startswith("sk-...") or len(api_key) < 10:
        print("⚠️  WARNING: Invalid or missing OPENAI_API_KEY. Using FakeEmbeddings for testing.")
        from langchain_community.embeddings import FakeEmbeddings
        embeddings_model = FakeEmbeddings(size=1536)
    else:
        embeddings_model = OpenAIEmbeddings(model="text-embedding-3-small")

    print("🧠 Processing & Uploading...")
    
    for q_text in raw_questions:
        if len(q_text) < 20: continue # Skip empty trash lines

        # A. Extract Answer (if present)
        # We split by "Answer:" or "✓ Answer:"
        # We split by "Answer:", "✓ Answer:", "☑ Answer:", or "📌 Answer:"
        parts = re.split(r'(?:Answer:|✓ Answer:|☑ Answer:|📌 Answer:)', q_text, flags=re.IGNORECASE)
        
        question_part = parts[0].strip()
        answer_part = parts[1].strip() if len(parts) > 1 else "Not provided"

        # B. Try to extract Year from text like "(2022)"
        # Regex looks for 4 digits inside parentheses
        year_match = re.search(r'\((\d{4})\)', question_part)
        exam_year = int(year_match.group(1)) if year_match else DEFAULT_YEAR

        # C. Generate Embedding (Vector)
        # We embed the Question + Answer so searching matches both
        vector = await embeddings_model.aembed_query(f"{question_part} {answer_part}")
        
        # Ensure it's a list of standard floats (not numpy types)
        vector = [float(x) for x in vector]

        # D. Insert into DB
        # Note: We are adding 'model_answer' to the query now
        await conn.execute(
            """
            INSERT INTO questions (exam_year, question_text, model_answer, difficulty, embedding)
            VALUES ($1, $2, $3, $4, $5)
            """,
            exam_year,
            question_part,
            answer_part,
            SUBJECT_TAG, # Storing Subject in 'difficulty' column for now to save space
            str(vector)
        )
        print(f"   ✅ Saved Q ({exam_year}): {question_part[:30]}...")

    await conn.close()
    print("🎉 All Done!")

if __name__ == "__main__":
    asyncio.run(main())
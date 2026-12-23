import os
import pickle
from dotenv import load_dotenv
load_dotenv()
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langchain_groq import ChatGroq


from backend.models import URLRequest, QUESTIONRequest


app = FastAPI()


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


llm = ChatGroq(
    api_key=os.getenv("GROQ_API_KEY"),
    model="llama-3.1-8b-instant",
    temperature=0
)

FILE_PATH = "faiss_index"


@app.get("/")
def home():
    return {"message": "backend working"}


@app.post("/process-urls")
def process(request: URLRequest):
    
    from langchain_community.document_loaders import WebBaseLoader
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    from langchain_community.vectorstores import FAISS
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    urls = [u.strip() for u in request.urls if u.strip()]

    if not urls:
        return {"error": "No URLs provided"}


    loader = WebBaseLoader(
        urls,
        verify_ssl=False
    )

    docs = loader.load()

    if not docs:
        return {"error": "No content extracted from URLs"}

  
    for doc in docs:
        doc.page_content = " ".join(doc.page_content.split())

 
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1200,
        chunk_overlap=300,
        separators=["\n\n", "\n", ".", " ", ""]
    )

    chunks = splitter.split_documents(docs)
    
    embeddings = GoogleGenerativeAIEmbeddings(
    model="models/gemini-embedding-001"
)

    vectorstore = FAISS.from_documents(chunks, embeddings)

    vectorstore.save_local(FILE_PATH)

    return {
        "message": "URLs processed successfully",
        "chunks": len(chunks)
    }
@app.post("/ask")
def ask(request: QUESTIONRequest):

    if not os.path.exists(FILE_PATH):
        return {"answer": "Please process URLs first"}
    from langchain_community.vectorstores import FAISS
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    embeddings = GoogleGenerativeAIEmbeddings(
        model="models/gemini-embedding-001"
    )
    vectorstore = FAISS.load_local(
        FILE_PATH,
        embeddings,
        allow_dangerous_deserialization=True
    )


    retriever = vectorstore.as_retriever(
        search_type="similarity",
        search_kwargs={"k": 6}
    )


    docs = retriever.invoke(request.question)

    if not docs:
        return {"answer": "Not found in provided URLs."}

    context = "\n\n".join(
        d.page_content[:1500] for d in docs
    )
    prompt = f"""
You are a precise QA system.

RULES:
- Use ONLY the context below
- If answer is not clearly in context → say "Not found in provided URLs"
- Wikipedia text may be messy, but extract meaning carefully
- Do NOT guess

Context:
{context}

Question:
{request.question}

Answer:
"""

    response = llm.invoke(prompt)

    return {"answer": response.content}
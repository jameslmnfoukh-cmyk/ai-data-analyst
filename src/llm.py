import os
from dotenv import load_dotenv

load_dotenv()


def chat(messages: list[dict], temperature: float = 0.0) -> str:
    """messages = [{'role': 'system'|'user'|'assistant', 'content': '...'}]"""
    provider = os.getenv("LLM_PROVIDER", "ollama").lower()
    if provider == "groq":
        from groq import Groq
        client = Groq(api_key=os.environ["GROQ_API_KEY"])
        r = client.chat.completions.create(
           model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
            messages=messages, temperature=temperature)
        return r.choices[0].message.content
    import ollama
    r = ollama.chat(model=os.getenv("OLLAMA_MODEL", "qwen2.5-coder:3b"),
                    messages=messages, options={"temperature": temperature},
                    keep_alive="30m")   # garde le modèle en mémoire : les questions suivantes sont plus rapides
    return r["message"]["content"]
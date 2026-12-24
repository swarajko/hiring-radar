import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
client = OpenAI(
    api_key=os.environ["GEMINI_API_KEY"],
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
)

ids = [m.id for m in client.models.list()]
print("Flash models:", [i for i in ids if "flash" in i][:15])

reply = client.chat.completions.create(
    model=os.environ.get("LLM_MODEL", "gemini-3.8-flash"),
    messages=[{"role": "user", "content": "Reply with the single word: ready"}],
)
print("Reply:", reply.choices[0].message.content)
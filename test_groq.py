import os
from openai import OpenAI

client = OpenAI(
    api_key=os.environ["GROQ_API_KEY"],
    base_url="https://api.groq.com/openai/v1"
)

response = client.chat.completions.create(
    model="openai/gpt-oss-120b",
    messages=[
        {
            "role": "user",
            "content": "Extract invoice number and total from: Invoice INV-101, Total INR 50000. Return JSON."
        }
    ],
    temperature=0
)

print(response.choices[0].message.content)
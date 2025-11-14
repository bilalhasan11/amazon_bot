import asyncio
from typing import Optional

import cloudscraper
import google.generativeai as genai
from telethon import TelegramClient, events

# ──────────────────────────────────────────────────────────────
# 1. CONFIGURATION (HARD-CODED)
# ──────────────────────────────────────────────────────────────
API_ID = 38355267
API_HASH = '5e7d60e60c05319b22bb1e9ad6c2f7b5'
SESSION_NAME = "New_Session"
CHANNEL_USERNAME = "b_dealzz"

# GEMINI API KEY (HARD-CODED)
GEMINI_API_KEY = "AIzaSyA2VHgR2-trHsUZ0PooAA_ndDcqCs7O2Qo"

# Configure Gemini
genai.configure(api_key=GEMINI_API_KEY)
gemini_model = genai.GenerativeModel('gemini-2.0-flash')

# Cloudscraper for resolving ANY redirect (rb.deals, t.me, etc.)
scraper = cloudscraper.create_scraper(
    browser={"browser": "chrome", "platform": "windows", "mobile": False}
)

client = TelegramClient(SESSION_NAME, API_ID, API_HASH)


# ──────────────────────────────────────────────────────────────
# 2. RESOLVE ANY REDIRECT (Your working code – unchanged!)
# ──────────────────────────────────────────────────────────────
async def resolve_redirect(url: str) -> Optional[str]:
    loop = asyncio.get_event_loop()

    def fetch():
        try:
            response = scraper.get(url, allow_redirects=True, timeout=15)
            return str(response.url)
        except Exception as exc:
            print(f"Failed to resolve {url}: {exc}")
            return None

    return await loop.run_in_executor(None, fetch)


# ──────────────────────────────────────────────────────────────
# 3. GEMINI: Extract German title (NO BRACKETS)
# ──────────────────────────────────────────────────────────────
async def get_german_title(text: str) -> str:
    prompt = f"""
Extract the title/caption from the text in German Language so it should represent the product in the best way possible based on the information from this Amazon product message, don't write about discount in the title.
Message: {text}

Format the output exactly like this:
[10-13 words title of the product in German language]
"""

    try:
        response = gemini_model.generate_content(
            prompt,
            generation_config=genai.types.GenerationConfig(
                temperature=0.3,
                max_output_tokens=60,
            )
        )
        title = response.text.strip()

        # Remove [ ] brackets
        title = title.replace('[', '').replace(']', '').strip()

        # Ensure it starts with pin
        if not title.startswith("pin"):
            title = "pin " + title

        return title
    except Exception as e:
        print(f"Gemini error: {e}")
        return "pin Titel konnte nicht extrahiert werden"


# ──────────────────────────────────────────────────────────────
# 4. MAIN MESSAGE HANDLER
# ──────────────────────────────────────────────────────────────
@client.on(events.NewMessage(chats=CHANNEL_USERNAME))
async def handle_new_message(event):
    msg = event.message
    text = msg.message or ""
    if not text.strip():
        return

    print(f"\nNew message at {msg.date.isoformat()}")
    print(f"Raw text: {text[:200]}{'...' if len(text)>200 else ''}")

    # --- 1. Extract FIRST button URL and resolve it ---
    final_url = None
    buttons = msg.buttons or []
    if buttons:
        for row in buttons:
            for button in row:
                url = getattr(button, "url", None)
                if not url:
                    inner_button = getattr(button, "button", None)
                    url = getattr(inner_button, "url", None) if inner_button else None
                if url:
                    print(f"Button link: {url}")
                    final_url = await resolve_redirect(url)
                    if final_url:
                        print(f"Resolved link: {final_url}")
                    else:
                        print("Resolved link: Unable to fetch.")
                    break  # Only resolve the first button
            if final_url:
                break

    # --- 2. Spar-Abo & Coupon detection (BEFORE title) ---
    extra = []
    lower_text = text.lower()
    if "spar-abo" in lower_text or "spar abo" in lower_text or "sparabo" in lower_text:
        extra.append("🪀Sparabo aktivieren (jederzeit kündbar)")
    if "coupon" in lower_text:
        extra.append("➡️ Coupon aktivieren")

    # --- 3. Get German title via Gemini ---
    title_line = await get_german_title(text)

    # --- 4. Price detection ---
    import re

    price_line = "Preis nicht erkannt"

    # Pattern 1: "statt 15.99€ für nur 10.99€"
    m1 = re.search(r'statt\s*([\d,.]+)€?\s*[→➡️]?\s*für\s*nur\s*([\d,.]+)€?', text, re.I)
    if m1:
        old = m1.group(1).replace(',', '.')
        new = m1.group(2).replace(',', '.')
        price_line = f"🔥 {new} statt {old}"

    # Pattern 2: fallback to two euro amounts
    elif re.search(r'statt', text, re.I):
        euros = re.findall(r'([\d,.]+)\s*€', text)
        if len(euros) >= 2:
            old = euros[0].replace(',', '.')
            new = euros[1].replace(',', '.')
            price_line = f"{new} statt {old}"

    # Final price formatting
    price_line = f"{price_line}"

    # --- 5. Build final output ---
    output_lines = [price_line]

    # Add Spar-Abo / Coupon BEFORE title
    if extra:
        output_lines.extend(extra)

    # Add title
    output_lines.append(title_line)

    # Add FINAL RESOLVED LINK at the END
    if final_url:
        output_lines.append(f"🛒 {final_url}")

    final_output = "\n".join(output_lines)

    print("\nFINAL FORMATTED OUTPUT:")
    print(final_output)
    print("-" * 80)


# ──────────────────────────────────────────────────────────────
# 5. RUN THE CLIENT
# ──────────────────────────────────────────────────────────────
async def main():
    await client.start()
    print(f"Listening for new deals in @{CHANNEL_USERNAME}...")
    await client.run_until_disconnected()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nListener stopped by user.")
import json
import os
import gspread
from google.oauth2.service_account import Credentials
from playwright.sync_api import sync_playwright

SHEET_ID = os.environ["GOOGLE_SHEET_ID"]
CREDS_JSON = json.loads(os.environ["GOOGLE_CREDENTIALS_JSON"])
SUBSTACK_COOKIES = json.loads(os.environ["SUBSTACK_COOKIES_JSON"])

def get_queue_sheet():
    scopes = ["https://www.googleapis.com/auth/spreadsheets"]
    creds = Credentials.from_service_account_info(CREDS_JSON, scopes=scopes)
    client = gspread.authorize(creds)
    sh = client.open_by_key(SHEET_ID)
    return sh.worksheet("Substack_Queue")

def post_substack_note(page, text):
    page.goto("https://substack.com/notes", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(3000)

    # Mở ô soạn Note mới (tùy giao diện Substack hiện tại)
    composer_trigger = page.locator("text=What's on your mind?").first
    composer_trigger.wait_for(state="visible", timeout=25000)
    composer_trigger.click()

    editor = page.locator("div[contenteditable='true']").first
    editor.wait_for(state="visible", timeout=15000)
    editor.fill(text)

    post_btn = page.get_by_role("button", name="Post", exact=True).last
    post_btn.click()
    page.wait_for_timeout(4000)


def main():
    sheet = get_queue_sheet()
    rows = sheet.get_all_values()
    if len(rows) < 2:
        print("Hàng đợi trống.")
        return

    pending = []
    for i, row in enumerate(rows[1:], start=2):
        content = row[0].strip() if len(row) > 0 else ""
        status = row[4].strip() if len(row) > 4 else ""
        if status == "Pending" and content:
            pending.append((i, content))

    if not pending:
        print("Không có bài Pending.")
        return

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context()

        normalized_cookies = []
        same_site_map = {
            "strict": "Strict",
            "lax": "Lax",
            "none": "None",
            "no_restriction": "None",
        }
        for c in SUBSTACK_COOKIES:
            cookie = {
                "name": c["name"],
                "value": c["value"],
                "domain": c["domain"],
                "path": c.get("path", "/"),
                "secure": c.get("secure", False),
                "httpOnly": c.get("httpOnly", False),
            }
            ss = str(c.get("sameSite") or "").lower()
            if ss in same_site_map:
                cookie["sameSite"] = same_site_map[ss]
            if c.get("expirationDate"):
                cookie["expires"] = c["expirationDate"]
            normalized_cookies.append(cookie)

        context.add_cookies(normalized_cookies)

        page = context.new_page()

        for row_idx, content in pending:
            try:
                post_substack_note(page, content)
                sheet.update_cell(row_idx, 5, "Done")
                sheet.update_cell(row_idx, 6, "OK")
                print(f"Đã đăng dòng {row_idx}")
            except Exception as e:
                sheet.update_cell(row_idx, 5, "Error")
                sheet.update_cell(row_idx, 6, str(e)[:200])
                print(f"Lỗi dòng {row_idx}: {e}")

        browser.close()

if __name__ == "__main__":
    main()

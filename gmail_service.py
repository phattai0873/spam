from googleapiclient.discovery import build
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
import os, pickle, base64, re, html
import quopri
from bs4 import BeautifulSoup

SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']

def get_gmail_service():
    creds = None
    if os.path.exists('token.pickle'):
        with open('token.pickle', 'rb') as token:
            creds = pickle.load(token)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        with open('token.pickle', 'wb') as token:
            pickle.dump(creds, token)

    return build('gmail', 'v1', credentials=creds)


def clean_email_body(body_html):
    """Chuyển HTML thành text thuần, bỏ tag, decode entity"""
    try:
        soup = BeautifulSoup(body_html, "html.parser")

        # Xóa script, style, img, button
        for tag in soup(["script", "style", "img", "button"]):
            tag.decompose()

        # Nếu không muốn giữ link, xóa cả <a>
        for a in soup.find_all("a"):
            a.unwrap()

        text = soup.get_text(separator=" ")

        # Decode entity (vd: &#847;, &nbsp; ...)
        text = html.unescape(text)

        # Xóa ký tự vô hình như &zwnj;, zero-width space, non-breaking space
        text = re.sub(r"[\u200B-\u200F\uFEFF]", "", text)  # ký tự invisible unicode
        text = text.replace("\xa0", " ")   # nbsp
        text = text.replace("\u2060", "")  # word joiner
        text = text.replace("\ufeff", "")  # BOM
        text = text.replace("&zwnj;", "")  # khi còn dạng entity

        # Xóa khoảng trắng thừa
        text = re.sub(r"\s+", " ", text).strip()

        return text
    except Exception:
        return body_html



def get_body_from_parts(part):
    """Đệ quy lấy nội dung text từ email parts (decode nhiều lớp)"""
    mimeType = part.get("mimeType", "")
    body_data = part.get("body", {}).get("data")

    if body_data:
        try:
            decoded_bytes = base64.urlsafe_b64decode(body_data.encode("UTF-8"))
            decoded = decoded_bytes.decode("utf-8", errors="ignore")

            if "=20" in decoded or "=3D" in decoded or "=\n" in decoded:
                decoded = quopri.decodestring(decoded).decode("utf-8", errors="ignore")
        except Exception as e:
            print("Decode error:", e)
            decoded = ""

        if "html" in mimeType or "<html" in decoded.lower():
            return clean_email_body(decoded)
        return clean_email_body(decoded)

    if "parts" in part:
        for p in part["parts"]:
            result = get_body_from_parts(p)
            if result:
                return result
    return None

def get_latest_emails(n=5):
    service = get_gmail_service()
    results = service.users().messages().list(userId='me', maxResults=n).execute()
    messages = results.get('messages', [])

    emails = []
    for msg in messages:
        txt = service.users().messages().get(userId='me', id=msg['id'], format="full").execute()
        payload = txt['payload']
        headers = payload['headers']

        subject = sender = date = ""
        for header in headers:
            name = header['name'].lower()
            if name == 'subject':
                subject = header['value']
            elif name == 'from':
                sender = header['value']
            elif name == 'date':
                date = header['value']

        # lấy body an toàn
        body = get_body_from_parts(payload) or ""

        emails.append({
            "subject": subject,
            "sender": sender,
            "date": date,
            "body": body
        })

    return emails

"""2026-12-12 (CEO: "poster par har chiz clickable ho"). A picture posted on Facebook, Instagram, LinkedIn or
WhatsApp can never hold a link, so every poster also comes as a one-page PDF with real links on it:
the social icons, the website button, the email button, the QR code and the heading."""
import io

ULF_SITE = "https://www.upliftlivefoundation.org/"
SOCIAL = ["https://www.facebook.com/upliftlivefoundation.org", "https://www.instagram.com/upliftlivefoundationorg",
          "https://www.linkedin.com/company/uplift-live-foundation", "https://x.com/upliftlive",
          "https://www.youtube.com/@UpliftLiveFoundation"]
# footer boxes measured on poster_assets/footer.html (x, y from the footer's top, w, h)
FOOT_ICONS = [(54 + 62 * i, 71, 50, 50) for i in range(5)]
FOOT_SITE = (683, 36, 343, 78)
FOOT_H = 150


def footer_links(W, H):
    k = W / 1080
    out = [(x * k, H - FOOT_H * k + y * k, w * k, h * k, u) for (x, y, w, h), u in zip(FOOT_ICONS, SOCIAL)]
    x, y, w, h = FOOT_SITE
    out.append((x * k, H - FOOT_H * k + y * k, w * k, h * k, "https://sahyogsetu.in/"))
    return out


def to_pdf(png, links):
    """png bytes + [(x, y, w, h, url)] in image pixels (top-left origin) -> PDF bytes, page = image size."""
    from PIL import Image
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    im = Image.open(io.BytesIO(png))
    W, H = im.size
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(W, H))
    c.setTitle("Sahyog Setu - Uplift Live Foundation")
    c.drawImage(ImageReader(im.convert("RGB")), 0, 0, W, H)
    for x, y, w, h, url in links + footer_links(W, H):
        c.linkURL(url, (x, H - y - h, x + w, H - y), relative=0)
    c.showPage()
    c.save()
    return buf.getvalue()
